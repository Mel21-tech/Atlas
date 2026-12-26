# ATLAS 6.0 — moteur autonome de simulation

Portefeuille initial : **1 000 $ fictifs**. Aucun compte de trading, aucune clé de courtier, aucun ordre réel. Les requêtes à Kraken sont publiques (catalogue, cours, bougies).

## Nouveautés 3.0 et 4.0

- **Marchés en dollars** : cryptos, or (PAXG, XAUT) et devises face au dollar (euro, livre, dollar australien). Les actions n'y sont pas.
- **6 positions** en même temps, 60 % investi au maximum, donc 10 % maximum par position (20 % avant).
- **Actualités** (Al Jazeera, NPR, Réserve fédérale, BCE, Cointelegraph, Decrypt), relues toutes les 10 minutes et notées par mots-clés, sans service d'IA. Elles réduisent une mise ou bloquent un achat ; elles n'en déclenchent jamais et n'augmentent jamais le risque. Après 6 h sans aucun flux, elles sont ignorées et l'interface le dit. Les seuils sont des hypothèses, non validées sur l'historique.
- **Notifications** : achat, vente avec résultat, bilan à 20 h (Paris), tension extrême, verrou de perte, moteur bloqué, retour après une panne.
- **Stratégie 4.0, suivi de tendance en 4 h.** Rejouées sur de vrais cours (BTC 2018-2024, ADA, ETH, XRP début 2018, environ 6 000 trades), les anciennes règles en 1 h gagnaient à peu près 0 % avant frais, donc perdaient les 0,85 % de coûts à chaque aller-retour. Filtrer les achats « trop tardifs » n'y changeait rien. Règles actuelles : prix au-dessus de sa moyenne sur 200 bougies de 4 h, plafond de 20 bougies dépassé, volume 1,15 fois la moyenne, mouvement moyen d'au moins 0,6 % ; stop à 3 ATR puis suiveur à 5 ATR ; ni objectif ni durée maximale.
- **Mesure de ces règles** : BTC 2015-2024 et trois altcoins début 2018, 194 trades, +2,57 % en moyenne après frais, 43 % de gagnants, jusqu'à 6 pertes de suite, et des pertes en 2021-2022. Limite importante : des achats pris au hasard au-dessus de la moyenne 200 font presque aussi bien. L'avantage vient de la tendance de fond et de la durée, pas d'un point d'entrée magique. Il disparaît quand le marché baisse longtemps.
- **Garde-fous** : achat dans les 45 minutes après la clôture, prix pas trop loin du signal ni repassé sous le plafond, pause de 5 jours sur un marché après une perte, jetons collés au dollar écartés. Chaque perte reçoit une cause, visible dans Stats.
- **Marché global** : pas d'achat quand le Bitcoin est sous sa moyenne de 100 jours (réglable). Sur les mêmes données, le gain moyen passe de +2,57 % à +2,70 % et 2021-2022 de -0,53 % à +2,22 %. Les trades évités étaient quand même légèrement positifs en moyenne (+1,33 %) : c'est une protection, pas un gain assuré. Elle a été ajoutée après un rejeu à -4,3 % par trade sur l'automne 2026, **et n'a pas corrigé cette période** : -5,3 % par trade (97 trades, 13 % de gagnants, 58 marchés en baisse de 29 % en moyenne). La stratégie n'est donc pas validée sur le marché actuel.
- **Paris à la baisse (4.1)**, réglables : seulement quand le Bitcoin est sous sa moyenne de 100 jours, sur les marchés où Kraken autorise la vente à découvert. Prix sous sa moyenne 200, plancher de 20 bougies cassé, volume. Stop à 2 ATR puis suiveur à 3 ATR, sans levier, emprunt simulé à 0,02 % à l'ouverture puis toutes les 4 h, rachat forcé à 1,8 fois le prix d'entrée. **Mesure défavorable** : -0,67 % par trade sur 168 trades (BTC 2015-2024, ADA, ETH, XRP début 2018), +0,83 % sur les seuls altcoins de 2018 (40 trades).
- **Dossier obligatoire (5.0)** : dix points avant tout ordre (graphique 4 h, tendance sur 50 jours, marché global, peur et avidité, actualité, géopolitique, fiche du projet, liquidité du carnet, passé de la règle sur ce marché, risque). Un point bloquant, une information manquante ou plus de 3 points de prudence : aucun ordre. L'actualité est lue par mots-clés, pas comprise. Seuls le graphique, les 50 jours et le marché global ont pu être testés sur le passé.
- **Types d'ordres (5.0)** : Buy/Sell by Market, Limit, Stop, Stop Limit, toujours avec stop loss et take profit. Limit : attend 48 h le retour au niveau cassé. Stop : attend la cassure jusqu'à la bougie suivante, seulement si le dossier a au plus une prudence. Stop Limit : même chose quand le marché bouge de plus de 2 % par bougie.
- **Mesure de la 5.0** (BTC 2015-2024, ADA, ETH, XRP début 2018, ordres au marché et Limit) : hausse +4,0 % par trade sur 130 trades, 43 % de gagnants ; baisse -0,1 % sur 148 trades. Sur la hausse, les ordres Stop testés seuls faisaient moins bien (+2,1 %).
- **Sources** : fiches CoinGecko (accès sans clé, `COINGECKO_KEY` facultatif), indice alternative.me.
- **5 $ / 10 $ (5.1)** : la mise est calculée pour perdre 5 $ au premier stop et gagner 10 $ à l'objectif, frais compris, avec 20 % du portefeuille au maximum. Un saut de prix peut faire perdre un peu plus ; un marché très calme fait risquer moins. Sur le passé, viser 10 $ rapporte moins à la hausse que laisser courir (+1,55 $ contre +2,58 $ par trade) ; à la baisse cela ne change presque rien (-0,14 $ contre -0,28 $).
- **Surveillance (5.1)** : toutes les 30 secondes, chaque position est réexaminée. Sortie immédiate si le marché global se retourne, si une bougie de 4 h part de plus de 2 ATR à contre-sens, si une nouvelle grave tombe sur l'actif, si la tension mondiale devient extrême (achats, sauf l'or) ou si le carnet se vide. Seules les deux premières règles ont pu être testées sur le passé. Sortir dès que le prix repasse légèrement le niveau a été testé et écarté : +0,53 $ au lieu de +1,55 $ par achat.
- **Test sur le passé (5.2)** : `backtest.py` rejoue le vrai moteur (types d'ordres, stops, suivi, 6 positions, frais, verrous) sur deux ans de prix horaires Coinbase, une fois par semaine, dans un processus séparé. Dans une bougie, le prix défavorable passe toujours en premier. Non rejoués : actualités, fiches, carnets d'ordres, avis de l'IA. Biais : la liste des marchés est celle d'aujourd'hui, le verrou journalier y est levé le lendemain, et le verrou des 10 % est daté mais n'arrête pas le test.
- **Poids des frais (5.2)** : aucun ordre si les frais dépassent 28 % de la perte prévue.
- **Analyste IA (5.2)** : avec la variable `ANTHROPIC_API_KEY`, un modèle Claude lit les nouveaux articles toutes les 10 minutes, les résume et juge leur effet par actif, puis relit chaque trade avant l'ordre. Il peut bloquer un trade ou faire sortir plus tôt, jamais en ouvrir un ni augmenter une mise. Plafond : 0,50 $ par jour (`ANALYST_DAILY_USD`). Modèle : `ANALYST_MODEL` (par défaut `claude-haiku-5-5`). Sans clé, les mots-clés restent utilisés.
- **Nouveau départ (5.2)** : Réglages > Nouveau départ remet 1 000 $ et archive l'ancien journal dans la base.
- **Multiplicateur (5.3)** : ×1 à ×10 dans Réglages. La mise reste la même, la taille du trade est multipliée, donc le gain et la perte aussi. Il est baissé tout seul si le stop coûtait plus de 60 % de la mise. Fermeture forcée quand il reste 20 % de la mise. Emprunt simulé : 0,02 % toutes les 4 h. Les verrous suivent : 3 % par jour et 10 % au total, multipliés, plafonnés à 30 % et 50 %. En réel, Kraken n'offre pas le même multiplicateur sur toutes les cryptos.
- **Mode agressif (5.3)** : 120 marchés, 12 positions (10 dans le même sens), 95 % investi au maximum, 20 ordres en attente, pause de 2 jours après une perte, jusqu'à 5 points de prudence. Le mode prudent garde les limites précédentes.
- **Verrou du jour (5.3)** : il se lève tout seul le lendemain. Le verrou total demande un nouveau départ.
- **Multiplicateur automatique (5.4)** : un point par signe favorable (Bitcoin dans le même sens, frais sous 16 % du risque, prix à moins de 10 % de sa moyenne 50 jours, achat plutôt que baisse), soit ×1, ×1, ×2, ×3 ou ×5. Divisé par deux si la somme des 5 derniers trades est négative ou si l'IA est réservée, ×10 avec 4 points et des derniers trades gagnants. Signes choisis sur Bitcoin 2013-2025 et quatre cryptos en 2018 : c'est un indice, pas une garantie.
- **Audit des connaissances (6.0)**. Prix quotidiens d'environ 90 cryptos, 2014 à mai 2026 (données Coin Metrics), 20 à 40 plus échangées de chaque époque, frais de 0,45 % par côté, quatre périodes séparées. Une règle n'est gardée que si elle tient sur chacune. Résultats moyens par trade, en multiples du risque (R) :
  - Cassure de 3 jours (ancienne règle) : -0,01 R ; 10 jours : +0,30 R ; **20 jours : +0,69 R** ; 30 jours : +1,07 R.
  - Gain plafonné à 2 R (ancienne règle) : -0,02 R ; sans plafond : +0,69 R. Quelques gros gagnants paient toutes les pertes.
  - Volume, série gagnante, écart à la moyenne : aucun effet stable, retirés.
  - Bitcoin au-dessus de sa moyenne 100 jours, plus haut de 60 jours, volatilité modérée : effet positif sur presque toutes les périodes, utilisés pour le multiplicateur.
  - Paris à la baisse : une trentaine de variantes, aucune ne gagne depuis 2023. Gardés à la demande, à demi-risque et sans multiplicateur.
  - Moteur 4 h rejoué sur Bitcoin 2013-2025, achats seuls : +4,63 $ par trade contre +0,69 $ avant.
  - Peur et avidité : affiché pour info. Rejeu de 70 jours par marché : trop court, affiché pour info. Modèles 1 h : retirés de la rotation. Ajout de The Block et du statut officiel de Kraken.
  - Limites : clôtures quotidiennes, cryptos encore suivies par Coin Metrics, paramètres choisis en voyant ces données.
- **Rejeu** : Atlas rejoue ses règles sur les 4 derniers mois environ des marchés suivis et affiche le résultat dans Stats.
- **Statistiques**, comparaison avec un achat unique de Bitcoin au départ, explication de chaque trade en une phrase, favoris, liste noire, blocage des memecoins.
- **Page de connexion** à la place de la fenêtre du navigateur : seul `ATLAS_PASSWORD` sert, `ATLAS_USER` n'est plus utilisé. Changer le mot de passe déconnecte tous les appareils.
- La base s'appelle `atlas-usd.sqlite`. L'ancienne base en euros `atlas.sqlite` reste à côté, intacte.

## Notifications sur iPhone et iPad

1. Ouvrir l'adresse dans Safari, puis Partager > Sur l'écran d'accueil (supprimer l'ancien raccourci avant).
2. Ouvrir Atlas **depuis l'icône**, entrer le mot de passe, puis toucher « Activer ».

