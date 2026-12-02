# Informations légales à valider (V161, issue #152)

État au 2 décembre 2026 : `node scripts/legal-content.mjs` → **5 champs manquants** (17 au départ).
La publication de la vitrine et l'ouverture du formulaire de contact (#156) restent bloquées tant que ces champs ne sont pas renseignés.

Chaque champ de `scripts/legal-content.mjs` exige `value`, `confirmed: true`, `source` (référence du document officiel) et `validatedBy` (personne nommée).
Le champ facultatif `valueEn` donne la version anglaise de la même valeur validée ; il est soumis aux mêmes contrôles.

## Renseignés (validés par Moussa KABA, 2 décembre 2026)

| Champ | Valeur (FR / EN) | Source |
|---|---|---|
| `legal_name` | DSIG-CONSULTING | Extrait RCCM n° GN.TCC.2026.19431 |
| `legal_form` | Société à responsabilité limitée (SARL) / Limited liability company (SARL) | Extrait RCCM |
| `share_capital` | 20 000 000 GNF | Extrait RCCM |
| `rccm` | GN.TCC.2026.19431 | Extrait RCCM |
| `nif` | 323766204 | Communiqué par la direction |
| `registered_office` | Lambagny, commune de Ratoma, Conakry, Guinée / Lambagny, Ratoma, Conakry, Guinea | Extrait RCCM (formulation confirmée par la direction) |
| `legal_representative` | Moussa KABA, gérant / Moussa KABA, manager (gérant) | Extrait RCCM |
| `publication_director` | Sekouna KABA | Extrait RCCM |
| `host_name` | OVH SAS | Confirmation de la direction ; IP `51.75.248.4` attribuée à OVH (RIPE, `OVH-MNT`, `PCI-GRA6`) |
| `host_address` | 2 rue Kellermann, 59100 Roubaix, France | Confirmation de la direction |
| `data_controller` | DSIG-CONSULTING | Confirmation de la direction |
| `email_retention` | 3 ans / 3 years | Confirmation de la direction (cohérent avec `DSIG_CONTACT_RETENTION_DAYS` = 1095) |

## Encore à fournir

| Champ | Constat / proposition | Décision attendue |
|---|---|---|
| `host_contact` | https://www.ovhcloud.com | Confirmer (et ajouter le téléphone de la facture OVH si souhaité) |
| `email_provider` | IONOS (MX `mx00.ionos.fr` / `mx01.ionos.fr` ; SPF `include:_spf-eu.ionos.com`) | Confirmer. Si le formulaire est ouvert, ajouter Resend (notifications internes sans donnée personnelle, `CONTACT_SERVICE_V174.md`). |
| `log_retention` | Aucun journal d'accès HTTP n'est enregistré (pas de directive `log` dans `deploy/public/Caddyfile` ni dans `sites/dsig-public.caddy`) | Fixer une durée, après le point d'exploitation ci-dessous |
| `applicable_law` | Revue juridique : droit guinéen de la protection des données personnelles ; RGPD si des personnes situées dans l'UE sont visées (le site mentionne la France) | Avis juridique écrit |
| `supervisory_authority` | Revue juridique | Autorité compétente confirmée par le juriste |

### Point d'exploitation constaté (non modifié)

Les journaux Docker des conteneurs `dsig-public-vitrine-1` et `vps-proxy-caddy-1` utilisent le pilote `json-file` **sans rotation** (`max-size` et `max-file` absents). Le conteneur REC, lui, est limité à 5 × 10 Mo.
Ces journaux ne contiennent pas d'accès HTTP, mais ils peuvent contenir des erreurs avec des données techniques. La durée réellement conservée n'est donc pas bornée.
La correction (options de journalisation, puis recréation des conteneurs) touche la production et le proxy partagé. Elle demande une autorisation explicite et une fenêtre d'intervention.

## Après réception des informations restantes

1. Renseigner les champs dans `scripts/legal-content.mjs` (valeur, `confirmed: true`, `source`, `validatedBy`) dans une PR dédiée.
2. `node scripts/legal-content.mjs` doit afficher `"complete": true` ; la CI publique doit être verte.
3. Release Gate de la vitrine, puis déploiement avec approbation explicite. Aucun déploiement automatique.
