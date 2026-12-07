import os
import sys
from pathlib import Path
from typing import Any
import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

sys.path.append(str(Path(__file__).resolve().parent))

from create import insertOne, insertMany
from read import find, findOne
from update import updateOne, updateMany, replaceOne
from delete import deleteOne, deleteMany, delete
from index import createIndex

app = FastAPI(title="DocumentDB")

FUNCTIONS = {
    "insertOne": insertOne,
    "insertMany": insertMany,
    "find": find,
    "findOne": findOne,
    "updateOne": updateOne,
    "updateMany": updateMany,
    "replaceOne": replaceOne,
    "delete": delete,
    "deleteOne": deleteOne,
    "deleteMany": deleteMany,
    "createIndex": createIndex,
}

WRITE_FUNCTIONS = {
    "insertOne", "insertMany",
    "updateOne", "updateMany", "replaceOne",
    "delete", "deleteOne", "deleteMany",
    "createIndex",
}

NODE_ID = os.getenv("NODE_ID", "standalone")
PEERS = [
    p.strip() for p in os.getenv("PEERS", "").split(",")
    if p.strip() and not p.strip().startswith(NODE_ID)
]


class QueryRequest(BaseModel):
    args: list[Any] = []


@app.get("/health")
def health():
    return {"status": "ok", "node": NODE_ID, "peers": PEERS}


@app.post("/db/{collection}/{func_name}")
async def execute_command(
    collection: str,
    func_name: str,
    payload: QueryRequest,
    replicated: bool = False,
):
    if func_name not in FUNCTIONS:
        raise HTTPException(status_code=404, detail=f"Fonction inconnue : {func_name}")

    if not func_name.startswith("insert") and not (
        os.path.exists(f"data/{collection}.json")
        or os.path.isdir(f"data/{collection}_partitions")
    ):
        raise HTTPException(status_code=404, detail=f"La table {collection} n'existe pas.")

    try:
        resultat = FUNCTIONS[func_name](collection, *payload.args)
    except TypeError as e:
        raise HTTPException(status_code=400, detail=f"Mauvais arguments pour {func_name} : {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    replication_status = {}
    if func_name in WRITE_FUNCTIONS and not replicated and PEERS:
        async with httpx.AsyncClient() as client:
            for peer in PEERS:
                try:
                    resp = await client.post(
                        f"http://{peer}:8000/db/{collection}/{func_name}",
                        params={"replicated": "true"},
                        json=payload.model_dump(),
                        timeout=2.0,
                    )
                    replication_status[peer] = "ok" if resp.status_code == 200 else f"err_{resp.status_code}"
                except Exception:
                    replication_status[peer] = "unreachable"

    return {
        "status": "ok",
        "node": NODE_ID,
        "result": resultat,
        "replicated_to": replication_status,
    }
