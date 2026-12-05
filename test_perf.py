"""
Utilisation :
    python3 test_perf.py                  # Lance le test (label = "sans_index", 5000 docs max/fichier)
    python3 test_perf.py avec_index       # Lance avec un label personnalisé et compare à la 1ère mesure
    python3 test_perf.py avec_index --all # Charge 100% des fichiers XML (plus long)
    python3 test_perf.py --compare-partitions # Compare stockage partitionné et fichier unique
"""

from datetime import datetime
import json
import os
import shutil
import sys
import time
import xml.etree.ElementTree as ET
import glob

# Permet d'importer les modules de src/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
import create
import delete
import read
import update
from create import insertMany, insertOne
from delete import delete as delete_table, deleteOne
from read import find, findOne
from update import updateOne
from index import createIndex

XML_DIR = os.path.join(os.path.dirname(__file__), "data", "movies-stackexchange")
RESULTS_FILE = "perf_results.json"
READ_VOLUME_RESULTS_FILE = "read_volume_results.json"
DEFAULT_LIMIT = 5000
NB_REPETITIONS = 3

CHAMPS_ENTIERS = {
    "Id", "PostTypeId", "Score", "ViewCount", "OwnerUserId",
    "Reputation", "UserId", "PostId", "Count",
}


def charger_xml(nom_fichier: str, limit: int | None = DEFAULT_LIMIT) -> list[dict]:
    """Lit un fichier XML de movies-stackexchange et retourne une liste de dictionnaires."""
    chemin = os.path.join(XML_DIR, nom_fichier)
    docs = []
    with open(chemin, "rb") as f:
        for _, elem in ET.iterparse(f, events=("end",)):
            if elem.tag == "row":
                doc = {}
                for cle, val in elem.attrib.items():
                    if cle in CHAMPS_ENTIERS:
                        doc[cle] = int(val)
                    else:
                        doc[cle] = val
                docs.append(doc)
                elem.clear()
                if limit is not None and len(docs) >= limit:
                    break
    return docs


def mesurer(fonction, *args, repetitions: int = 1):
    """Exécute `fonction(*args)` et retourne (dernier_resultat, temps_moyen_en_ms)."""
    total = 0.0
    resultat = None
    for _ in range(repetitions):
        debut = time.perf_counter()
        resultat = fonction(*args)
        total += (time.perf_counter() - debut) * 1000.0
    return resultat, round(total / repetitions, 2)


def configurer_stockage(partitionne: bool) -> None:
    writer = update.write

    if not partitionne:
        # Fonction write sans partitionnement
        def write_single_file(table_name, docs):
            # Supprime les partitions et réécrit la table en un seul fichier
            partition_dir = f"data/{table_name}_partitions"
            if os.path.isdir(partition_dir):
                shutil.rmtree(partition_dir)

            with open(f"data/{table_name}.json", "w", encoding="utf-8") as f:
                json.dump(docs, f, indent=4, ensure_ascii=False)

            for idx_file in glob.glob(f"data/{table_name}_*.idx"):
                field = os.path.basename(idx_file).removeprefix(
                    f"{table_name}_"
                ).removesuffix(".idx")
                createIndex(table_name, field)

        writer = write_single_file

    create.write = writer
    update.write = writer
    delete.write = writer


