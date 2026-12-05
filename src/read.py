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
    # Ajoute la taille du fichier au volume lu, en octets
    _read_bytes += os.path.getsize(file_path)
    return documents


def read(table_name: str):
    """Retourne les documents d'une table partitionnée ou stockée dans un seul fichier."""
    # Utilise d'abord le partitionnement si possible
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

    # Cas où la table est stockée dans un seul fichier
    file_path = f"data/{table_name}.json"
    if not os.path.exists(file_path):
        return []
    return _load_documents(file_path)


def read_for_filter(table_name: str, query: dict):
    """Charge la partition ciblée, ou toute la table si le filtre ne suffit pas."""
    if not isinstance(query, dict):
        return read(table_name), False

    # Détermine si le filtre permet de choisir une partition (routed)
    routed, value = partition_filter_value(query)
    if not routed:
        return read(table_name), False

    file_path = partition_path(table_name, partition_index(value))
    if os.path.exists(file_path):
        return _load_documents(file_path), True

    # Si la table n'est pas partitionnée, on lit son ancien fichier JSON
    legacy_path = f"data/{table_name}.json"
    if os.path.exists(legacy_path):
        return _load_documents(legacy_path), False
    return [], True


def find(table_name: str, query: dict | None = None):
    """Retourne tous les documents qui correspondent au filtre."""
    query = query or {}
    documents, partitioned = read_for_filter(table_name, query)
    
    # Utilisation de l'index si la requête n'est que sur 1 champ
    if not partitioned and isinstance(query, dict) and len(query) == 1:
        field = list(query.keys())[0]
        val = query[field]
        if not field.startswith("$") and not isinstance(val, dict):
            index_data = load_index(table_name, field)
            if index_data and str(val) in index_data:
                indices = index_data[str(val)]
                return [documents[i] for i in indices if i < len(documents)]
            elif index_data:
                return []
                
    return [doc for doc in documents if _match_filter(doc, query)]


def findOne(table_name: str, query: dict | None = None):
    """Retourne le premier document correspondant au filtre, ou None."""
    query = query or {}
    documents, partitioned = read_for_filter(table_name, query)
    
    # Utilisation de l'index si la requête n'est que sur 1 champ
    if not partitioned and isinstance(query, dict) and len(query) == 1:
        field = list(query.keys())[0]
        val = query[field]
        if not field.startswith("$") and not isinstance(val, dict):
            index_data = load_index(table_name, field)
            if index_data and str(val) in index_data:
                indices = index_data[str(val)]
                if indices and indices[0] < len(documents):
                    return documents[indices[0]]
                return None
            elif index_data:
                return None
            
    for doc in documents:
        if _match_filter(doc, query):
            return doc
    return None
