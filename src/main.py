import ast
import os
import re
import readline
from create import *
from read import *
from update import *
from delete import *
from index import *

FUNCTIONS = {
    # Create
    "insertOne": insertOne,
    "insertMany": insertMany,
    # Read
    "find": find,
    "findOne": findOne,
    # Update
    "updateOne": updateOne,
    "updateMany": updateMany,
    "replaceOne": replaceOne,
    # Delete
    "deleteOne": deleteOne,
    "deleteMany": deleteMany,
    # Index
    "createIndex": createIndex,
}

CMD_PATTERN = re.compile(r"^db\.([a-zA-Z0-9_]+)\.([a-zA-Z0-9_]+)\((.*)\)$")

if __name__ == "__main__":
    while True:
        cmd = input("> ").strip()
        if not cmd:
            continue
        if cmd in ("exit", "quit"):
            break

        match = CMD_PATTERN.match(cmd)
        if not match:
            print("Syntaxe invalide. Format attendu : db.collection.fonction(arg1, arg2)")
            continue

        table_name, func_name, raw_args = match.groups()

        if func_name not in FUNCTIONS:
            print(f"Fonction inconnue : {func_name}")
            continue

        # Vérifie si la table complète ou partitionnée existe
        if not func_name.startswith("insert") and not (
            os.path.exists(f"data/{table_name}.json")
            or os.path.isdir(f"data/{table_name}_partitions")
        ):
            print(f"La table {table_name} n'existe pas.")
            continue

        try:
            if not raw_args.strip():
                args = ()
            else:
                args = ast.literal_eval(f"({raw_args},)")
        except (SyntaxError, ValueError) as e:
            print(f"Erreur de syntaxe dans les arguments : {e}")
            continue

        try:
            resultat = FUNCTIONS[func_name](table_name, *args)
            if resultat is not None:
                print(resultat)
        except TypeError as e:
            print(f"Mauvais nombre ou type d'arguments pour {func_name} : {e}")
