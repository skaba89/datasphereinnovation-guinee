# Catalogue SaaS — Contrat de preuve commerciale

Ne pas déduire la disponibilité commerciale d'un dépôt, d'une maquette ou d'une URL. La présente matrice est un plan de collecte, pas une certification.

| Produit | Domaine à présenter après validation | Preuves à obtenir |
|---|---|---|
| MineFleet360 | Flottes et opérations minières | Parcours flotte, GPS, maintenance et démo isolée |
| Kora Finance | Gestion financière | Parcours devis/factures, permissions et démo |
| Gestion Scolaire Pro | Gestion des établissements | Parcours établissement, scolarité et isolation |
| MakitiPlus | Commerce et point de vente | Vente, stock, clôture, fonctionnement hors ligne |
| Guinée Logistique | Transport et logistique | Missions, suivi, accès client |
| GeoVision | Présentation des prestations géospatiales | Contenus autorisés et formulaire réel |
| Rights360 Africa | Gestion des droits | Parcours d'adhésion, droits et permissions |
| CodeRoute Guinée | Formation au code de la route | Parcours pédagogiques et contenus validés |

## Fiche administrable cible

Identifiant stable, nom, description FR/EN, secteur, logo approuvé, statut vérifié, fonctionnalités associées à des preuves, captures datées avec données fictives, restrictions, CTA de démonstration autorisé et source/version. Réutiliser le contrat CMS existant avant toute extension. Ne pas créer de schéma concurrent.

## États

Non vérifié par défaut ; développement ; recette privée ; pilote autorisé ; disponible commercialement après décision écrite. Une capture de maquette est explicitement étiquetée. Toute promesse de performance, prix, client, certification ou intégration exige une source et une approbation.

## Recette

Vérifier FR/EN, navigation clavier, responsive 320 à 1440 px, liens, accessibilité, absence de secrets et de données clients dans les captures, prévisualisation privée, versionnement et rollback CMS. Préserver les barrières légales et formulaires désactivés tant que requis. Aucune publication automatique.

## Enregistrement des décisions

Les décisions écrites sont reportées par le responsable dans `scripts/product-approvals.mjs` (un enregistrement par produit : approbation, approbateur nommé, date, état). Sans enregistrement complet, la fiche n'est pas exportée et son état reste « non vérifié ».
