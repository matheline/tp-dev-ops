import ast
import atexit
import os
import re
import readline
import httpx

CMD_PATTERN = re.compile(r"^db\.([a-zA-Z0-9_]+)\.([a-zA-Z0-9_]+)\((.*)\)$")

# Par défaut tape sur localhost:8000 (dans le conteneur) ou localhost:8001 (depuis l'hôte)
NODE_URL = os.getenv("NODE_URL", "http://localhost:8000")

HISTORY_DIR = "/app/data" if os.path.isdir("/app/data") else "."
HISTORY_FILE = os.path.join(HISTORY_DIR, ".cli_history")


def setup_history():
    readline.set_history_length(1000)
    if os.path.exists(HISTORY_FILE):
        try:
            readline.read_history_file(HISTORY_FILE)
        except OSError as e:
            print(f"Impossible de charger l'historique : {e}")

    atexit.register(save_history)


def save_history():
    try:
        readline.write_history_file(HISTORY_FILE)
    except OSError as e:
        print(f"Impossible de sauvegarder l'historique : {e}")


if __name__ == "__main__":
    setup_history()
    print(f"Connecté au nœud : {NODE_URL}")
    while True:
        try:
            cmd = input("> ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nDéconnexion...")
            break
        if not cmd:
            continue
        if cmd in ("exit", "quit"):
            break

        match = CMD_PATTERN.match(cmd)
        if not match:
            print("Syntaxe invalide. Format attendu : db.collection.fonction(arg1, arg2)")
            continue

        table_name, func_name, raw_args = match.groups()

        try:
            args = [] if not raw_args.strip() else list(ast.literal_eval(f"({raw_args},)"))
        except (SyntaxError, ValueError) as e:
            print(f"Erreur de syntaxe dans les arguments : {e}")
            continue

        try:
            resp = httpx.post(
                f"{NODE_URL}/db/{table_name}/{func_name}",
                json={"args": args},
                timeout=5.0,
            )
            data = resp.json()
            if resp.status_code == 200:
                if data.get("result") is not None:
                    print(data["result"])
            else:
                print(f"Erreur ({resp.status_code}) : {data.get('detail')}")
        except httpx.RequestError as e:
            print(f"Impossible de joindre le nœud {NODE_URL} : {e}")
