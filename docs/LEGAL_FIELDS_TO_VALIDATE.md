# Informations légales à valider (V161, issue #152)

État au 2 décembre 2026 (`main` 38adfb9) : `node scripts/legal-content.mjs` → **17 champs manquants**.
La publication de la vitrine et l'ouverture du formulaire de contact (#156) restent bloquées tant que ces champs ne sont pas renseignés.

Chaque champ de `scripts/legal-content.mjs` exige `value`, `confirmed: true`, `source` (référence du document officiel) et `validatedBy` (personne nommée).
Les valeurs proposées ci-dessous sont des **constats techniques à confirmer**. Elles ne sont pas publiées et ne doivent pas l'être sans cette validation humaine.

## A. Éditeur : documents officiels de l'entreprise (direction)

| Champ | Ce qu'il faut | Document source attendu |
|---|---|---|
| `legal_name` | Dénomination sociale exacte | Extrait RCCM / statuts |
| `legal_form` | SARL, SA, SAS, SURL… | Statuts |
| `share_capital` | Montant et devise | Statuts |
| `rccm` | Numéro RCCM | Extrait RCCM |
| `nif` | Numéro d'identification fiscale | Attestation NIF |
| `registered_office` | Adresse complète du siège | Extrait RCCM |
| `legal_representative` | Nom et fonction | Extrait RCCM / PV de nomination |
| `publication_director` | Nom de la personne responsable de la publication | Décision interne |

Le site indique aujourd'hui « Projet de société en structuration ». Si la société n'est pas encore immatriculée, ces champs ne peuvent pas être remplis : la vitrine reste en NO-GO.

## B. Hébergeur : constats techniques à confirmer sur le contrat

| Champ | Valeur proposée | Preuve | À vérifier |
|---|---|---|---|
| `host_name` | OVH SAS | `dsig-consulting.com` → A `51.75.248.4` ; RIPE : réseau `PCI-GRA6` (Gravelines, FR), mainteneur `OVH-MNT` | Raison sociale sur la facture ou le contrat OVHcloud |
| `host_address` | 2 rue Kellermann, 59100 Roubaix, France | Siège social publié par OVH | Adresse sur la facture |
| `host_contact` | https://www.ovhcloud.com | Site de l'hébergeur | Ajouter le téléphone indiqué sur la facture si souhaité |

## C. Confidentialité : constats et décisions

| Champ | Constat / proposition | Preuve | Décision attendue |
|---|---|---|---|
| `email_provider` | IONOS (messagerie de `contact@dsig-consulting.com`) | MX `mx00.ionos.fr` / `mx01.ionos.fr` ; SPF `include:_spf-eu.ionos.com` | Confirmer le contrat. Si le formulaire est ouvert, ajouter Resend (notifications internes sans donnée personnelle, `CONTACT_SERVICE_V174.md`). |
| `email_retention` | Pas de valeur technique : durée de conservation des échanges | Service de contact : `DSIG_CONTACT_RETENTION_DAYS`, défaut 1095 jours (3 ans), « à valider » | Fixer une durée (exemple : 3 ans après le dernier contact) |
| `log_retention` | Aucun journal d'accès HTTP n'est enregistré | Pas de directive `log` dans `deploy/public/Caddyfile` ni dans `sites/dsig-public.caddy` du proxy partagé | Voir le point d'exploitation ci-dessous, puis fixer une durée |
| `data_controller` | Normalement l'entité éditrice (section A) | — | Nommer l'entité et le contact |
| `applicable_law` | Revue juridique : droit guinéen de la protection des données personnelles ; RGPD si des personnes situées dans l'UE sont visées (le site mentionne la France) | — | Avis juridique écrit |
| `supervisory_authority` | Revue juridique | — | Autorité compétente confirmée par le juriste |

### Point d'exploitation constaté (non modifié)

Les journaux Docker des conteneurs `dsig-public-vitrine-1` et `vps-proxy-caddy-1` utilisent le pilote `json-file` **sans rotation** (`max-size` et `max-file` absents). Le conteneur REC, lui, est limité à 5 × 10 Mo.
Ces journaux ne contiennent pas d'accès HTTP, mais ils peuvent contenir des erreurs avec des données techniques. La durée réellement conservée n'est donc pas bornée.
La correction (options de journalisation, puis recréation des conteneurs) touche la production et le proxy partagé. Elle demande une autorisation explicite et une fenêtre d'intervention.

## Après réception des documents

1. Renseigner les champs dans `scripts/legal-content.mjs` (valeur, `confirmed: true`, `source`, `validatedBy`) dans une PR dédiée.
2. `node scripts/legal-content.mjs` doit afficher `"complete": true` ; la CI publique doit être verte.
3. Release Gate de la vitrine, puis déploiement avec approbation explicite. Aucun déploiement automatique.
