import json
import os
from filter import _match_filter
from index import load_index


def read(table_name: str):
    file_path = f"data/{table_name}.json"
    if not os.path.exists(file_path):
        return []
    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def find(table_name: str, query: dict | None = None):
    query = query or {}
    documents = read(table_name)
    
    # Utilisation de l'index si la requête n'est que sur 1 champ
    if len(query) == 1:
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
    query = query or {}
    documents = read(table_name)
    
    # Utilisation de l'index si la requête n'est que sur 1 champ
    if len(query) == 1:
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
