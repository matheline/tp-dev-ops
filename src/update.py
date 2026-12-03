import copy
import glob
import json
import os
from filter import _match_filter
from partition import PARTITION_COUNT, PARTITION_KEY, partition_index, partition_path
from read import read
from index import createIndex


def write(table_name, docs):
    """Répartit les documents dans les fichiers de partition et actualise les index."""
    # Range chaque document dans la partition correspondant à sa clé
    os.makedirs(f"data/{table_name}_partitions", exist_ok=True)
    partitions = [[] for _ in range(PARTITION_COUNT)]
    for doc in docs:
        partition_number = partition_index(doc.get(PARTITION_KEY))
        partitions[partition_number].append(doc)

    for partition_number, partition_docs in enumerate(partitions):
        with open(partition_path(table_name, partition_number), "w", encoding="utf-8") as f:
            json.dump(partition_docs, f, indent=4, ensure_ascii=False)

    # Supprime l'ancien fichier unique de la table après partitionnement
    legacy_path = f"data/{table_name}.json"
    if os.path.exists(legacy_path):
        os.remove(legacy_path)
        
    # Mise à jour des indexs
    idx_files = sorted(glob.glob(f"data/{table_name}_*.idx"))
    for idx_file in idx_files:
        # On récupère le champ indexé
        field = os.path.basename(idx_file).removeprefix(f"{table_name}_").removesuffix(".idx")
        createIndex(table_name, field)


def set_(doc, champ, valeur):
    """Remplace la valeur d'un champ du document."""
    doc[champ] = valeur


def unset(doc, champ, _=None):
    """Supprime un champ du document s'il existe."""
    doc.pop(champ, None)


def inc(doc, champ, delta):
    """Ajoute une valeur à un champ numérique du document."""
    doc[champ] = doc.get(champ, 0) + delta


def rename(doc, ancien_nom, nouveau_nom):
    """Renomme un champ du document s'il existe."""
    if ancien_nom in doc:
        doc[nouveau_nom] = doc.pop(ancien_nom)


def min_(doc, champ, valeur):
    """Remplace le champ par la valeur si elle est plus petite."""
    if champ not in doc or valeur < doc[champ]:
        doc[champ] = valeur


def max_(doc, champ, valeur):
    """Remplace le champ par la valeur si elle est plus grande."""
    if champ not in doc or valeur > doc[champ]:
        doc[champ] = valeur


def push(doc, champ, valeur):
    """Ajoute une valeur à la liste du champ, en la créant si besoin."""
    if champ not in doc:
        doc[champ] = []
    doc[champ].append(valeur)


def pull(doc, champ, valeur):
    """Retire de la liste du champ toutes les occurrences de la valeur."""
    if champ in doc and isinstance(doc[champ], list):
        doc[champ] = [v for v in doc[champ] if v != valeur]


UPDATE_OPERATORS = {
    "$set": set_,
    "$unset": unset,
    "$inc": inc,
    "$rename": rename,
    "$min": min_,
    "$max": max_,
    "$push": push,
    "$pull": pull,
}


def _apply_update(doc, update_spec):
    """Applique toutes les opérations de mise à jour sur un document."""
    for op, fields in update_spec.items():
        if op not in UPDATE_OPERATORS:
            raise ValueError(f"Opérateur de mise à jour inconnu : {op}")
        func = UPDATE_OPERATORS[op]
        for champ, valeur in fields.items():
            func(doc, champ, valeur)


def _init_doc_from_filter(filter_spec):
    """Initialise un nouveau document à partir des égalités simples du filtre (pour upsert)."""
    new_doc = {}
    if isinstance(filter_spec, dict):
        for k, v in filter_spec.items():
            if not k.startswith("$") and not isinstance(v, dict):
                new_doc[k] = v
    return new_doc


def updateOne(table_name, filter, update, options=None):
    """Met à jour le premier document correspondant au filtre."""
    options = options or {}
    docs = read(table_name)
    matched = 0
    modified = 0
    upserted = False

    for doc in docs:
        if _match_filter(doc, filter):
            matched = 1
            avant = copy.deepcopy(doc)
            _apply_update(doc, update)
            if doc != avant:
                modified = 1
            break

    if matched == 0 and options.get("upsert", False):
        new_doc = _init_doc_from_filter(filter)
        _apply_update(new_doc, update)
        docs.append(new_doc)
        upserted = True

    if modified > 0 or upserted:
        write(table_name, docs)

    return {"matchedCount": matched, "modifiedCount": modified, "upserted": upserted}


def updateMany(table_name, filter, update, options=None):
    """Met à jour tous les documents correspondant au filtre."""
    options = options or {}
    docs = read(table_name)
    matched = 0
    modified = 0
    upserted = False

    for doc in docs:
        if _match_filter(doc, filter):
            matched += 1
            avant = copy.deepcopy(doc)
            _apply_update(doc, update)
            if doc != avant:
                modified += 1

    if matched == 0 and options.get("upsert", False):
        new_doc = _init_doc_from_filter(filter)
        _apply_update(new_doc, update)
        docs.append(new_doc)
        upserted = True

    if modified > 0 or upserted:
        write(table_name, docs)

    return {"matchedCount": matched, "modifiedCount": modified, "upserted": upserted}


def replaceOne(table_name, filter, nouveauDocument, options=None):
    """Remplace le premier document correspondant, ou l'insère en mode upsert."""
    options = options or {}
    docs = read(table_name)
    matched = 0
    modified = 0
    upserted = False

    for i, doc in enumerate(docs):
        if _match_filter(doc, filter):
            matched = 1
            remplacement = copy.deepcopy(nouveauDocument)
            if docs[i] != remplacement:
                docs[i] = remplacement
                modified = 1
            break

    if matched == 0 and options.get("upsert", False):
        docs.append(copy.deepcopy(nouveauDocument))
        upserted = True

    if modified > 0 or upserted:
        write(table_name, docs)

    return {"matchedCount": matched, "modifiedCount": modified, "upserted": upserted}
