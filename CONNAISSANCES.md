# ATLAS Knowledge • édition du 22 décembre 2026

Ouvrir BASE_ATLAS.txt pour consulter directement les 25 fiches. Le dossier contient également l’application V1 enrichie. Copie indépendante sans identifiants. Aucun ordre possible. Veille quotidienne disponible après lancement du processus dédié. Aucune connexion MT5.

## Démarrage local Windows
Dans PowerShell, depuis le dossier contenant ce fichier, avec Python 3.12 installé, lancer les commandes suivantes.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:ATLAS_TOKEN = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
$env:ATLAS_TOKEN
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Garder le jeton affiché privé. Ouvrir http://127.0.0.1:8000 sur le même PC et coller le jeton. Choisir « Rechercher localement » avec le champ vide ou essayer « historique transactions MT5 », « FVG », « stop loss ». Aucun CSV nécessaire. Les liens externes nécessitent Internet. Ctrl+C arrête le service. Pour Docker, voir INSTALLATION.md. Limiter l’accès au réseau privé. Le jeton unique ne convient pas à une application publique.

## Lire les preuves
- Documenté décrit un mécanisme ou une règle dans le périmètre indiqué. Revérifier les textes et la documentation le jour d’utilisation.
- Étude rapporte un résultat dans un échantillon délimité. Certaines fiches exploitent le résumé publié. Aucun résultat n’a été reproduit ici.
- Méthode décrit une procédure. Les tests proposés sont des choix de conception ATLAS.
- Hypothèse indique une règle expérimentale. Les sources citées expliquent le contexte sans valider la règle.
- Trompeur signale un titre à rejeter. Lire la correction et sa portée.

Les références numérotées pointent vers les sources dans app/sources.json. La date de consultation est distincte de la publication. Le champ refs lie les fiches app/knowledge.jsonl aux sources. Une ligne JSON par fiche, UTF-8. Les identifiants Kxx doivent rester stables.

## Ce que la V1 peut mesurer
Le CSV date,close permet une simulation de moyennes mobiles avec frais fixes et exécution à la clôture suivante. Le nombre d’ordres compte chaque entrée et sortie. Un achat encore ouvert n’est pas un aller-retour terminé. Le capital final inclut la valorisation de cette position sans frais de liquidation. Le symbole euro affiché suppose des prix déjà exprimés en euros. Aucune conversion FX. Les dates sont comparées comme texte, donc fournir des dates ISO homogènes. L’import remplace la série précédente. Le fichier fourni est synthétique.

Les fiches ICT demandent des hauts et bas. Les simulations d’exécution demandent des cotations acheteur/vendeur, voire un carnet. Ces données manquent. Ne jamais fabriquer les champs manquants à partir d’une clôture.

## Protocole de validation proposé
1. Avant tout essai, figer univers historique y compris titres disparus, fournisseur, droits, fuseau, paramètres, données disponibles à chaque instant, coûts et référence passive ou neutre. Conserver empreinte de série et version du code.
2. Exemple pour FVG, K23. Ne sélectionner qu’un événement par fenêtre de dix barres et actif. Si la série s’arrête trop tôt, compter les événements censurés séparément. Apparier chaque événement à un témoin sans figure avec même heure et distance à la cible rapportée à la volatilité passée. Mesurer la différence de proportions de contact. Une cible touchée ne constitue pas un rendement.
3. Réserver la fin de série sans la consulter. Sur le reste, avancer les fenêtres chronologiquement, purger les cibles chevauchantes et réajuster seulement dans le passé. Comparer à une règle simple et à l’absence de position. Enregistrer chaque variante, même perdante.
4. Si une règle de transaction distincte est préenregistrée, déduire commissions, spread, glissement, financement et change sans compter deux fois le spread. Refaire le calcul à coûts doublés. Mesurer rendement net relatif, exposition, rotation, recul maximal et pertes extrêmes. Estimer un intervalle par rééchantillonnage de blocs temporels préservant les dépendances entre actifs. Vérifier plusieurs longueurs de blocs.
5. Corriger les tests multiples. Si la borne basse ajustée de l’avantage net ne dépasse pas zéro ou si le résultat dépend d’un unique épisode, classer non concluant. Si la validation finale sert à modifier les règles, elle perd son statut de test indépendant. Aucun passage automatique au réel.

## RAG et évolutions possibles
Aujourd’hui, POST /api/knowledge classe les termes français normalisés avec pondération par rareté et priorité au titre. Champ vide pour tout afficher. POST /api/ask reprend jusqu’à quatre fiches. Sans OPENAI_MODEL et OPENAI_API_KEY ensemble, lecture locale. Avec les deux, envoi payant possible de la question et des fiches au modèle choisi. En cas d’échec, retour aux fiches. Aucun secret ni donnée de compte dans la question. Un identifiant cité ne prouve pas l’exactitude d’une synthèse. Les quotas en nombre d’appels sont décrits dans README.md.

Étapes suivantes proposées
- Étendre la collecte sur liste blanche avec licence, date de publication, version, empreinte et extrait autorisé. Isoler les nouvelles sources en attente de revue. Garder les contradictions côte à côte, marquer les fiches obsolètes et conserver le journal des changements.
- Indexer une fiche entière avec limites et références. Ajouter BM25 et vecteurs multilingues seulement si le rappel s’améliore sur un lot indépendant. Filtrer par juridiction, date et produit. Refuser les questions sans preuve pertinente. La recherche lexicale actuelle peut renvoyer des rapprochements faibles.
- Tester au moins 50 questions inédites avec paraphrases, négations, questions sans réponse et textes malveillants. Mesurer rappel des bonnes fiches dans les quatre premières, abstention correcte et appui de chaque phrase par sa source. Bloquer les synthèses inventant une garantie ou transformant une hypothèse en fait. Fixer un plafond de dépense avant toute planification.
- MT5 en lecture seule sur démo dans un environnement séparé. Contrôler dates UTC, identifiants, devise du compte, taille de contrat, commissions, swaps et modes netting/hedging avec le courtier retenu. Rejouer doublons, interruption et exécution partielle. Exiger zéro écart inexpliqué avec le relevé. Aucun identifiant de courtier dans le RAG.

Lacunes prioritaires supplémentaires — fiscalité individuelle et statut réglementaire si service à des tiers, licences de redistribution, biais de publication, données de consensus historiques, profondeur crypto multi-plateformes, surfaces de volatilité et validation indépendante des règles ICT/SMC. Cette sélection n’est pas une revue systématique.

Tests locaux du module avec python -m unittest discover -s tests -p test_knowledge.py
