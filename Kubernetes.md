# Guide de déploiement Kubernetes

---

## 1. Explication de l'architecture (`k8s.yaml`)

Pour assurer la persistance des données et la découverte réseau entre les nœuds de notre base de données distribuée, le manifeste repose sur trois briques principales :

1. **Namespace (`tp-dev-ops`) :** Isole l'ensemble des ressources de notre projet du reste du cluster.
2. **Service Headless (`clusterIP: None`) :** Permet aux pods de communiquer directement entre eux via des noms DNS stables et prévisibles (ex. `documentdb-0.documentdb-headless...`), indispensable pour que la variable d'environnement `PEERS` fonctionne.
3. **StatefulSet (`replicas: 3`) :** Déploie trois instances ordonnées (`documentdb-0`, `documentdb-1`, `documentdb-2`). Contrairement à un *Deployment* classique, le *StatefulSet* garantit une identité réseau fixe (`NODE_ID`) et associe automatiquement un volume persistant (`PersistentVolumeClaim` de 1 Go) dédié à chaque réplique.

---

## 2. Procédure d'installation et de test

### Étape 1 : Démarrer le cluster Kind et créer le namespace
Si aucun cluster Kind n'est actif (ou après un redémarrage de machine en cas d'erreur de certificat), créez le cluster puis le namespace dédié au projet :
```bash
kind create cluster
kubectl create namespace tp-dev-ops
```

### Étape 2 : Construire et charger l'image dans Kind
Votre cluster Kubernetes local (`Kind`) étant isolé dans un conteneur Docker, il n'a pas accès aux images locales par défaut. Exécutez ces deux commandes à la racine du projet :
```bash
docker build -t tp-dev-ops-database:latest .
kind load docker-image tp-dev-ops-database:latest
```

### Étape 3 : Déployer les ressources dans le namespace
Appliquez le manifeste en le liant explicitement au namespace `tp-dev-ops` :
```bash
kubectl apply -f k8s.yaml -n tp-dev-ops
```

### Étape 4 : Superviser le démarrage avec `k9s` (ou `kubectl`)
Lancez `k9s` pour suivre l'initialisation des ressources :
```bash
k9s
```
- Tapez **`:ns`**, appuyez sur Entrée et sélectionnez **`tp-dev-ops`**.
- Patientez jusqu'à ce que les 3 pods (`documentdb-0`, `documentdb-1`, `documentdb-2`) affichent le statut `Running` (vérifiable aussi via `kubectl get pods -n tp-dev-ops`).

### Étape 5 : Tester via la CLI interactive (`kubectl exec`)
Pour ouvrir l'invite de commande Python directement à l'intérieur du premier pod (équivalent de `docker compose exec`) :
```bash
kubectl exec -it documentdb-0 -n tp-dev-ops -- python src/main.py
```
Vous pouvez ensuite tester vos requêtes directement dans le terminal :
```javascript
db.users.insertOne({"nom": "Alice", "age": 25})
db.users.find()
```

### Étape 6 : Tester l'écriture et la réplication via l'API HTTP
1. **Rediriger le port du premier pod :**
   ```bash
   kubectl port-forward pod/documentdb-0 8000:8000 -n tp-dev-ops
   ```
2. **Insérer une donnée (dans un second terminal) :**
   ```bash
   curl -X POST "http://localhost:8000/db/posts/insertOne" \
        -H "Content-Type: application/json" \
        -d '{"args": [{"id": 999, "title": "Test Equipe", "body": "Réplication fonctionnelle"}]}'
   ```
   *Vérifiez dans le retour JSON que le champ `"replicated_to"` affiche `"ok"` pour les autres pods.*
3. **Vérifier la lecture sur un autre pod :**
   Coupez le premier `port-forward` (`Ctrl+C`), redirigez vers `documentdb-1` (`kubectl port-forward pod/documentdb-1 8000:8000 -n tp-dev-ops`), puis interrogez la base :
   ```bash
   curl -X POST "http://localhost:8000/db/posts/findOne" \
        -H "Content-Type: application/json" \
        -d '{"args": [{"id": 999}]}'
   ```

---

## 3. Commandes utiles (Maintenance & Nettoyage)

- **Vider les données d'un pod sans supprimer le volume persistant :**
  ```bash
  kubectl exec -it documentdb-0 -n tp-dev-ops -- sh -c "rm -rf data/*"
  ```
- **Redémarrer proprement les pods après une mise à jour de l'image :**
  ```bash
  kubectl rollout restart statefulset documentdb -n tp-dev-ops
  ```
- **Supprimer complètement le cluster Kind :**
  ```bash
  kind delete cluster --name kind
  ```