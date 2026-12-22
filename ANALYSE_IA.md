# ATLAS Knowledge 1.3 | Analyse assistée

La veille enregistre les titres et les extraits. Un service indépendant lit les nouvelles publications et prépare une comparaison avec les fiches du socle initial. Seule une annotation saisie et validée par l’utilisateur entre dans les réponses documentaires. Aucun accès à un courtier.

## Mise à jour Docker

1. Sauvegarder le volume atlas_data à l’arrêt et conserver le fichier .env privé et le nom de projet Compose de la V1.2. Les nouvelles tables SQLite sont créées au premier lancement. Pour une première installation, commencer par INSTALLATION.md et VEILLE.md. Garder l’application privée.
2. Dans .env, renseigner OPENAI_API_KEY et OPENAI_MODEL avec un modèle accessible compatible Responses et sorties structurées JSON Schema. Ne jamais transmettre la clé dans le chat. Ajouter les réglages ci-dessous pour activer les appels payants. La valeur livrée AUTO_ANALYSE=0 évite une facturation dès l’installation.

```dotenv
AUTO_ANALYSE=1
AI_DAY=3
AI_MONTH=60
```

3. Pour un premier essai, fixer AI_DAY à 1. Dans le dossier du projet, exécuter les commandes suivantes.

```bash
docker compose up -d --build
docker compose exec veille python -m app.watch --once
docker compose logs --tail=40 analyse
```

Le service analyse examine la file au démarrage puis toutes les 15 minutes. Pour lancer un passage immédiat après la collecte, utiliser `docker compose exec analyse python -m app.analysis --once`. Actualiser avec « Afficher la veille ». Contrôler le statut de chaque flux, le compteur de tentatives et la première citation en ouvrant la publication. Le statut « configurée » indique les réglages du serveur web, pas la santé du processus. Vérifier les journaux du service analyse.

Pour suspendre uniquement les analyses, utiliser `docker compose stop analyse`. Pour une désactivation durable, remettre AUTO_ANALYSE à 0 et relancer Docker Compose. Les synthèses manuelles restent possibles avec clé et modèle. Fixer AI_DAY à 0 pour bloquer aussi les synthèses manuelles.

## Essai Windows sans Docker

Suivre CONNAISSANCES.md puis VEILLE.md. Dans PowerShell, après installation des dépendances, utiliser les commandes suivantes dans une fenêtre supplémentaire. Les variables doivent aussi être définies dans la session du serveur web avant son lancement pour aligner les réglages. Le fichier .env est chargé par Compose uniquement.

```powershell
$env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new('',(Read-Host 'Clé API' -AsSecureString)).Password
$env:OPENAI_MODEL = Read-Host 'Identifiant du modèle'
$env:AUTO_ANALYSE = '1'
$env:AI_DAY = '1'
$env:AI_MONTH = '60'
.\.venv\Scripts\python.exe -m app.analysis --once
```

Enlever --once pour laisser tourner. Les processus doivent partager le même dossier data. Fermer la session après utilisation.

## Lire les résultats

- Les pages HTML du même hôte officiel sont lues sans redirection. Au maximum 8 000 caractères issus des premiers paragraphes sont transmis. Les paragraphes peuvent être incomplets ou non pertinents. Pour un PDF, une page inaccessible ou trop courte, seul l’extrait RSS de 650 caractères maximum est exploité. Aucun PDF n’est analysé intégralement. Sous 120 caractères ou 18 mots, aucune demande IA.
- Le passage et jusqu’à deux fiches proches sont transmis à OpenAI. Le service automatique ne transmet ni note privée, ni CSV, ni jeton ATLAS. Les synthèses manuelles peuvent inclure des annotations relues. La sélection des fiches reste lexicale. Pas de comparaison exhaustive entre publications.
- Le brouillon affiche le mode de lecture, la date UTC, le modèle, un extrait littéral vérifié de 8 à 18 mots, les limites et les rapprochements. La confiance est déclarative. Une citation exacte ne démontre ni causalité ni exactitude de l’interprétation. Vérifier dates, unités, périmètres et contexte. La mention contradiction demande une relecture. Saisir sa propre conclusion dans la zone de note avant intégration.
- Les brouillons restent dans SQLite avec une empreinte du passage. Les versions remplacées sont écartées des réponses selon les règles de VEILLE.md. Une modification de page sans changement du flux peut passer inaperçue.
- Les tentatives sont réservées avant envoi et comptées même en cas d’erreur. Les quotas concernent ensemble questions et analyses de cette base par jour et mois UTC. Aucun plafond en euros. Les tarifs dépendent du modèle et du volume. Les autres applications utilisant la clé ne sont pas couvertes.
- Si une analyse échoue, vérifier la clé, le modèle et la disponibilité du service. Le bouton de remise en file autorise un nouvel essai potentiellement facturé. Un traitement interrompu est marqué après 30 minutes lors d’un prochain passage disponible. Aucun nouvel essai automatique sur un brouillon rejeté.

## Contrôle hors ligne

Exécuter `python -m unittest discover -s tests` depuis le dossier du projet. Les tests utilisent des sources et réponses simulées. Les services réels nécessitent une vérification sur le serveur. Conserver la clé hors du dépôt et ne jamais partager la base de travail sans examiner les droits et les notes privées.
