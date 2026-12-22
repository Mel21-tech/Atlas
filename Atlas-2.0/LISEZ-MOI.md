# ATLAS 2.0 — moteur autonome de simulation

Portefeuille initial : **100 € fictifs**. Aucun compte de trading, aucune clé de courtier, aucune route d'exécution financière. Les seules requêtes à Kraken sont publiques (catalogue, tickers, bougies). Ne pas connecter à un compte réel.

## Démarrer sans installation de dépendances

Installe Python 3.12 (ou plus récent ; sur Windows, si le fuseau Europe/Paris est introuvable, installe `python -m pip install tzdata`), décompresse le ZIP, ouvre un terminal dans le dossier `Atlas-2.0`.

### Démonstration isolée (sans Internet)

```bash
python server.py --demo
```

Ouvre http://127.0.0.1:8080. Les actifs DEMO-* et leurs cours sont synthétiques. Le portefeuille de démonstration est enregistré dans `data/demo.sqlite`. Les simulations peuvent ne prendre aucune position, ce qui est un comportement attendu quand les validations échouent.

### Cours publics Kraken / opérations fictives uniquement

```bash
python server.py
```

Ouvre la même URL. Aucun identifiant Kraken n'est requis. Base différente : `data/atlas.sqlite`. La base de données commence à 100 € et se conserve entre les redémarrages. Le processus démarre le scan automatiquement à la première installation. Il mémorise son état (pause, arrêt, verrou) et ne redémarre jamais de nouvelles entrées contre cet état.

**La fermeture de Safari n'arrête pas ce moteur**. La fermeture du terminal, l'arrêt de l'ordinateur ou la perte de connexion, eux, l'interrompent. Pour fonctionner jour et nuit, il faut héberger le processus Python sur un serveur permanent.

## Installer sur un VPS permanent

Cette version est livrée sous forme de code à déployer, **pas déjà hébergée**. GitHub Pages ne peut exécuter ce processus. L'interface est servie par le moteur pour que les commandes et données restent sur le même domaine et ne soient pas exposées à tous.

Sur un serveur Linux avec Docker et Docker Compose :
1. Transférer le dossier Atlas-2.0 vers le serveur. Conserver une seule instance du moteur par base.
2. Copier `.env.example` en `.env` et définir un mot de passe unique d'au moins 12 caractères. Ne pas publier `.env`.
3. Lancer `docker compose up -d --build` puis vérifier `docker compose logs -f atlas`.
4. Le service écoute uniquement sur 127.0.0.1:8080 du VPS (port non ouvert au public). Installer un reverse proxy HTTPS (certificat valide) pointant vers cette adresse. Le proxy doit transmettre le Host d'origine. **Ne pas publier le serveur HTTP en clair** ; Basic Auth exige HTTPS. Restreindre le pare-feu, garder le volume persistant, limiter l'accès au propriétaire.
5. Ouvrir le domaine HTTPS configuré depuis Safari. Les commandes de pause et d'arrêt restent possibles. Le redémarrage du conteneur reprend la base persistante et l'état précédent.

Pas de VPS, de domaine ou de service payant provisionné par ce ZIP. Un coût d'hébergement et éventuellement des licences de données futures sont à prévoir. Pas de garantie de disponibilité ; sauvegardes régulières et surveillance des pannes restent nécessaires.

## Fonctionnalités

