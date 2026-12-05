# TP DevOps

Eve Turchet, Matheline Chevalier, Alexis Gaudray Bouju

## Démarrage rapide avec Docker

### 1. Construire l'image et démarrer le conteneur
```bash
docker compose up --build -d
```

### 2. Lancer l'invite de commande interactive (CLI)
Depuis l'intérieur du conteneur :
```bash
docker compose exec database python src/main.py
```

*(Optionnel)* Depuis la machine hôte si le port `8001` est exposé :
```bash
NODE_URL=http://localhost:8001 python src/main.py
```

## Exemples de commandes dans la CLI

La syntaxe suit le format `db.<collection>.<fonction>(<arguments>)` :

```javascript
// Insérer un document
db.users.insertOne({"nom": "Alice", "age": 25})

// Insérer plusieurs documents
db.users.insertMany([{"nom": "Bob", "age": 30}, {"nom": "Charlie", "age": 22}])

// Rechercher des documents
db.users.find({"age": {"$gte": 25}})
db.users.findOne({"nom": "Alice"})

// Mettre à jour un document
db.users.updateOne({"nom": "Alice"}, {"$set": {"age": 26}})

// Supprimer un document
db.users.deleteOne({"nom": "Charlie"})

// Créer un index
db.users.createIndex("nom")

// Quitter la CLI
exit
```

## Lancer les tests de performance

Exécuter les benchmarks directement dans le conteneur (nécessite les fichiers XML dans `data/movies-stackexchange/`) :

```bash
# Test sans index (5000 documents max par fichier)
docker compose exec database python test_perf.py sans_index

# Test avec index et comparaison avec la mesure précédente
docker compose exec database python test_perf.py avec_index

# Comparaison stockage partitionné vs fichier unique
docker compose exec database python test_perf.py --compare-partitions
```

## Arrêt et nettoyage

```bash
# Arrêter les conteneurs (conserve les données)
docker compose down

# Arrêter les conteneurs et supprimer les volumes (efface les données)
docker compose down -v
```
