import json
import os
from pathlib import Path
from filter import _match_filter
from index import load_index
from partition import partition_filter_value, partition_index, partition_path

_read_bytes = 0


def reset_read_bytes() -> None:
    """Remet le compteur à zéro avant une mesure."""
    global _read_bytes
    _read_bytes = 0


def get_read_bytes() -> int:
    """Retourne le volume de fichiers JSON chargés depuis la dernière remise à zéro."""
    return _read_bytes


def _load_documents(file_path: str):
    """Charge et retourne les documents JSON d'un fichier."""
    global _read_bytes
    with open(file_path, "r", encoding="utf-8") as file:
        documents = json.load(file)
    _read_bytes += os.path.getsize(file_path)
    return documents


def read(table_name: str):
    """Retourne les documents d'une table partitionnée ou stockée dans un seul fichier."""
    partition_dir = Path(f"data/{table_name}_partitions")
    if partition_dir.is_dir():
        partition_paths = sorted(
            path for path in partition_dir.iterdir()
            if path.is_file()
            and path.name.startswith("partition_")
            and path.suffix == ".json"
        )
    else:
        partition_paths = []
    if partition_paths:
        documents = []
        for file_path in partition_paths:
            documents.extend(_load_documents(str(file_path)))
        return documents

    file_path = f"data/{table_name}.json"
    if not os.path.exists(file_path):
        return []
    return _load_documents(file_path)


def read_for_filter(table_name: str, query: dict):
    """Charge la partition ciblée, ou toute la table si le filtre ne suffit pas."""
    if not isinstance(query, dict):
        return read(table_name), False

    routed, value = partition_filter_value(query)
    if not routed:
        return read(table_name), False

    file_path = partition_path(table_name, partition_index(value))
    if os.path.exists(file_path):
        return _load_documents(file_path), True

    legacy_path = f"data/{table_name}.json"
    if os.path.exists(legacy_path):
        return _load_documents(legacy_path), False
    return [], True


def _lookup_index(table_name: str, query: dict) -> tuple[bool, list[int]]:
    """
    Vérifie si la requête est une égalité simple sur un champ indexé.
    Retourne (index_disponible, liste_des_positions).
    """
    if not isinstance(query, dict) or len(query) != 1:
        return False, []

    field, val = next(iter(query.items()))
    if field.startswith("$") or isinstance(val, (dict, list)):
        return False, []

    index_data = load_index(table_name, field)
    if index_data is None:
        return False, []

    return True, index_data.get(str(val), [])


def find(table_name: str, query: dict | None = None):
    """Retourne tous les documents qui correspondent au filtre."""
    query = query or {}

    # Priorité au routage de partition s'il cible une seule partition
    routed, _ = partition_filter_value(query) if isinstance(query, dict) else (False, None)
    if routed:
        documents, partitioned = read_for_filter(table_name, query)
        if partitioned:
            return [doc for doc in documents if _match_filter(doc, query)]

    # Sinon, résolution par index avant tout chargement complet de la table
    has_index, indices = _lookup_index(table_name, query)
    if has_index:
        if not indices:
            return []  # 0 octet de données lu si la valeur est absente
        documents = read(table_name)
        return [documents[i] for i in indices if i < len(documents)]

    # Fallback : scan complet
    documents, _ = read_for_filter(table_name, query)
    return [doc for doc in documents if _match_filter(doc, query)]


def findOne(table_name: str, query: dict | None = None):
    """Retourne le premier document correspondant au filtre, ou None."""
    query = query or {}

    # Priorité au routage de partition s'il cible une seule partition
    routed, _ = partition_filter_value(query) if isinstance(query, dict) else (False, None)
    if routed:
        documents, partitioned = read_for_filter(table_name, query)
        if partitioned:
            for doc in documents:
                if _match_filter(doc, query):
                    return doc
            return None

    # Sinon, résolution par index avant tout chargement complet de la table
    has_index, indices = _lookup_index(table_name, query)
    if has_index:
        if not indices:
            return None  # 0 octet de données lu si la valeur est absente
        documents = read(table_name)
        idx = indices[0]
        return documents[idx] if idx < len(documents) else None

    # Fallback : scan complet
    documents, _ = read_for_filter(table_name, query)
    for doc in documents:
        if _match_filter(doc, query):
            return doc
    return None
