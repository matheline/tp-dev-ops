"""
Benchmark automatique complet pour DocumentDB (via API REST Kubernetes).

Enchaîne automatiquement les 4 combinaisons :
  1. sans_index + partitionné
  2. avec_index + partitionné
  3. sans_index + sans partition (fichier unique)
  4. avec_index + sans partition (fichier unique)

Utilisation :
    python3 test_perf.py          # Lance les 4 scénarios (5000 docs max/fichier)
    python3 test_perf.py --all    # Lance les 4 scénarios sur 100% des fichiers XML
"""

from datetime import datetime
import json
import os
import sys
import time
from typing import Any
import xml.etree.ElementTree as ET
import httpx

NODE_URL = os.getenv("NODE_URL", "http://localhost:8000")
XML_DIR = os.path.join(os.path.dirname(__file__), "movies-stackexchange")
RESULTS_FILE = "perf_results.json"
READ_VOLUME_RESULTS_FILE = "read_volume_results.json"
DEFAULT_LIMIT = 5000
NB_REPETITIONS = 3

CHAMPS_ENTIERS = {
    "Id", "PostTypeId", "Score", "ViewCount", "OwnerUserId",
    "Reputation", "UserId", "PostId", "Count",
}


class DocumentDBClient:
    """Client HTTP persistant pour communiquer avec un nœud du cluster DocumentDB."""

    def __init__(self, base_url: str, timeout: float = 120.0):
        self.client = httpx.Client(base_url=base_url, timeout=timeout)
        self.last_read_bytes = 0

    def check_health(self) -> dict:
        resp = self.client.get("/health")
        resp.raise_for_status()
        return resp.json()

    def set_storage_mode(self, partitioned: bool) -> None:
        resp = self.client.post("/benchmark/storage", json={"partitioned": partitioned})
        resp.raise_for_status()

    def execute(self, collection: str, func_name: str, *args):
        resp = self.client.post(
            f"/db/{collection}/{func_name}",
            json={"args": list(args)},
        )
        if resp.status_code == 404 and func_name == "delete":
            self.last_read_bytes = 0
            return None

        if resp.status_code != 200:
            raise RuntimeError(
                f"Erreur API ({resp.status_code}) sur {collection}.{func_name} : {resp.text}"
            )

        data = resp.json()
        self.last_read_bytes = data.get("read_bytes", 0)
        return data.get("result")

    def close(self) -> None:
        self.client.close()


def charger_xml(nom_fichier: str, limit: int | None = DEFAULT_LIMIT) -> list[dict]:
    """Lit un fichier XML de movies-stackexchange et retourne une liste de dictionnaires."""
    chemin = os.path.join(XML_DIR, nom_fichier)
    docs = []
    with open(chemin, "rb") as f:
        for _, elem in ET.iterparse(f, events=("end",)):
            if elem.tag == "row":
                doc = {}
                for cle, val in elem.attrib.items():
                    doc[cle] = int(val) if cle in CHAMPS_ENTIERS else val
                docs.append(doc)
                elem.clear()
                if limit is not None and len(docs) >= limit:
                    break
    return docs


def mesurer_api(
    db: DocumentDBClient,
    collection: str,
    func_name: str,
    *args,
    repetitions: int = 1,
) -> tuple[Any, float, int]:
    """Exécute une requête via l'API `repetitions` fois et retourne (résultat, ms_moyen, octets_moyen)."""
    total_ms = 0.0
    total_bytes = 0
    resultat = None

    for _ in range(repetitions):
        debut = time.perf_counter()
        resultat = db.execute(collection, func_name, *args)
        total_ms += (time.perf_counter() - debut) * 1000.0
        total_bytes += db.last_read_bytes

    return resultat, round(total_ms / repetitions, 2), round(total_bytes / repetitions)


def warmup_cluster(db: DocumentDBClient) -> None:
    """Chauffe les connexions HTTP, les réplicas et les volumes disques avant les mesures."""
    print("\nPhase de warm-up du cluster (initialisation connexions & I/O)...")
    docs_warmup = [{"Id": i, "Title": f"Warmup {i}", "Score": i} for i in range(200)]

    for partitioned in (True, False):
        db.set_storage_mode(partitioned)
        db.execute("perf_warmup", "delete")
        db.execute("perf_warmup", "insertMany", docs_warmup)
        db.execute("perf_warmup", "createIndex", "Id")
        db.execute("perf_warmup", "findOne", {"Id": 100})
        db.execute("perf_warmup", "updateOne", {"Id": 100}, {"$set": {"Score": 999}})
        db.execute("perf_warmup", "delete")

    print("  -> Cluster prêt (cold start éliminé).")


