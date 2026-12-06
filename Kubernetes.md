# Guide de déploiement Kubernetes

---

## 1. Explication de l'architecture (`k8s.yaml`)

Pour assurer la persistance des données et la découverte réseau entre les nœuds de notre base de données distribuée, le manifeste repose sur trois briques principales :

1. **Namespace (`tp-dev-ops`) :** Isole l'ensemble des ressources de notre projet du reste du cluster.
2. **Service Headless (`clusterIP: None`) :** Permet aux pods de communiquer directement entre eux via des noms DNS stables et prévisibles (ex. `documentdb-0.documentdb-headless...`), indispensable pour que la variable d'environnement `PEERS` fonctionne.
3. **StatefulSet (`replicas: 3`) :** Déploie trois instances ordonnées (`documentdb-0`, `documentdb-1`, `documentdb-2`). Contrairement à un *Deployment* classique, le *StatefulSet* garantit une identité réseau fixe (`NODE_ID`) et associe automatiquement un volume persistant (`PersistentVolumeClaim` de 1 Go) dédié à chaque réplique.

---

## 2. Procédure d'installation et de test

### Étape 1 : Construire et charger l'image dans Kind
Votre cluster Kubernetes local (`Kind`) étant isolé dans un conteneur Docker, il n'a pas accès aux images locales par défaut. Exécutez ces deux commandes à la racine du projet :
```bash
docker build -t tp-dev-ops-database:latest .
kind load docker-image tp-dev-ops-database:latest
```

### Étape 2 : Déployer le cluster
Appliquez le fichier de configuration sur votre cluster :
```bash
kubectl apply -f k8s.yaml
```

### Étape 3 : Superviser le démarrage avec `k9s`
Lancez `k9s` pour suivre l'initialisation des ressources :
```bash
k9s
```
- Tapez **`:ns`**, appuyez sur Entrée et sélectionnez **`tp-dev-ops`**.
- Patientez jusqu'à ce que les 3 pods (`documentdb-0`, `documentdb-1`, `documentdb-2`) affichent le statut `Running`.

### Étape 4 : Tester l'écriture et la réplication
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