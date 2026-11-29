# DiskNova

**Take Control of Your Storage.** Application de bureau locale conçue pour Windows 10/11 x64 : Electron, React/TypeScript/Vite, API Python/FastAPI et SQLite. Aucun service publicitaire distant n’est nécessaire; les chemins et contenus de fichiers sont traités sur l’appareil.

## Développement

Prérequis : Node.js 20+, npm et Python 3.12+.

```bash
npm ci
python -m venv .venv
# Windows : .venv\Scripts\activate
# Linux/macOS : source .venv/bin/activate
python -m pip install -r backend/requirements.txt
npm run dev
```

`npm run dev` lance Vite, l’API sur `127.0.0.1:48731` et Electron. Les opérations sur les fichiers restent locales. Vérifications : `npm run typecheck`, `npm run build:ui`, `python -m pytest -q` et `python -m compileall -q backend`.

## Fonctionnalités implémentées

- **Tableau de bord :** capacités réelles des volumes, dernière analyse SQLite, nombre de fichiers/dossiers, volume analysé, classements top 10 de fichiers et dossiers et estimation distincte des candidats temporaires autorisés.
- **Scan :** analyse asynchrone d’un dossier ou point de montage, progression réelle par éléments visités, annulation, comptage, top fichiers/dossiers, erreurs d’accès et exclusions validées à l’intérieur de la racine. Les liens symboliques et jonctions ne sont pas suivis.
- **Recherche avancée :** nom, extension, type, tailles min/max, dates de modification et de création lorsqu’exposées par le système de fichiers, emplacement, pagination et tri; raccourcis 100 Mo, 500 Mo, 1 Go et 5 Go.
- **Explorateur :** navigation locale, recherche du nom, filtre par extension, tri, ouverture de fichier par l’application par défaut et affichage de son emplacement par Electron.
- **Doublons :** comparaison par taille puis SHA-256 par blocs de 1 Mio; sélection manuelle et vérification côté backend. L’application refuse de mettre à la corbeille toutes les copies d’un groupe.
- **Nettoyage :** liste restrictive de fichiers temporaires/cache/log, simulation sans modification, confirmation distincte et envoi à la corbeille native; journal local des opérations. Les liens et chemins protégés sont rejetés.
- **Carte et extensions :** carte hiérarchique navigable basée sur les plus gros fichiers (au plus 5 000 dans la vue, avec indication si partielle); statistiques par extension calculées sur les fichiers accessibles.
- **Historique et moniteur :** historique SQLite des scans, instantanés réels des volumes, seuil d’alerte configurable et graphiques séparés par volume. Échantillonnage d’au plus une fois par volume et par heure.
- **Prévision et recommandations :** recommandations issues du dernier scan local; prévision linéaire seulement lorsque trois instantanés au moins sur 24 heures montrent une consommation positive. Sinon l’insuffisance des données est signalée.
- **Rapports :** exports locaux JSON, CSV, HTML et PDF contenant statistiques, principaux fichiers, doublons et recommandations.
- **Paramètres et barre latérale :** unité, thème, seuil, exclusions, dernier dossier et option de démarrage Windows dans l’application installée. Une rotation de cartes de conseils/promotions locales est fournie sans SDK ni requêtes publicitaires distantes.

## Limites connues

- L’analyse traite une racine à la fois; une sélection multi-volumes avec progression agrégée n’est pas encore implémentée.
- L’interface est entièrement en français; la préférence English enregistrée n’est pas encore accompagnée d’une traduction complète.
- La vérification de mises à jour n’est pas encore implémentée. Elle n’est pas nécessaire au fonctionnement local.
- La barre latérale contient des cartes/conseils locaux rotatifs, pas des annonces commerciales gérées par un réseau publicitaire.
- La carte de stockage est bornée aux 5 000 plus gros fichiers retenus. Les filtres de création dépendent de la disponibilité d’un horodatage de naissance par le système de fichiers.
- La prévision reste indicative et dépend de l’utilisation continue de DiskNova pour accumuler des observations réelles.

## Sécurité et confidentialité

Le backend écoute uniquement sur l’interface loopback. Dans l’application empaquetée, Electron fournit un jeton aléatoire de session aux requêtes API; l’endpoint de santé ne révèle que son état. Le mode développement/tests sans jeton sert uniquement à l’environnement local de développement. Le scan ne modifie pas les fichiers. Aucun doublon n’est supprimé automatiquement. Les actions de nettoyage et de doublons exigent une confirmation explicite et passent par la corbeille native via `send2trash`; la réversibilité dépend du système. Les candidats sont une sélection conservatrice et ne prétendent pas identifier tous les fichiers inutiles. Les recommandations invitent à vérifier et ne déclenchent jamais d’effacement. Aucun chemin, contenu ou statistique n’est envoyé à un service distant.

## Construire l’application Windows

Sur Windows 10/11 x64 avec Node.js et Python disponibles uniquement pour le build :

```bat
scripts\build_windows.bat
```

Le script installe les dépendances backend et PyInstaller, construit l’API autonome puis produit l’application et l’installateur NSIS sous `release/`. Electron Builder configure le raccourci Bureau, le menu Démarrer et la désinstallation NSIS. La CI `.github/workflows/windows-build.yml` est configurée pour compiler et publier l’installateur en artefact GitHub Actions lorsqu’elle est exécutée dans le dépôt.

L’environnement de développement courant est Linux ARM : il peut valider le code backend et son exécutable Linux, mais ne peut pas produire ni valider un `.exe` ou un installateur Windows x64. Aucun installateur Windows n’est revendiqué ici.

## API locale (résumé)

`/api/drives`, `/api/scan`, `/api/scan/{job_id}`, `/api/scan/latest`, `/api/files`, `/api/explorer`, `/api/duplicates`, `/api/cleanup/candidates`, `/api/cleanup/simulate`, `/api/cleanup/delete`, `/api/duplicates/delete`, `/api/stats/extensions`, `/api/stats/map`, `/api/history`, `/api/history/operations`, `/api/history/drives`, `/api/prediction`, `/api/recommendations` et `/api/reports/{json|csv|html|pdf}`. OpenAPI est disponible sur `/docs` pendant le développement.

## Validation effectuée

Les tests pytest, le typage TypeScript, le build UI et la syntaxe Python/JavaScript sont lancés dans le sandbox. Le backend Linux ARM a également passé un test de démarrage local sur `/health`. Ces validations ne remplacent pas des essais sur Windows, un build x64, la compilation de l’installateur ou une revue de sécurité indépendante.

## Licence

À définir.