def sauvegarder_et_comparer(
    label: str, nb_docs: dict, mesures: dict, tout_charger: bool, partitionne: bool
) -> None:
    """Enregistre la mesure dans perf_results.json avec le mode --all et compare intelligemment."""
    if os.path.exists(RESULTS_FILE):
        with open(RESULTS_FILE, "r", encoding="utf-8") as f:
            historique = json.load(f)
    else:
        historique = []

    entree = {
        "label": label,
        "all_mode": tout_charger,
        "partitioned": partitionne,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "nb_docs": nb_docs,
        "mesures_ms": mesures,
    }
    historique.append(entree)

    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(historique, f, indent=2, ensure_ascii=False)

    print(f"\nMesures enregistrées dans {RESULTS_FILE} (label='{label}', --all={tout_charger}).")

    ref = None
    if label != "sans_index":
        for h in historique[:-1]:
            if (
                h["label"] == "sans_index"
                and h.get("all_mode", False) == tout_charger
                and h.get("partitioned", True) == partitionne
            ):
                ref = h
                break
    
    if not ref and len(historique) >= 2:
        for h in reversed(historique[:-1]):
            if (
                h["label"] != label
                and h.get("all_mode", False) == tout_charger
                and h.get("partitioned", True) == partitionne
            ):
                ref = h
                break

    if ref:
        print(f"\n=== Comparaison avec la référence : '{ref['label']}' (Mode --all={tout_charger}) ===")
        for nom, temps_actuel in mesures.items():
            temps_ref = ref["mesures_ms"].get(nom)
            if temps_ref is None or temps_actuel <= 0:
                continue
            facteur = temps_ref / temps_actuel
            print(f"  {nom:<32} : {temps_ref:>8.2f} ms -> {temps_actuel:>8.2f} ms  (x{facteur:.2f})")
    else:
        print(f"\n(Aucune référence précédente trouvée avec le même mode --all={tout_charger} pour comparer.)")

def sauvegarder_volume_lu(
    label: str, volumes_octets: dict, tout_charger: bool, partitionne: bool
) -> None:
    """Ajoute les volumes moyens lus aux résultats dédiés, sans toucher aux temps."""
    if os.path.exists(READ_VOLUME_RESULTS_FILE):
        with open(READ_VOLUME_RESULTS_FILE, "r", encoding="utf-8") as file:
            historique = json.load(file)
    else:
        historique = []

    historique.append({
        "label": label,
        "all_mode": tout_charger,
        "partitioned": partitionne,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "volume_lu_octets_moyen_par_requete": volumes_octets,
    })

    with open(READ_VOLUME_RESULTS_FILE, "w", encoding="utf-8") as file:
        json.dump(historique, file, indent=2, ensure_ascii=False)

    print(f"Volumes lus enregistrés dans {READ_VOLUME_RESULTS_FILE}.")

