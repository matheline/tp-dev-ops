import os
from typing import List
from filter import _match_filter
from read import read
from update import write

def delete(table_name: str):
    file_path = f"data/{table_name}.json"
    try:
        os.remove(file_path)
    except FileNotFoundError:
        print(f"File '{file_path}' not found.")

def deleteOne(table_name: str, filter):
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