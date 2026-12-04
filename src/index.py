import json
import os

def get_index_path(table_name: str, field: str) -> str:
    return f"data/{table_name}_{field}.idx"

def createIndex(table_name: str, field: str):
    """Crée un index sur un champ spécifique et l'enregistre dans un fichier .idx."""
    from read import read

    file_path = f"data/{table_name}.json"
    partition_dir = f"data/{table_name}_partitions"
    # La table existe si son fichier unique ou son dossier de partitions existe
    if not os.path.exists(file_path) and not os.path.isdir(partition_dir):
        print(f"Erreur : table {table_name} non trouvée.")
        return {"acknowledged": False, "error": "Table non trouvée"}

    docs = read(table_name)
        
    index_data = {}
    for idx, doc in enumerate(docs):
        if field in doc:
            val = doc[field]
            if isinstance(val, (list, dict)):
                continue
            
            if val not in index_data:
                index_data[val] = []
            index_data[val].append(idx)
            
    idx_path = get_index_path(table_name, field)
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump(index_data, f, indent=4, ensure_ascii=False)
        
    return {"acknowledged": True, "indexCreated": f"{table_name}_{field}"}

def load_index(table_name: str, field: str):
    """Charge l'index en mémoire s'il existe."""
    idx_path = get_index_path(table_name, field)
    if os.path.exists(idx_path):
        with open(idx_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return None