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

## Déploiement sur Kubernetes

L'application est configurée pour tourner sur un cluster Kubernetes avec 3 répliques (`documentdb-0`, `documentdb-1`, `documentdb-2`) disposant chacune de leur propre volume persistant (`PVC`).

### 1. Préparation de l'image Docker
Construire l'image localement et l'importer dans le démon du cluster **Kind** :
```bash
docker build -t tp-dev-ops-database:latest .
kind load docker-image tp-dev-ops-database:latest
```

### 2. Application du manifeste Kubernetes
Déployer le namespace (`tp-dev-ops`), le Service Headless et le StatefulSet :
```bash
kubectl apply -f k8s.yaml
```

### 3. Supervision avec `k9s`
Lancer l'outil de monitoring en terminal :
```bash
k9s
```
- Basculer sur le bon namespace en tapant `:` puis `ns`, et sélectionner **`tp-dev-ops`**.
- Vérifier que les 3 pods sont à l'état `Running` et que les volumes associés sont `Bound`.
- **Raccourcis utiles :** `l` pour afficher les logs d'un pod, `s` pour ouvrir un shell interne.

### 4. Validation de la réplication inter-pods
Ouvrir un tunnel local vers le premier nœud (`documentdb-0`) :
```bash
kubectl port-forward pod/documentdb-0 8000:8000 -n tp-dev-ops
```

Dans un second terminal, exécuter une requête d'écriture via l'API REST :
```bash
curl -X POST "http://localhost:8000/db/posts/insertOne" \
     -H "Content-Type: application/json" \
     -d '{"args": [{"id": 999, "title": "Test K8s", "body": "Validation de la réplication"}]}'
```
*La réponse JSON retourne le statut d'exécution ainsi que l'état de synchronisation vers les autres pairs dans le champ `replicated_to`.*

---

## Arrêt et nettoyage
### Environnement Docker Compose

```bash
# Arrêter les conteneurs (conserve les données)
docker compose down

# Arrêter les conteneurs et supprimer les volumes (efface les données)
docker compose down -v
```

### Environnement Kubernetes
```bash
# Supprimer l'ensemble des ressources déployées via le manifeste
kubectl delete -f k8s.yaml
```