def run_benchmark(args: list[str], partitionne: bool, label_override: str | None = None) -> dict:
    tout_charger = "--all" in args
    labels = [a for a in args if not a.startswith("--")]
    label = label_override or (labels[0] if labels else "sans_index")
    limit = None if tout_charger else DEFAULT_LIMIT
    configurer_stockage(partitionne)

    os.makedirs("data", exist_ok=True)
    tables = {
        "Tags": ("Tags.xml", "perf_tags"),
        "Users": ("Users.xml", "perf_users"),
        "Posts": ("Posts.xml", "perf_posts"),
        "Comments": ("Comments.xml", "perf_comments"),
    }

    mesures = {}
    volumes_octets = {}
    nb_docs = {}
    donnees = {}

    try:
        print("=== 1. Insertion (insertMany) ===")
        for nom, (fichier_xml, table) in tables.items():
            delete_table(table)

            docs = charger_xml(fichier_xml, limit=limit)
            donnees[nom] = docs
            nb_docs[nom] = len(docs)

            _, duree_ms = mesurer(insertMany, table, docs)
            mesures[f"insertMany_{nom}"] = duree_ms
            print(f"  {nom:<10} ({len(docs):>6} docs) : {duree_ms:>8.2f} ms")

        _, duree_insert_one = mesurer(
            insertOne, "perf_posts", {"Id": -999, "Title": "Test perf", "Score": 1}
        )
        mesures["insertOne_Posts"] = duree_insert_one
        print(f"  insertOne  (1 doc Posts) : {duree_insert_one:>8.2f} ms")

        if label == "avec_index" or "avec" in label.lower():
            print("\n=== 1.5. Création des index (Mode avec index) ===")
            createIndex("perf_posts", "Id")
            createIndex("perf_posts", "OwnerUserId")
            createIndex("perf_posts", "Score")
            createIndex("perf_users", "Id")
            createIndex("perf_comments", "PostId")
            createIndex("perf_tags", "TagName")
            print("  -> Index générés avec succès.")
        else:
            print("\n=== 1.5. Nettoyage des index (Mode sans index) ===")
            for _, table in tables.values():
                for idx_file in glob.glob(f"data/{table}_*.idx"):
                    os.remove(idx_file)
            print("  -> Aucun index actif.")
                        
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
            ("findOne_Posts_Id", findOne, "perf_posts", {"Id": post_id}),
            ("findOne_Posts_Id_inexistant", findOne, "perf_posts", {"Id": -999999}),
            ("find_Posts_OwnerUserId", find, "perf_posts", {"OwnerUserId": owner_id}),
            ("find_Posts_Score_gte_50", find, "perf_posts", {"Score": {"$gte": 50}}),
            ("find_Posts_and", find, "perf_posts", {"$and": [{"PostTypeId": 1}, {"Score": {"$gte": 20}}]}),
            ("findOne_Users_Id", findOne, "perf_users", {"Id": user_id}),
            ("find_Users_Reputation_gte_1000", find, "perf_users", {"Reputation": {"$gte": 1000}}),
            ("find_Comments_PostId", find, "perf_comments", {"PostId": comment_post_id}),
            ("findOne_Tags_TagName", findOne, "perf_tags", {"TagName": tag_name}),
        ]

        print(f"\n=== 2. Requêtes de lecture (moyenne sur {NB_REPETITIONS} exécutions) ===")
        for nom_test, func, table, filtre in requetes:
            read.reset_read_bytes()
            res, duree_ms = mesurer(func, table, filtre, repetitions=NB_REPETITIONS)
            volumes_octets[nom_test] = round(
                read.get_read_bytes() / NB_REPETITIONS
            )
            nb_trouves = (1 if res is not None else 0) if func is findOne else len(res)
            mesures[nom_test] = duree_ms
            print(
                f"  {nom_test:<32} : {duree_ms:>8.2f} ms "
                f"({nb_trouves} résultat(s), {volumes_octets[nom_test]} octets lus/requête)"
            )

        print("\n=== 3. Mise à jour et suppression ===")
        _, duree_upd = mesurer(updateOne, "perf_posts", {"Id": post_id}, {"$set": {"_vu": True}})
        mesures["updateOne_Posts_Id"] = duree_upd
        print(f"  updateOne_Posts_Id               : {duree_upd:>8.2f} ms")

        _, duree_del = mesurer(deleteOne, "perf_posts", {"Id": -999})
        mesures["deleteOne_Posts_Id"] = duree_del
        print(f"  deleteOne_Posts_Id               : {duree_del:>8.2f} ms")

        sauvegarder_volume_lu(label, volumes_octets, tout_charger, partitionne)
        sauvegarder_et_comparer(label, nb_docs, mesures, tout_charger, partitionne)

    finally:
        for _, table in tables.values():
            delete_table(table)

    return mesures


def main() -> None:
    # Récupère les options et distingue la comparaison d'un test simple
    args = sys.argv[1:]
    comparer_partitions = "--compare-partitions" in args
    args = [arg for arg in args if arg not in {"--compare-partitions", "--no-partition"}]
    label = next((arg for arg in args if not arg.startswith("--")), "sans_index")

    if comparer_partitions:
        # Lance les mêmes tests dans les deux modes de stockage
        mesures_partitionnees = run_benchmark(
            args, True, f"{label}_partitionne"
        )
        mesures_non_partitionnees = run_benchmark(
            args, False, f"{label}_sans_partition"
        )
        print("\n=== Comparaison directe : partitionné / fichier unique ===")
        for nom, temps_partitionne in mesures_partitionnees.items():
            temps_non_partitionne = mesures_non_partitionnees.get(nom)
            if temps_non_partitionne is None or temps_partitionne <= 0:
                continue
            # Un facteur supérieur à 1 indique que les partitions sont plus rapides
            facteur = temps_non_partitionne / temps_partitionne
            print(
                f"  {nom:<32} : {temps_partitionne:>8.2f} ms -> "
                f"{temps_non_partitionne:>8.2f} ms  (partitionné x{facteur:.2f})"
            )
    else:
        # Par défaut, garde le partitionnement sauf si --no-partition est fourni
        run_benchmark(args, "--no-partition" not in sys.argv[1:])


if __name__ == "__main__":
    main()
