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

## Relevé des dépôts au 13 décembre 2026

Contrôles GitHub du dernier commit de `main`. Une CI verte ne prouve ni les fonctions, ni l'hébergement, ni un droit de publication. Pour les onze produits, parcours, captures et conditions commerciales restent **non vérifiés** ici, et l'approbation est absente.

| Produit | Dépôt | Commit | Contrôles réussis |
|---|---|---|---|
| Kora Finance | `kora-finance` | `f3f7a890` | 9/9 |
| Gestion Scolaire Pro (nom à valider) | `gestion-scolaire-pro` | `882211d5` | 6/6 |
| MineFleet 360 | `minefleet360` | `1a3f0a34` | 9/9 |
| MakitiPlus | `makitiplus` | `c2bc6d11` | 4/4 |
| GuineaCare | `guineecare-hospital-suite` | `72683bc5` | 12/12 |
| Agri360 Africa | `agriguinee` | `15b31c26` | 23/23 |
| LogistiQ 360 Africa | `guinee-logistique` | `aa625193` | 3/3 |
| Tender360 Africa | `guinea-tender-ai` | `3e0e7b6d` | 12/12 |
| CodeRoute Guinée | `CodeRouteGuinee` | `e87ea698` | 42/48 : une tâche planifiée en échec, à traiter dans ce dépôt |
| Rights360 Africa | `rights360-africa` | `dd935aff` | 5/5 |
| Adressage intelligent | `guinea-address-360` | `c744434d` | 22/22 |

La correspondance entre nom commercial et dépôt est confirmée par DSIG pour FretSignal et DossierGO. Les autres sont déduites du contenu des dépôts : à confirmer.

## Noms commerciaux au 13 décembre 2026

Décision du responsable. Les slugs, adresses et dépôts ne changent pas. Les fiches restent en aperçu privé, sans approbation.

| Nom commercial | Slug conservé | Ancien nom | Constat technique du 13 décembre | À confirmer |
|---|---|---|---|---|
| Académie Guinéenne | `gestion-scolaire-pro` | Gestion Scolaire Pro | Instance en ligne, titrée « Academy Guinée » | Graphie unique du nom |
| Kora Finance | `kora-finance` | inchangé | Instance en ligne | Offre commerciale |
| MineFleet360 | `minefleet-360` | MineFleet 360 | Instance en ligne, titrée « MINEFLEET 360 » | Offre commerciale |
| FretSignal | `logistiq-360-africa` | LogistiQ 360 Africa | Aucune instance joignable constatée | Correspondance confirmée le 13 décembre 2026 ; le 15 décembre, le propriétaire a décidé de garder la fiche au référentiel interne, « En développement », non publiée et non commercialisable (voir `docs/CATALOGUE_PUBLICATION_WORKFLOW.md`) |
| DossierGO | `tender360-africa` | Tender360 Africa | Aucune instance joignable constatée | Correspondance confirmée le 13 décembre 2026 ; le 15 décembre, le propriétaire a décidé de garder la fiche au référentiel interne, « En développement », non publiée et non commercialisable (voir `docs/CATALOGUE_PUBLICATION_WORKFLOW.md`) |

Une instance en ligne ne prouve pas une disponibilité commerciale : l'état affiché reste « non vérifié » jusqu'à une décision enregistrée.

## Références

`scripts/reference-claims.mjs` sépare les réalisations DSIG et les missions via partenaire du parcours du fondateur. Les deux listes sont vides : aucun document ne les établit dans ce dépôt. Chaque ajout exige l'accord de l'organisation citée, un approbateur, une date et une référence de preuve.