## Être prévenu si le serveur est totalement éteint

Un serveur éteint ne peut pas envoyer de notification. `.github/workflows/veille.yml` interroge donc `/health` toutes les heures et GitHub envoie un e-mail en cas d'échec. À activer une fois : Settings > Secrets and variables > Actions > New repository secret, nom `ATLAS_URL`, valeur l'adresse Railway. GitHub peut suspendre cette veille après 60 jours sans activité sur le dépôt.

## Railway

Variables : `ATLAS_PASSWORD` (12 caractères minimum), `PORT=8080`, `RAILWAY_RUN_UID=0`. Volume monté sur `/data`.

## Installation

Python 3.12 ou plus récent, puis `pip install -r requirements.txt`.

### Démonstration isolée (sans Internet)

```bash
python server.py --demo
```

Ouvre http://127.0.0.1:8080. Les actifs DEMO-* et leurs cours sont synthétiques. Le portefeuille de démonstration est enregistré dans `data/demo-usd.sqlite`. Les simulations peuvent ne prendre aucune position, ce qui est un comportement attendu quand les validations échouent.

### Cours publics Kraken / opérations fictives uniquement

```bash
python server.py
```

Ouvre la même URL. Aucun identifiant Kraken n'est requis. Base différente : `data/atlas-usd.sqlite`. La base de données commence à 1 000 $ et se conserve entre les redémarrages. Le processus démarre le scan automatiquement à la première installation. Il mémorise son état (pause, arrêt, verrou) et ne redémarre jamais de nouvelles entrées contre cet état.

