# ATLAS 1.9 • Portefeuille de simulation

## Refonte 1.9

Accueil, Marchés, Historique, Intelligence et Réglages sont séparés. Le laboratoire reste accessible dans les réglages. Au premier chargement de cette édition 1.9, le nouveau portefeuille démarre à 100 € fictifs, arrêté. Les anciennes clés locales 1.8 et 1.9 initiale ne sont pas effacées. Le journal de la nouvelle session conserve 500 événements. Les ventes calculent le gain ou la perte par position après frais ; les filtres par actif, résultat et date (heure de Paris) fonctionnent sur ces événements, avec 20 par page. L’accueil montre trois événements. Approximations de graphique : les bougies sont clôturées, les marqueurs d’opération apparaissent quand la bougie correspondante est disponible. La corrélation de Pearson est calculée sur les log-rendements des 60 dernières clôtures (59 intervalles) ; elle est informative et ne modifie pas les décisions. L’onglet Intelligence expose les fiches initiales avec leurs sources, limites et tests. La partie IA reste dépendante du serveur. Aucun changement de stratégie, pas de mode intelligent actif ni fonctionnement 24/7 hors navigateur.

## Portefeuille sur iPad, téléphone ou ordinateur

Dans la page, vérifier les deux cours Kraken et l’heure de Paris puis toucher Démarrer. Le portefeuille BTC et ETH est fictif et commun aux deux actifs. Aucun compte, clé, dépôt ou accès privé. Le stockage local est propre à ce navigateur et ce site. Ne garder qu’un onglet actif. Effacer les données du site ou changer d’appareil peut faire perdre l’historique. Une simulation activée reprend au retour sur la page, sans rejouer les signaux manqués. Les 500 derniers événements sont conservés.

Le moteur examine les deux flux publics toutes les 60 secondes au premier plan. Une décision par bougie de 15 minutes clôturée observée, y compris au démarrage. SMA 10 supérieure à SMA 30 pour détenir la position, sinon sortie. Valeur de chaque achat plafonnée à 25 % du capital au moment de la décision. Prix au dernier échange indiqué dans la bougie courante, frais simulés de 0,40 % par côté. Pas de spread, latence, carnet, fiscalité ni contraintes de taille. Le recul depuis le maximum observé est contrôlé à chaque actualisation active. À 10 %, liquidation fictive et verrouillage. Une perte plus importante est possible. Le seuil ne se réinitialise pas après arrêt simple.

Suspendre laisse les positions ouvertes sans gestion. Arrêter attend deux flux valides pour liquider. En cas de panne, de données décalées ou de navigateur suspendu, aucune nouvelle opération pendant l’interruption. Le journal et la valorisation restent locaux. Réinitialiser efface les données du portefeuille. Ces règles déterministes sont indépendantes de l’IA et des réglages du laboratoire. Pour tester hors ligne, utiliser le laboratoire Fictif, puis les tests Node avec node tests/paper.cjs.

## Premier essai du laboratoire
Décompresser l’archive. Ouvrir index.html dans un navigateur. Aucun compte requis. Les graphiques initiaux sont fictifs et chaque intervalle a sa propre série indépendante. Sélectionner SMA, RSI ou Cassure pour changer la courbe et le journal. Le CSV est lu localement dans le navigateur. La page autonome peut interroger Kraken directement si le navigateur et le réseau le permettent. La version Python utilise son propre connecteur.

## Version complète sur Windows
Installer Python 3.12 64 bits, ouvrir PowerShell dans le dossier du projet et exécuter `.\Demarrer.ps1`. Ouvrir http://127.0.0.1:8000 et saisir le jeton temporaire affiché dans le terminal. Ctrl+C pour arrêter. Les secrets ne sont pas inclus. Le poste doit rester allumé pendant l’utilisation. Aucune clé IA nécessaire pour le laboratoire.

- Kraken • choisir XBTEUR ou ETHEUR puis Actualiser. La requête publique écarte la dernière bougie. Accès réseau et disponibilité du fournisseur requis.
- MT5 • ouvrir le terminal Windows sur un compte démo, afficher le symbole dans l’observation du marché et lancer `.\Demarrer.ps1 -MT5` à la place. Choisir MT5, saisir le symbole exact du courtier, par exemple EURUSD, puis Actualiser. Les cours concernent ce symbole. Les positions et exécutions des 30 derniers jours concernent tout le compte démo. Le résultat par exécution additionne profit, swap, commission et frais. Les mouvements de solde séparés ne sont pas inclus. Une exécution n’est pas un aller-retour. Aucun mot de passe à saisir dans ATLAS. En présence de plusieurs terminaux, vérifier celui qui est ouvert. Aucun ordre envoyé, aucun compte réel accepté. Le connecteur local ne fonctionne pas dans le conteneur Linux.
- CSV • pour les autres actifs, préparer 120 à 20 000 bougies déjà closes, ordonnées, séparées par virgules, décimales avec point. Date d’ouverture YYYY-MM-DD ou ISO UTC terminée par Z. En-tête exact `date,open,high,low,close,volume`. Régler la période correspondante. Le logiciel ne rééchantillonne pas ces données. Le module historique SMA V1 avec date,close conserve son import séparé.

