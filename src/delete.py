import os
import shutil
from pathlib import Path
from typing import List
from filter import _match_filter
from read import read
from update import write

def delete(table_name: str):
    """Supprime les données partitionnées ou non, ainsi que les index de la table."""
    file_path = f"data/{table_name}.json"
    if os.path.exists(file_path):
        os.remove(file_path)
    partition_dir = f"data/{table_name}_partitions"
    if os.path.isdir(partition_dir):
        # Supprime le dossier de partitions et son contenu 
        shutil.rmtree(partition_dir)
    # Supprime les fichiers d'index associés
    data_dir = Path("data")
    if data_dir.is_dir():
        for index_file in data_dir.iterdir():
            if (
                index_file.is_file()
                and index_file.name.startswith(f"{table_name}_")
                and index_file.suffix == ".idx"
            ):
                index_file.unlink()

def deleteOne(table_name: str, filter):
    """Supprime le premier document correspondant et retourne le nombre supprimé."""
    docs = read(table_name)
    deleted_count = 0
    
    for i, doc in enumerate(docs):
        if _match_filter(doc, filter):
            docs.pop(i)
            deleted_count = 1
            break
    
    if deleted_count > 0:
        write(table_name, docs)
    
    return {"acknowledged": True, "deletedCount": deleted_count}

def deleteMany(table_name: str, filter):
    """Supprime tous les documents correspondants et retourne leur nombre."""
    docs = read(table_name)
    deleted_count = 0
    
    indices_to_delete = []
    for i, doc in enumerate(docs):
        if _match_filter(doc, filter):
            indices_to_delete.append(i)
    
    for i in reversed(indices_to_delete):
        docs.pop(i)
        deleted_count += 1
    
    if deleted_count > 0:
        write(table_name, docs)
    
    return {"acknowledged": True, "deletedCount": deleted_count}