**La fermeture de Safari n'arrête pas ce moteur**. La fermeture du terminal, l'arrêt de l'ordinateur ou la perte de connexion, eux, l'interrompent. Pour fonctionner jour et nuit, il faut héberger le processus Python sur un serveur permanent.

## Installer sur un VPS permanent

Cette version est livrée sous forme de code à déployer, **pas déjà hébergée**. GitHub Pages ne peut exécuter ce processus. L'interface est servie par le moteur pour que les commandes et données restent sur le même domaine et ne soient pas exposées à tous.

Sur un serveur Linux avec Docker et Docker Compose :
1. Transférer le dossier du projet vers le serveur. Conserver une seule instance du moteur par base.
2. Copier `.env.example` en `.env` et définir un mot de passe unique d'au moins 12 caractères. Ne pas publier `.env`.
3. Lancer `docker compose up -d --build` puis vérifier `docker compose logs -f atlas`.
4. Le service écoute uniquement sur 127.0.0.1:8080 du VPS (port non ouvert au public). Installer un reverse proxy HTTPS (certificat valide) pointant vers cette adresse. Le proxy doit transmettre le Host d'origine. **Ne pas publier le serveur HTTP en clair** ; la connexion exige HTTPS. Restreindre le pare-feu, garder le volume persistant, limiter l'accès au propriétaire.
5. Ouvrir le domaine HTTPS configuré depuis Safari. Les commandes de pause et d'arrêt restent possibles. Le redémarrage du conteneur reprend la base persistante et l'état précédent.

