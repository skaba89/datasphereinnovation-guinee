# P06 — Restaurer en isolement et contrôler les frontières organisationnelles

Le dépôt possède déjà une procédure de sauvegarde chiffrée, une qualification
indépendante de restauration et une Release Gate. Les réutiliser ; ne pas
introduire un nouveau système de sauvegarde ni toucher à un serveur dans ce lot.

## Répétition locale sans données réelles

`python -m unittest test_business_restore_isolation -v`

L'exercice crée deux organisations fictives dans une SQLite temporaire,
utilise les schémas des modules métier, la sauvegarde et la restauration
chiffrées existantes, puis vérifie les projections réelles du portail :
contrats, factures, comptes, tickets et documents. Il vérifie également
les sessions révoquées, la nouvelle liaison de session, les documents
chiffrés, la séparation entre copie et source, l'échec avec clé erronée.
Les clés éphémères et toutes les données sont locales et synthétiques.

Ce test n'est pas une qualification HTTP, un démarrage complet du serveur,
une restauration d'archive opérationnelle, un contrôle antivirus ni un
audit d'infrastructure. Ne pas l'utiliser comme preuve de la Release Gate.

## Conditions d'une future qualification sur infrastructure

- Obtenir une autorisation d'exploitation distincte et un candidat figé.
- Appliquer les runbooks `OPERATIONS.md`, `docs/REC_RESTORE_QUALIFICATION.md` et
  `docs/RELEASE_GATE.md` ; générer les preuves authentiques attendues.
- Contrôler une archive locale et une copie indépendante, leurs empreintes,
  le déchiffrement privé, la restauration isolée et les objectifs RPO/RTO.
- Rejouer les parcours métiers autorisés, les sessions et l'isolation
  entre organisations sur la copie jetable ; confirmer sans exposer de
  données que les permissions et projections sont inchangées.
- Réconcilier habilitations et révocations à la date courante avant toute
  décision humaine de promotion ; ne jamais promouvoir automatiquement.
- Conserver preuves détaillées, identifiants, fichiers et secrets hors Git.

Aucune clé réelle utilisée, aucun stockage distant contacté, aucune archive
live restaurée, ni déploiement, ni autorisation de production.

## Ce qui reste à mesurer

L'exercice synthétique est rejoué par la CI. Il ne donne ni RPO ni RTO réels :
ces valeurs viennent seulement de `scripts/qualify-rec-restore.py`, sur une
archive réelle, en séance autorisée, avec les clés saisies par l'opérateur.
Une sauvegarde envoyée et contrôlée par empreinte n'est pas une restauration réussie.
