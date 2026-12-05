import os
import sys
from pathlib import Path
from typing import Any
import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# Permet d'importer create, read, etc. que l'on lance depuis /app ou /app/src
sys.path.append(str(Path(__file__).resolve().parent))

from create import insertOne, insertMany
from read import find, findOne
from update import updateOne, updateMany, replaceOne
from delete import deleteOne, deleteMany
from index import createIndex

app = FastAPI(title="Mini-MongoDB Node")

FUNCTIONS = {
    "insertOne": insertOne,
    "insertMany": insertMany,
    "find": find,
    "findOne": findOne,
    "updateOne": updateOne,
    "updateMany": updateMany,
    "replaceOne": replaceOne,
    "deleteOne": deleteOne,
    "deleteMany": deleteMany,
    "createIndex": createIndex,
}

PEERS = [p for p in os.getenv("PEERS", "").split(",") if p]

class QueryRequest(BaseModel):
    args: list[Any] = []

@app.get("/health")
def health():
    return {"status": "ok", "node": os.getenv("NODE_ID", "standalone"), "peers": PEERS}

@app.post("/db/{collection}/{func_name}")
def execute_command(collection: str, func_name: str, payload: QueryRequest):
    if func_name not in FUNCTIONS:
        raise HTTPException(status_code=404, detail=f"Fonction inconnue : {func_name}")

    if not func_name.startswith("insert") and not (
        os.path.exists(f"data/{collection}.json")
        or os.path.isdir(f"data/{collection}_partitions")
    ):
        raise HTTPException(status_code=404, detail=f"La table {collection} n'existe pas.")

    try:
        resultat = FUNCTIONS[func_name](collection, *payload.args)
        return {"status": "ok", "result": resultat}
    except TypeError as e:
        raise HTTPException(status_code=400, detail=f"Mauvais arguments pour {func_name} : {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/cluster/{collection}/{func_name}")
async def execute_on_peers(collection: str, func_name: str, payload: QueryRequest):
    """Exemple d'appel d'un nœud vers tous les autres nœuds du cluster."""
    responses = {}
    async with httpx.AsyncClient() as client:
        for peer in PEERS:
            try:
                res = await client.post(
                    f"http://{peer}:8000/db/{collection}/{func_name}",
                    json=payload.model_dump(),
                    timeout=3.0,
                )
                responses[peer] = res.json()
            except Exception as e:
                responses[peer] = {"error": str(e)}
    return responses
