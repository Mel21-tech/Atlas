# ATLAS 1.2 — Veille documentaire

Le ZIP contient toute l’application. Ouvrir BASE_ATLAS.txt pour les 25 fiches de départ. CONNAISSANCES.md décrit la recherche, les limites des études et le lancement local. INSTALLATION.md détaille la configuration du serveur.

## Démarrer sur ton ordinateur
1. Extraire le ZIP. Dans le dossier atlas_v1, suivre le démarrage PowerShell de CONNAISSANCES.md et garder cette fenêtre ouverte.
2. Ouvrir une deuxième fenêtre PowerShell dans ce même dossier. Pour une première collecte immédiate, lancer la première commande. Pour continuer chaque jour, lancer ensuite la deuxième et laisser fonctionner le PC.

```powershell
.\.venv\Scripts\python.exe -m app.watch --once
.\.venv\Scripts\python.exe -m app.watch
```

3. Sur http://127.0.0.1:8000 entrer le jeton du serveur, puis cliquer sur « Afficher la veille ». Chaque flux affiche sa dernière tentative UTC et le nombre d’ajouts ou l’erreur. Le bouton consulte la base locale sans relancer les téléchargements.

## Déploiement continu Docker Compose
Configurer le domaine et le jeton selon INSTALLATION.md avant le lancement. Utiliser un accès privé. Pour reprendre une V1.1 sauvegarder le volume atlas_data et conserver le même nom de projet Compose ainsi que le .env privé. Ne jamais écraser .env avec l’exemple. Dans le dossier du projet lancer les commandes suivantes.

```bash
docker compose up -d --build
docker compose ps
docker compose exec veille python -m app.watch --once
docker compose logs --tail=40 veille
```

Le service veille ne reçoit aucune clé OpenAI. Il tente une collecte par jour à partir de 06 h UTC (07 h en hiver à Paris, 08 h en été). Régler WATCH_HOUR_UTC entre 0 et 23 dans .env pour Docker ou dans l’environnement du processus local. Redémarrer le service après modification. Un démarrage après l’heure rattrape le jour courant uniquement. Une tentative échouée se relance manuellement avec --once ou le jour suivant. Ne pas lancer deux collecteurs programmés sur des bases différentes. Pour suspendre la veille seule utiliser docker compose stop veille.

## Relire avant d’intégrer
- Ouvrir le lien officiel, lire le document et comparer les fiches suggérées. Le rapprochement utilise les mots du titre et quelques traductions. Il peut manquer un lien ou suggérer un rapprochement sans intérêt. Il ne tranche pas les contradictions.
- Résumer en français le résultat, la période, ce qui confirme ou contredit les fiches et les limites. Utiliser « Intégrer ma note » pour rendre cette annotation consultable par mots-clés dans la recherche et la synthèse. Ne pas y mettre de données privées. Les notes pertinentes et leurs liens peuvent être envoyés au modèle lors d’une synthèse configurée. Aucun appel IA pendant la collecte.
- « Écarter » conserve une référence pour éviter de la proposer à nouveau. « Rouvrir » retire la note des réponses. Le champ de recherche vide de la bibliothèque affiche le socle initial. Les notes figurent dans le filtre Relues de la veille. Les modifications d’une note remplacent son ancienne annotation.
- Fichier SQLite local data/watch.sqlite ou /data/watch.sqlite dans le volume. Sauvegarder avec les services arrêtés. Les publications restent en local sans expiration automatique.

## Périmètre de la veille
Répertoires officiels [BCE](https://www.ecb.europa.eu/home/html/rss.en.html) et [Fed](https://www.federalreserve.gov/feeds/feeds.htm). Les quatre URL exactes figurent dans app/watch.py. Le collecteur lit seulement les métadonnées et jusqu’à 650 caractères d’extrait présents dans les flux. Aucun téléchargement de PDF ni exploration du Web entier. Les flux sont principalement en anglais. Vérifier les droits avant toute redistribution.

Maximum 100 entrées par flux et par passage, 3 Mo par réponse. Seuls les liens du même hôte sont conservés en HTTPS. Les redirections sont refusées. Une indisponibilité, un format non pris en charge ou un flux vide peut nécessiter un contrôle manuel. La déduplication compare URL sans paramètres utm_ ni fragment et empreinte du titre et de l’extrait. Des copies sur d’autres URL peuvent subsister. Une modification du texte intégral seul est invisible. Une nouvelle empreinte sur la même URL crée une nouvelle version en attente et exclut la note précédente des réponses. L’ordre de version correspond à la première observation de chaque empreinte.

## Vérification hors ligne
Depuis le dossier atlas_v1 avec les dépendances installées, exécuter python -m unittest discover -s tests. Les flux des tests sont fictifs et leur base temporaire est séparée. Le contrôle final en ligne consiste à vérifier les quatre statuts du tableau, ouvrir un lien puis relancer --once. À contenu inchangé, la deuxième collecte doit afficher zéro ajout.

Aucune stratégie ne change automatiquement. Aucun compte de trading connecté.