Pas de VPS, de domaine ou de service payant provisionné par ce ZIP. Un coût d'hébergement et éventuellement des licences de données futures sont à prévoir. Pas de garantie de disponibilité ; sauvegardes régulières et surveillance des pannes restent nécessaires.

## Fonctionnalités

- Accueil : valorisation, cash, frais, résultat réalisé, historique de valorisation, positions ouvertes, état réel du moteur et ancienneté des cotations.
- Marchés : découverte dynamique des paires spot cotées en USD du catalogue public Kraken, hors stablecoins connus. Nombre disponible dépend du fournisseur. Recherche, tri, pagination, sélection par actif. Les analyses tournent progressivement ; 1 couple actif/intervalle par cycle d’analyse cible de 2,5 secondes (ralenti par les limites et erreurs de flux), avec priorité alternée aux actifs liquides et aux positions. Les cotations et protections tournent séparément toutes les 30 secondes environ. Le catalogue est plus large que le nombre d'actifs déjà analysés. Les paires sans données complètes OU incompatibles avec la taille des positions sont ignorées.
- Graphiques : chandeliers 5 min, 15 min, 1 h, 4 h, 30 à 720 bougies selon disponibilité, zoom/pincement, navigation dans le passé, agrandissement ; supports/résistances et niveaux de position. Horodatage Paris.
- Intelligence : indicateurs techniques, trois stratégies (tendance, cassure, retour à la moyenne), MACD, bandes de Bollinger, tendance linéaire et détection expérimentale de structure, apprentissage supervisé (régression logistique). Entraînement par actif/intervalle sur les 70 % initiaux ; labels futurs nets hypothétiques, exclusion des labels traversant la coupure. Validation sur les 30 % suivants avec opérations proxy espacées, minimum d'observations et critères de résultat. Réentraînement lors des scans ; garde supplémentaire suspendant une stratégie après au moins huit clôtures fictives récentes et un bilan cumulé négatif. L'apprentissage n'est pas un grand modèle de langage et n'a ni conscience ni expertise garantie. Le score produit n'est pas une probabilité validée de gain.
- Gestion du risque : entrée seulement avec signal et validation, spreads vérifiés, taille cible limitée par une estimation de perte (0,5 % du portefeuille) et une limite de position (10 %), exposition agrégée cible 60 %, six positions maximum, sans levier ; stop loss, objectif, stop suiveur, durée maximale, verrou global de baisse 10 % ou 3 % sur la journée Paris. La pause bloque les entrées mais garde les protections ; l'arrêt liquide aux prochains cours disponibles. Ni stops ni seuils ne garantissent un prix de sortie ni une perte maximale. Les prix sont observés par interrogation périodique et incluent un glissement hypothétique. Frais hypothétiques 0,40 % par côté, glissement 0,05 % par côté. Le spread réel observé est utilisé sur le ticker, le test historique emploie une approximation. Les ordres minimaux de quantité et de montant sont vérifiés.
- Historique : opérations paginées, filtrage, montant, frais, gains et pertes nets ; graphique et données archivés au moment de l'entrée, stratégie et score de validation, stop et objectif, bilan de sortie. Les données observées restent en SQLite. Pas de rattrapage artificiel des exécutions durant les interruptions.
- Recherche CSV : fichier au format `timestamp,open,high,low,close,volume` (timestamp Unix secondes, bougies chronologiques et régulières) sur 5/15/60 min, max 10 000 bougies. Cette analyse est indépendante des positions ; elle permet d'étudier actions, devises, matières premières, ETF, indices et autres actifs sur des données fournies. Les périodes fermées et les trous doivent être traités par le fournisseur avant import ; aucune bougie inventée. Il est recommandé de disposer de séries couvrant plusieurs régimes de marché.

