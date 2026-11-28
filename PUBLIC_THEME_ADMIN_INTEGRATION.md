# Contrat proposé — administration des thèmes de la vitrine DSIG

Statut : proposition à valider conjointement avec le chantier applicatif. Aucun endpoint ni droit n'est créé par ce document. Le site public reste statique et inchangé.

## Responsabilités
- Chantier vitrine : éditeur local, validation des cinq rôles HEX, export statique isolé, qualification Chromium et preuves.
- Chantier applicatif : réutiliser l'authentification et les habilitations existantes, stockage transactionnel, journal d'audit et interface d'administration privée.
- Exploitation : autorisation de publication distincte, sauvegarde, déploiement et retour arrière suivant les procédures existantes. Aucun déclenchement par l'éditeur.

## Contrat de données
Le corps d'un brouillon contient exactement night, primary, accent, gold, surface au format #RRGGBB. Normaliser et valider côté serveur avec le même contrat que scripts/public-palettes.mjs. Rejeter les champs supplémentaires, valeurs non conformes et contrastes insuffisants. Limite proposée : 4 Kio. Identité de contenu compatible avec scripts/public-theme-drafts.mjs (SHA-256 du JSON canonique schema_version puis colors, dans l'ordre ci-dessus). L'empreinte ne constitue pas une signature ni une autorisation.
Le stockage applicatif ajoute un identifiant de révision, date UTC, auteur issu de la session vérifiée, état et révision parente. Ne jamais accepter auteur, rôle ou autorisation transmis par le navigateur comme preuve. Un même contenu peut avoir plusieurs événements d'audit.

## Opérations proposées (noms logiques, routes à définir par le chantier applicatif)
| Opération | Autorisation minimale proposée | Effet |
|---|---|---|
| Consulter les brouillons | Lecture apparence | Aucun |
| Créer un brouillon | Édition apparence | Révision immuable |
| Comparer | Lecture apparence | Aucun |
| Demander une preview | Édition apparence | Export isolé, jamais public |
| Soumettre en revue | Édition apparence | Révision figée |
| Approuver | Approbation distincte | Preuve liée à la révision |
| Publier | Autorité exploitation | Procédure existante uniquement |
| Restaurer | Autorité exploitation | Nouvelle publication contrôlée |

Les noms des permissions sont conceptuels, à mapper aux rôles existants. Refus par défaut. Contrôler chaque opération côté serveur, y compris accès par identifiant, CSRF selon mode de session, limites de taille/fréquence et concurrence. Ne pas inventer une seconde authentification. Stocker les brouillons et preuves hors racine publique. Ne jamais transmettre de chemin de fichier ou commande arbitraire au générateur.

## Cycle proposé
DRAFT -> PREVIEW_READY -> REVIEWED -> APPROVED -> RELEASED. Toute modification crée une nouvelle révision DRAFT et invalide les preuves précédentes. Un échec de génération ou contrôle laisse la version active intacte. L'approbation lie empreinte palette, commit, artefact, rapport et décision humaine. Le rapport Chromium seul ne donne aucune autorisation de publication. Utiliser un verrou ou contrôle de version optimiste pour éviter l'écrasement concurrent. Journaliser succès et refus sans jetons ni secrets.
La restauration sélectionne un artefact antérieur vérifié et suit le même circuit de publication; elle ne modifie pas les anciens enregistrements. Conserver Corporate Premium et la typographie compacte par défaut. La palette historique est exemptée de la migration automatique : ses contrastes devront être examinés avant toute nouvelle validation personnalisée.

## Critères de recette
1. Accès anonyme et utilisateur non habilité refusés, y compris accès direct à une révision.
2. JSON invalide, contraste insuffisant, champ inattendu et dépassement de taille refusés.
3. Création, lecture, comparaison et réimportation sans mutation de l'ancien brouillon.
4. Concurrence contrôlée et journal attribué à l'identité serveur.
5. Export isolé des 120 pages indexables, conservation des URL, SEO, contact, typographie et budgets.
6. Qualification Chromium des pages représentatives à 390, 768, 1366 et 1920 px; revue visuelle humaine.
7. Refus de publication sans autorisation distincte ou avec preuve obsolète; aucune publication automatique.
8. Retour arrière testé hors production avant autorisation d'exploitation.

## Handoff
Réutiliser scripts/public-palettes.mjs, scripts/public-theme-drafts.mjs, scripts/public-theme-library.mjs, scripts/preview-custom-palette.mjs et public-theme-editor/. Le chantier applicatif doit confirmer les permissions, routes, schéma, mode d'exécution isolé et politique de conservation avant implémentation. Ne pas modifier server.py, authentication.py, SQLite, dist partagé, REC ou PROD dans cette PR.