- Accueil : valorisation, cash, frais, résultat réalisé, historique de valorisation, positions ouvertes, état réel du moteur et ancienneté des cotations.
- Marchés : découverte dynamique des paires spot cotées en EUR du catalogue public Kraken, hors devises/stablecoins connus. Nombre disponible dépend du fournisseur. Recherche, tri, pagination, sélection par actif. Les analyses tournent progressivement ; 1 couple actif/intervalle par cycle d’analyse cible de 2,5 secondes (ralenti par les limites et erreurs de flux), avec priorité alternée aux actifs liquides et aux positions. Les cotations et protections tournent séparément toutes les 30 secondes environ. Le catalogue est plus large que le nombre d'actifs déjà analysés. Les paires sans données complètes OU incompatibles avec 100 € sont ignorées.
- Graphiques : chandeliers 5 min, 15 min, 1 h, 30 à 720 bougies selon disponibilité, zoom/pincement, navigation dans le passé, agrandissement ; supports/résistances et niveaux de position. Horodatage Paris.
- Intelligence : indicateurs techniques, trois stratégies (tendance, cassure, retour à la moyenne), MACD, bandes de Bollinger, tendance linéaire et détection expérimentale de structure, apprentissage supervisé (régression logistique). Entraînement par actif/intervalle sur les 70 % initiaux ; labels futurs nets hypothétiques, exclusion des labels traversant la coupure. Validation sur les 30 % suivants avec opérations proxy espacées, minimum d'observations et critères de résultat. Réentraînement lors des scans ; garde supplémentaire suspendant une stratégie après au moins huit clôtures fictives récentes et un bilan cumulé négatif. L'apprentissage n'est pas un grand modèle de langage et n'a ni conscience ni expertise garantie. Le score produit n'est pas une probabilité validée de gain.
- Gestion du risque : entrée seulement avec signal et validation, spreads vérifiés, taille cible limitée par une estimation de perte (0,5 % du portefeuille) et une limite de position (20 %), exposition agrégée cible 60 %, quatre positions maximum, sans levier ; stop loss, objectif, stop suiveur, durée maximale, verrou global de baisse 10 % ou 3 % sur la journée Paris. La pause bloque les entrées mais garde les protections ; l'arrêt liquide aux prochains cours disponibles. Ni stops ni seuils ne garantissent un prix de sortie ni une perte maximale. Les prix sont observés par interrogation périodique et incluent un glissement hypothétique. Frais hypothétiques 0,40 % par côté, glissement 0,05 % par côté. Le spread réel observé est utilisé sur le ticker, le test historique emploie une approximation. Les ordres minimaux de quantité et de montant sont vérifiés.
- Historique : opérations paginées, filtrage, montant, frais, gains et pertes nets ; graphique et données archivés au moment de l'entrée, stratégie et score de validation, stop et objectif, bilan de sortie. Les données observées restent en SQLite. Pas de rattrapage artificiel des exécutions durant les interruptions.
- Recherche CSV : fichier au format `timestamp,open,high,low,close,volume` (timestamp Unix secondes, bougies chronologiques et régulières) sur 5/15/60 min, max 10 000 bougies. Cette analyse est indépendante des positions ; elle permet d'étudier actions, devises, matières premières, ETF, indices et autres actifs sur des données fournies. Les périodes fermées et les trous doivent être traités par le fournisseur avant import ; aucune bougie inventée. Il est recommandé de disposer de séries couvrant plusieurs régimes de marché.

## Limites importantes

Le moteur part d'une nouvelle base 2.0 ; il ne récupère pas l'historique local 1.9. Pour l'instant seuls les actifs crypto spot EUR disposant d'un flux `AssetPairs/Ticker/OHLC` sont automatiquement suivis. Forex/actions/indices/ETF/matières premières en direct, analyse fondamentale, annonces macro et sentiment/actualités ne sont **pas connectés** : nécessitent des fournisseurs, droits de données, sessions et devises corrects. Aucun grand modèle de langage n'est intégré. La validation utilise un proxy à horizon fixe et non un backtest complet du système de stops ; le nombre de bougies est limité par la source. Il faut une évaluation indépendante de long terme et des tests de pannes supplémentaires avant toute utilisation autre que la simulation. Les règles et seuils sont des hypothèses de développement, pas des recommandations financières.

La base reste en simulation même en mode Kraken. Les pertes fictives sont possibles, et une simulation positive ne prouve pas une rentabilité future. La boucle ne négocie pas si les signaux ne répondent pas aux conditions ; la démo ne force aucune opération.

Un verrou de risque ne peut pas être contourné depuis l'interface : analyser l'historique d'abord. Pour repartir en nouveau test, arrêter le serveur, faire une sauvegarde cohérente de la base fermée, puis utiliser un nouveau dossier `--data` (ne pas supprimer les journaux antérieurs). La base doit être montée de manière persistante ; ne pas lancer deux processus sur la même base.

## Vérification

```bash
python tests/test_engine.py
python tests/test_http.py
```

Test d'interface facultatif : installer Playwright et Chromium puis `python tests/test_ui.py`. Le test lance un serveur de démonstration local, vérifie les tailles d'écran et confirme la poursuite du scan après fermeture du navigateur. Les cotations directes Kraken ne sont pas garanties dans une plateforme bloquant les appels Internet.

## Sources techniques

- Kraken : https://support.kraken.com/articles/360000919986-public-endpoint-examples-you-can-try-them-directly-in-a-web-browser-
- Historique OHLCVT : https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data
- Documentation GitHub Pages : https://docs.github.com/fr/pages/getting-started-with-github-pages/what-is-github-pages
