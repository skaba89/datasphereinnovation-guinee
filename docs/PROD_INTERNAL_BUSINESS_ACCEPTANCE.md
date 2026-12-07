# DSIG — Recette métier interne avant mise en service

Statut : plan de recette, aucune admission ni activation accordée. Les résultats doivent être constatés sur la révision exacte dans un environnement autorisé, avec données fictives. Ne jamais joindre de secrets, de QR MFA, de codes de récupération ou de données personnelles aux preuves.

## Parcours à exécuter

| ID | Parcours | Résultat attendu |
|---|---|---|
| B01 | Activation compte fictif, MFA, connexion, déconnexion | Accès autorisé, session révoquée à la déconnexion |
| B02 | CRM : organisation, contact, opportunité | Création, modification, recherche et contrôle des accès |
| B03 | Tâches et rendez-vous | Affectation, échéance, statut et visibilité selon rôle |
| B04 | Devis et appels d'offres | Création, révision, validation et traçabilité |
| B05 | Consultants et recrutement | Gestion des dossiers fictifs, droits et confidentialité |
| B06 | Missions | Affectation, rattachement client et suivi |
| B07 | Facturation | Montants cohérents, autorisations, export et contrôle des doublons |
| B08 | Direction | Indicateurs réconciliés aux opérations fictives et filtres |
| B09 | GED | Document autorisé, analyse antivirus, refus des accès interdits |
| B10 | Alertes et notifications | Déclenchement attendu avec destinataires fictifs, sans envoi externe réel |
| B11 | Comptes et audit | Séparation des rôles, refus des actions interdites, événements constatés |
| B12 | Responsive | Parcours critiques à 360, 768 et 1280 pixels |

## Admission

Pour chaque parcours : noter SHA, image, environnement, date UTC, rôle, résultat PASS/FAIL/NOT_RUN, référence de preuve, relecteur et réserves. Les résultats non exécutés restent NOT_RUN. Le responsable métier valide la recette. Les gates officielles de publication, sécurité, sauvegarde, rotation et activation restent obligatoires selon leur périmètre. Ce document ne les remplace pas.

## Non-régression

Conserver les versions actives et les volumes. Aucun changement de DNS, proxy, registre, clés ou données réelles pendant cette recette. En cas d'échec, arrêter le parcours, enregistrer l'écart et corriger dans une PR distincte. Ne pas promouvoir sur la seule base de ce plan.
