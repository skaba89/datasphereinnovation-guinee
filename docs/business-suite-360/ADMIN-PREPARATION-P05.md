# P05 — Préparer les accès nominatifs (REC exclusivement)

Aucun compte, adresse, invitation ou secret réel n'est créé ou fourni dans ce lot.
La production reste interdite. Réutiliser la gestion des comptes, la MFA et
le journal d'accès existants plutôt que créer un deuxième dispositif.

## Revue avant une future séance d'habilitation

1. Obtenir l'approbation écrite des responsables habilités et des rôles
   nécessaires sur un canal privé ; utiliser le principe du moindre privilège.
2. Préparer une instance REC isolée et des données fictives, accès limité,
   TLS et origine contrôlés selon `OPERATIONS.md`.
3. Pendant la séance autorisée, chaque titulaire initialise son propre
   compte et son authentification multifacteur avec ses propres moyens de
   récupération. Les secrets ne sont ni partagés, ni consignés dans une PR.
4. Prévoir deux administrateurs distincts opérationnels, chacun vérifiant
   sa propre connexion et sa récupération avant retrait d'un ancien accès.
   Les comptes de direction ou d'audit ne sont pas assimilés à ADMIN.
5. Contrôler les permissions, la révocation de session et le journal
   d'accès à partir de comptes de test ; conserver la preuve détaillée en privé.

## Contrôle local

`python -m unittest test_business_admin_preparation -v`

Le test utilise exclusivement SQLite en mémoire et la politique existante
du module comptes. Le nouveau contrôle `business_admin_preparation.inspect(db)`
ne fait qu'un agrégat ; il est destiné à une connexion explicitement fournie
à un exercice isolé, sans outil de connexion au serveur ni accès aux données
nominatives. Le rapport ne révèle ni identifiant ni valeur de credential.
Il peut conclure `READY_FOR_HUMAN_REVIEW` (deux comptes préparés) et jamais
« accès réel vérifié » ni « production autorisée ». Une présence de lignes
d'activation/MFA n'atteste pas qu'un titulaire sait se connecter : les preuves
humaines et la recette navigateur restent requises.

Ne pas publier le dossier privé d'habilitation. Ne pas supprimer l'accès
de secours hors d'une opération approuvée et réversible.

## Preuves existantes à réutiliser pour la recette des accès

| Exigence | Test existant |
| --- | --- |
| Connexion, MFA, anti-rejeu, codes de secours | `test_server` (MFA et session partagée), `browser_e2e` (`admin_mfa_all_modules`) |
| Expiration, révocation, changement de mot de passe | `test_business_integrity.SessionTests` |
| Anti-CSRF sur toutes les routes d'écriture | `test_business_routes` (`test_csrf_on_every_mutating_route`) |
| Droits par rôle, rôle sans MFA, anonyme, jeton forgé | `test_business_routes` (`test_rbac_matrix_over_http`) |
| Isolation entre organisations | `test_business_routes.TenantIsolationTests` |
| Dernier administrateur protégé | `test_business_admin_preparation`, `test_server` |
| Ordinateur, tablette, téléphone | `browser_e2e` (360, 390, 768, 1280 et 1440 pixels, Chromium) |

Non couvert par ces tests : Safari sur un iPhone réel, la remise des accès aux
personnes et l'essai de récupération par chaque titulaire. Ces points restent
à constater en séance, avec des comptes fictifs d'abord.