## Limites importantes

Le moteur part d'une nouvelle base 3.0 ; il ne reprend pas l'historique des versions précédentes. Pour l'instant seuls les actifs spot USD (crypto, or, trois devises) disposant d'un flux `AssetPairs/Ticker/OHLC` sont automatiquement suivis. Actions/indices/ETF en direct et analyse fondamentale ne sont **pas connectés** : nécessitent des fournisseurs, droits de données, sessions et devises corrects. Aucun grand modèle de langage n'est intégré. La validation utilise un proxy à horizon fixe et non un backtest complet du système de stops ; le nombre de bougies est limité par la source. Il faut une évaluation indépendante de long terme et des tests de pannes supplémentaires avant toute utilisation autre que la simulation. Les règles et seuils sont des hypothèses de développement, pas des recommandations financières.

La base reste en simulation même en mode Kraken. Les pertes fictives sont possibles, et une simulation positive ne prouve pas une rentabilité future. La boucle ne négocie pas si les signaux ne répondent pas aux conditions ; la démo ne force aucune opération.

Un verrou de risque ne peut pas être contourné depuis l'interface : analyser l'historique d'abord. Pour repartir en nouveau test, arrêter le serveur, faire une sauvegarde cohérente de la base fermée, puis utiliser un nouveau dossier `--data` (ne pas supprimer les journaux antérieurs). La base doit être montée de manière persistante ; ne pas lancer deux processus sur la même base.

## Vérification

```bash
python tests/test_engine.py
python tests/test_http.py
python tests/test_v3.py
```

Test d'interface facultatif : installer Playwright et Chromium puis `python tests/test_ui.py`. Le test lance un serveur de démonstration local, vérifie les tailles d'écran et confirme la poursuite du scan après fermeture du navigateur. Les cotations directes Kraken ne sont pas garanties dans une plateforme bloquant les appels Internet.

## Sources techniques

- Kraken : https://support.kraken.com/articles/360000919986-public-endpoint-examples-you-can-try-them-directly-in-a-web-browser-
- Historique OHLCVT : https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data
- Documentation GitHub Pages : https://docs.github.com/fr/pages/getting-started-with-github-pages/what-is-github-pages

## Mode Expert et correction du test (24 décembre 2026)

- **Mode Expert** : seulement les 20 marchés les plus échangés, 12 positions, 95 % investi au maximum.
- **Défaut corrigé** : le test sur deux ans choisissait les gros marchés avec les volumes d'aujourd'hui, donc avec une information inconnue à l'époque. Il utilise maintenant les volumes des 24 h précédentes. Le gain de ce réglage sans multiplicateur passe de +205 $ à +118 $ pour 1 000 $ (+119 $ la première année, -12 $ la seconde).
- **Multiplicateur « Atlas décide »** : ×1 ou ×2 au lieu de ×1 à ×5. Test : +117 $ (+42 $ puis +63 $), recul maximum de 24 %. Jusqu'à ×5 : +91 $ mais 54 % de recul.
- **Fragile** : avec 30 marchés le résultat est de -24 $, avec 40 de -76 $, avec 10 de +17 $. Les paris à la baisse perdent environ 70 $. La liste de départ ne contient que des cryptos qui existent encore aujourd'hui, ce qui embellit le passé.

## Multiplicateur jusqu'à ×20, sans limite de trades (24 décembre 2026, choix de Mel)

- Mode Expert : plus de plafond sur le nombre de positions, seul l'argent disponible limite. « Atlas décide » vise ×20 quand les trois signes sont bons, ×1 sinon.
- Test sur deux ans, 1 000 $ : -365 $ avec ce réglage, -782 $ avec une montée progressive (×1, ×2, ×5, ×20), -983 $ avec ×20 partout, -11 $ sans limite de positions jusqu'à ×2, +93 $ avec 12 positions jusqu'à ×2.
- Essai annulé le soir même : retour à 12 positions et ×2 au maximum. ×20 reste disponible à la main dans les réglages.