## Installation depuis TradeIA

Télécharger le ZIP depuis Code > Download ZIP, puis extraire le dossier. Pour cloner le dépôt avec Git, utiliser `git clone https://github.com/Mel21-tech/TradeIA.git`. Le dépôt est public. Conserver les clés et bases locales hors du dépôt. GitHub Pages peut servir la démo statique, les flux connectés et la veille nécessitent le serveur Python.

## Profils iPad et Mac

Le laboratoire principal simule 100 € par scénario. Les tests sont indépendants. Les séries fictives sont différentes selon la durée. Pour le CSV, fournir des bougies closes alignées UTC du bon intervalle. Les prix non libellés en euros sont traités à parité constante, sans conversion réelle. Le module SMA historique séparé garde son capital initial de 10 000 unités.

Les raccourcis choisissent des conventions expérimentales. Scalping sur 1 minute avec sortie à la première ouverture disponible après 5 minutes. Day trading sur 15 minutes ou 1 heure. Dans les deux cas, liquidation programmée à la clôture de la dernière barre du jour UTC si présente. Des interruptions de cotation peuvent prolonger la position. Swing sur 4 heures ou 1 jour sans plafond de durée. Le comparateur Indice reste investi. Aucune exécution en direct. Les frais sont illustratifs, sans minimum de commission, latence, carnet ou contrainte de taille minimale. La page effectue une simulation à la demande, sans surveillance continue.

## Interpréter le laboratoire
Moyennes simples sur clôtures. RSI et ATR 14 avec lissage de Wilder. MACD 12/26 et signal 9 par moyennes exponentielles initialisées par moyenne simple. Support et résistance = extrêmes des 20 barres précédentes. FVG = non-recouvrement des extrêmes avec la bougie t−2. BOS = clôture hors de cette plage de 20 barres. Ce sont des conventions expérimentales. Les alertes de volume relatif inférieur à 0,5, ATR supérieur à 3 %, données anciennes ou irrégulières restent indicatives.

Chaque simulation commence en liquidités, sans levier ni vente à découvert. Achat SMA si courte supérieure à longue, sortie dans le cas contraire. RSI sous 30 puis sortie à 55. Cassure du plus haut précédent sur 20 barres puis sortie sous le plus bas. Le comparateur Indice achète une fois avec la même allocation. Coût par opération en points de base, 10 pb = 0,10 %. Le recul maximal est calculé à la clôture. Un franchissement déclenche la sortie à la prochaine ouverture disponible et interdit toute nouvelle entrée sur cette période. La perte peut dépasser le seuil.

60 barres de chauffe, découpage à 70 % du fichier, capital réinitialisé entre les périodes. Doublement des coûts sur le test. Retoucher les paramètres après consultation compromet l’indépendance du test. Pas de carnet, de financement, de fiscalité, de multiplicateurs de contrats ou de conversion de devise. La simulation en unités fractionnaires sur prix positifs n’est pas un calcul de marge Forex ou futures. Aucun fonctionnement autonome de courtage.

## Autres modules
Voir CONNAISSANCES.md, VEILLE.md, ANALYSE_IA.md et INSTALLATION.md pour la mémoire documentaire, la veille, les quotas et Docker. Les services de veille et d’analyse sont séparés du lancement local. Les tâches IA payantes restent désactivées par défaut. Ne pas exposer l’application publiquement sans durcir l’authentification.

## Développement
Tests hors ligne avec `python -m unittest discover -s tests` et `node tests/lab.cjs`, `node tests/paper.cjs` et `node tests/layout.cjs`. Les modules lab, paper, layout, la bibliothèque initiale et le CSS sont incorporés dans les deux pages. Exécuter `python build.py` après modification de ces fichiers. Les tests Node emploient un DOM simulé. Contrôler le rendu sur l’appareil cible.

[Kraken OHLC](https://docs.kraken.com/api-reference/market-data/get-ohlc-data) · [MetaTrader 5](https://www.mql5.com/fr/docs/python_metatrader5/mt5copyratesfrompos_py) · [GitHub CLI](https://cli.github.com/manual/gh_repo_create)
