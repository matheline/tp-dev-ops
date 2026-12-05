# Image Linux légère qui contient Python 3.12
FROM python:3.12-slim

# Définit /app comme dossier courant dans le conteneur
WORKDIR /app

# Copie le code et les données initiales dans l'image
COPY src/ ./src/
COPY data/ ./data/

# Sépare les données du conteneur pour pouvoir les conserver dans un volume
VOLUME ["/app/data"]

# Démarre l'interface en ligne de commande de la base
CMD ["python", "src/main.py"]