def sauvegarder_resultats(
    label: str,
    nb_docs: dict,
    mesures: dict,
    volumes_octets: dict,
    tout_charger: bool,
    partitionne: bool,
) -> None:
    """Enregistre les temps et les volumes lus dans leurs fichiers JSON respectifs."""
    historique_perf = []
    if os.path.exists(RESULTS_FILE):
        with open(RESULTS_FILE, "r", encoding="utf-8") as f:
            historique_perf = json.load(f)

    historique_perf.append({
        "label": label,
        "all_mode": tout_charger,
        "partitioned": partitionne,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "nb_docs": nb_docs,
        "mesures_ms": mesures,
    })

    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(historique_perf, f, indent=2, ensure_ascii=False)

    historique_vol = []
    if os.path.exists(READ_VOLUME_RESULTS_FILE):
        with open(READ_VOLUME_RESULTS_FILE, "r", encoding="utf-8") as f:
            historique_vol = json.load(f)

    historique_vol.append({
        "label": label,
        "all_mode": tout_charger,
        "partitioned": partitionne,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "volume_lu_octets_moyen_par_requete": volumes_octets,
    })

    with open(READ_VOLUME_RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(historique_vol, f, indent=2, ensure_ascii=False)


def run_scenario(
    db: DocumentDBClient,
    donnees: dict,
    nb_docs: dict,
    avec_index: bool,
    partitionne: bool,
    tout_charger: bool,
) -> tuple[dict, dict]:
    """Exécute un scénario complet (insertions, indexation, lectures, écritures)."""
    mode_idx_str = "avec_index" if avec_index else "sans_index"
    mode_part_str = "partitionne" if partitionne else "sans_partition"
    label = f"{mode_idx_str}_{mode_part_str}"

    print("\n" + "=" * 75)
    print(f"SCÉNARIO : {mode_idx_str.upper()} | {mode_part_str.upper()} (--all={tout_charger})")
    print("=" * 75)

    db.set_storage_mode(partitionne)

    tables = {
        "Tags": "perf_tags",
        "Users": "perf_users",
        "Posts": "perf_posts",
        "Comments": "perf_comments",
    }

    mesures = {}
    volumes_octets = {}

    try:
        print("--- 1. Insertion en masse (insertMany + réplication) ---")
        for nom, table in tables.items():
            db.execute(table, "delete")
            docs = donnees[nom]
            _, duree_ms, _ = mesurer_api(db, table, "insertMany", docs)
            mesures[f"insertMany_{nom}"] = duree_ms
            print(f"  {nom:<10} ({len(docs):>6} docs) : {duree_ms:>8.2f} ms")

        if avec_index:
            print("--- 1.5. Création des index avant écritures unitaires ---")
            index_a_creer = [
                ("perf_posts", "Id"),
                ("perf_posts", "OwnerUserId"),
                ("perf_posts", "Score"),
                ("perf_users", "Id"),
                ("perf_comments", "PostId"),
                ("perf_tags", "TagName"),
            ]
            debut_idx = time.perf_counter()
            for table, champ in index_a_creer:
                db.execute(table, "createIndex", champ)
            duree_idx = round((time.perf_counter() - debut_idx) * 1000.0, 2)
            mesures["createIndex_total"] = duree_idx
            print(f"  -> Index générés et répliqués en {duree_idx:.2f} ms.")
        else:
            mesures["createIndex_total"] = 0.0

        print("--- 2. Insertion unitaire (insertOne avec index actif si activé) ---")
        _, duree_insert_one, _ = mesurer_api(
            db, "perf_posts", "insertOne", {"Id": -999, "Title": "Test perf", "Score": 1}
        )
        mesures["insertOne_Posts"] = duree_insert_one
        print(f"  insertOne  (1 doc Posts) : {duree_insert_one:>8.2f} ms")

        posts = donnees["Posts"]
        users = donnees["Users"]
        comments = donnees["Comments"]
        tags = donnees["Tags"]

        post_id = posts[len(posts) // 2]["Id"]
        owner_id = next(p["OwnerUserId"] for p in posts if "OwnerUserId" in p)
        user_id = users[len(users) // 2]["Id"]
        comment_post_id = comments[len(comments) // 2]["PostId"]
        tag_name = tags[len(tags) // 2]["TagName"]

        requetes = [
            ("findOne_Posts_Id", "findOne", "perf_posts", {"Id": post_id}),
            ("findOne_Posts_Id_inexistant", "findOne", "perf_posts", {"Id": -999999}),
            ("find_Posts_OwnerUserId", "find", "perf_posts", {"OwnerUserId": owner_id}),
            ("find_Posts_Score_gte_50", "find", "perf_posts", {"Score": {"$gte": 50}}),
            ("find_Posts_and", "find", "perf_posts", {"$and": [{"PostTypeId": 1}, {"Score": {"$gte": 20}}]}),
            ("findOne_Users_Id", "findOne", "perf_users", {"Id": user_id}),
            ("find_Users_Reputation_gte_1000", "find", "perf_users", {"Reputation": {"$gte": 1000}}),
            ("find_Comments_PostId", "find", "perf_comments", {"PostId": comment_post_id}),
            ("findOne_Tags_TagName", "findOne", "perf_tags", {"TagName": tag_name}),
        ]

        print(f"--- 3. Lectures (moyenne sur {NB_REPETITIONS} exécutions) ---")
        for nom_test, func_name, table, filtre in requetes:
            res, duree_ms, octets = mesurer_api(
                db, table, func_name, filtre, repetitions=NB_REPETITIONS
            )
            volumes_octets[nom_test] = octets
            nb_trouves = (1 if res is not None else 0) if func_name == "findOne" else len(res or [])
            mesures[nom_test] = duree_ms
            print(
                f"  {nom_test:<32} : {duree_ms:>8.2f} ms "
                f"({nb_trouves} rés., {octets} octets)"
            )

        print("--- 4. Mise à jour et suppression ---")
        _, duree_upd, _ = mesurer_api(
            db, "perf_posts", "updateOne", {"Id": post_id}, {"$set": {"_vu": True}}
        )
        mesures["updateOne_Posts_Id"] = duree_upd
        print(f"  updateOne_Posts_Id               : {duree_upd:>8.2f} ms")

        _, duree_del, _ = mesurer_api(db, "perf_posts", "deleteOne", {"Id": -999})
        mesures["deleteOne_Posts_Id"] = duree_del
        print(f"  deleteOne_Posts_Id               : {duree_del:>8.2f} ms")

        sauvegarder_resultats(label, nb_docs, mesures, volumes_octets, tout_charger, partitionne)

    finally:
        for table in tables.values():
            try:
                db.execute(table, "delete")
            except Exception:
                pass

    return mesures, volumes_octets


def afficher_tableau_recapitulatif(resultats: dict[str, dict]) -> None:
    """Affiche un tableau comparatif complet des 4 configurations testées."""
    print("\n" + "=" * 98)
    print("TABLEAU RÉCAPITULATIF GLOBAL (temps en ms)")
    print("=" * 98)

    cles = [
        ("sans_idx_part", "Sans Idx / Part."),
        ("avec_idx_part", "Avec Idx / Part."),
        ("sans_idx_mono", "Sans Idx / Mono"),
        ("avec_idx_mono", "Avec Idx / Mono"),
    ]

    header = f"{'Opération':<32} | " + " | ".join(f"{titre:>13}" for _, titre in cles)
    print(header)
    print("-" * len(header))

    toutes_operations = list(resultats["sans_idx_part"].keys())
    for op in toutes_operations:
        valeurs = " | ".join(
            f"{resultats[cle].get(op, 0.0):>10.2f} ms" for cle, _ in cles
        )
        print(f"{op:<32} | {valeurs}")

    print("=" * 98)
    print(f"Détails complets sauvegardés dans '{RESULTS_FILE}' et '{READ_VOLUME_RESULTS_FILE}'.")


def main() -> None:
    tout_charger = "--all" in sys.argv[1:]
    limit = None if tout_charger else DEFAULT_LIMIT

    db = DocumentDBClient(NODE_URL)
    try:
        info = db.check_health()
        print(f"Connecté au nœud '{info.get('node')}' ({NODE_URL}) | Peers : {info.get('peers')}")
    except httpx.RequestError as e:
        print(f"Erreur : impossible de joindre l'API sur {NODE_URL} ({e}).")
        print("Vérifiez que votre port-forward Kubernetes est actif (ex: kubectl port-forward pod/documentdb-0 8000:8000 -n tp-dev-ops).")
        sys.exit(1)

    print(f"\nChargement des fichiers XML en mémoire (mode --all={tout_charger})...")
    fichiers = {
        "Tags": "Tags.xml",
        "Users": "Users.xml",
        "Posts": "Posts.xml",
        "Comments": "Comments.xml",
    }
    donnees = {}
    nb_docs = {}
    for nom, fichier in fichiers.items():
        donnees[nom] = charger_xml(fichier, limit=limit)
        nb_docs[nom] = len(donnees[nom])
        print(f"  - {nom:<10} : {nb_docs[nom]} documents chargés")

    warmup_cluster(db)

    scenarios = [
        ("sans_idx_part", False, True),
        ("avec_idx_part", True, True),
        ("sans_idx_mono", False, False),
        ("avec_idx_mono", True, False),
    ]

    resultats_globaux = {}

    try:
        for cle, avec_index, partitionne in scenarios:
            mesures, _ = run_scenario(
                db=db,
                donnees=donnees,
                nb_docs=nb_docs,
                avec_index=avec_index,
                partitionne=partitionne,
                tout_charger=tout_charger,
            )
            resultats_globaux[cle] = mesures

        afficher_tableau_recapitulatif(resultats_globaux)
    finally:
        db.close()


if __name__ == "__main__":
    main()
