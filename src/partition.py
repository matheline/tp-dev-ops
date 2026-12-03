import hashlib
import json


# Documents répartis selon la valeur de la clé
PARTITION_KEY = "OwnerUserId"
# Nombre de fichiers utilisés pour stocker la table
PARTITION_COUNT = 16


def partition_index(value):
    """Calcule de façon stable le numéro de partition associé à une valeur."""
    serialized = json.dumps(value, sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(serialized.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % PARTITION_COUNT


def partition_path(table_name: str, index: int):
    """Construit le chemin du fichier correspondant à une partition."""
    return f"data/{table_name}_partitions/partition_{index:02d}.json"


def partition_filter_value(query: dict):
    """Extrait la clé de partition si le filtre permet un routage direct."""
    if PARTITION_KEY not in query:
        return False, None

    value = query[PARTITION_KEY]
    if isinstance(value, dict):
        if set(value) != {"$eq"}:
            return False, None
        value = value["$eq"]
    if isinstance(value, (dict, list)):
        return False, None
    return True, value