## Version 7.0 : trades rapides et vrais frais (25 décembre 2026)

- **Frais** : Atlas parie à la hausse et à la baisse avec un multiplicateur, donc avec des contrats à terme. Il simulait pourtant les frais du comptant (0,40 % par ordre). Il simule maintenant ceux des contrats perpétuels Kraken pour les petits comptes : 0,05 % par ordre, plus 0,05 % de glissement et 0,01 % de financement toutes les 8 h. Seules les cryptos qui ont un contrat sur Kraken sont tradées.
- **Trades rapides** (`fast.py`), bougies d'1 h, 30 cryptos les plus échangées, perte au stop fixée d'avance :
  - cassure du plus bas de 3 jours quand le Bitcoin est sous sa moyenne de 50 jours (plus bas de 24 h pendant un rebond du Bitcoin) ;
  - pendant ce rebond, achat des cryptos au-dessus de leur moyenne de 50 jours qui dépassent leur plus haut de 24 h : gain moyen faible ;
  - crypto bien plus forte que le Bitcoin qui dépasse son plus haut de 7 jours ;
  - repli de 24 h dans une tendance haussière ;
  - éclairs, 6 h au maximum : ils perdent un peu dans tous les tests.
- **Recherche** : 408 contrats perpétuels Binance, juin 2020 à mai 2025, cryptos disparues comprises. Environ 150 règles essayées, donc une part du résultat vient du tri. Tout ce qui visait moins de quelques heures perdait, avec ou sans ordres limites.
- **Ce que ça donne** (1 000 $, 5 $ de risque, les trois méthodes sans éclair) : cinq années gagnantes sur six, 2024 perdante. Sur juin 2023 à mai 2025 : +924 $ avec les éclairs, mais 40 % de recul en route.
- **Échec sur la période jamais vue** : le test en ligne (prix Coinbase, 66 marchés, décembre 2024 à décembre 2026) donne -510 $ pour les trades rapides avec 5 $ de risque et 78 % de recul. Ils montaient encore jusqu'à mai 2025, fin des données de recherche, puis passent d'environ 1 309 $ à 490 $. Les trades lents gagnent +415 $ sur le même test. Dans la 7.1, les trades rapides risquaient donc 1 $ chacun : ils donnent de l'activité et des mesures réelles, pas un gain attendu.
- Avec les frais du comptant, les mêmes trades perdent tout.
- Limites de perte : 10 % sur un jour, 50 % au total.

## Versions 8.0 à 8.2 : nouveau site et tri des méthodes (26 décembre 2026)

- **Site** : les 1 000 $ de départ sont dessinés comme le niveau de la mer. Courbe à toucher, périodes 24 h / 7 j / tout, résultat jour par jour, journal par jour. La police Archivo est libre (licence dans `static/archivo-LICENCE.txt`).
- **Plus léger** : la page d'accueil ne reçoit plus la liste des marchés ni les graphiques archivés à chaque rafraîchissement.
- **Défaut corrigé** : un ordre en attente pouvait être noté deux fois pour la même bougie.
- **Méthodes rapides** : chaque règle a été mesurée seule sur quatre périodes, de mai 2021 à mai 2025. Seules « Cassure rapide à la baisse » et « Repli dans la hausse » finissent positives sur les quatre. Les éclairs perdent sur les quatre et sont coupés par défaut.
- **Contrôle sur décembre 2024 à décembre 2026** (prix Coinbase) : la cassure à la baisse gagne (+137 $ avec 2 $ de risque), le repli perd un peu (-70 $ avec 2 $ de risque), donc il ne risque plus que 1 $.
- **Lents et rapides ensemble** : leurs résultats sont presque sans lien (corrélation de 0,01 à 0,06), donc les réunir améliore le rapport entre gain et recul sur 2021-2025.
- **Essayé puis abandonné** : états du marché par modèle de Markov caché avec seuil de confiance (moins bon ou neutre), mélange de plusieurs durées de tendance, stop plus large, sortie sur 15 jours (meilleure sur 2021-2025, moins bonne sur 2025-2026), force relative, largeur du marché.
- Environ 100 réglages de plus ont été essayés cette nuit, et la période récente a servi à choisir : elle ne compte plus comme jamais vue. Seul le direct dira la suite.
