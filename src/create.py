from read import read
from update import write


def insertOne(table_name: str, document: dict):
    docs = read(table_name)
    docs.append(document)
    write(table_name, docs)
    return {"acknowledged": True}


def insertMany(table_name: str, documents: list[dict]):
    docs = read(table_name)
    docs.extend(documents)
    write(table_name, docs)
    return {"acknowledged": True, "insertedCount": len(documents)}
