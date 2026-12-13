# PROD-02 — Audit fonctionnel de la plateforme DSIG Consulting

- Date : 2026-12-12
- Révision lue (constats A1 à A4 en cours de correction) : `f592bdce6def87d3388a783f73ab22b66224051f`
- Objet : **le code du dépôt, pas un déploiement**. Aucun site, conteneur actif, minuteur ou base réelle n'a été consulté.
- **Aucune décision de ce document n'autorise une mise en production.**

> **Suivi au 13 décembre 2026.** Corrigées dans `main` : A1, A3, A4, A13. Corrigées dans la PR groupée V321–V336, non fusionnée : A5, A7, A8, A9, A10, A11, A12, A14 (devis, missions, CRM et recherche globale), A15, A16 (tâches et rendez-vous). Atténuée : A2. Ouverte : A6, liée aux mentions légales. Le reste du document décrit `f592bdc`.

## 1. Méthode et limites

- Les constats viennent de la lecture du code. Les numéros de ligne sont ceux de la révision ci-dessus.
- Les anomalies ont été trouvées **par lecture** : aucune n'a été reproduite par un test écrit pour cela.
- Des tests ciblés existants ont été lancés (section 5). La suite complète et les tests navigateur (`browser_e2e.py`) n'ont pas été lancés : leur résultat est **non vérifié** ici. Un test navigateur cité prouve donc qu'un test existe, pas qu'il passe.
- Les tests Node (`scripts/test-public-*.mjs`, `scripts/test-public-cms-*.mjs`) n'ont pas été lancés : **non vérifié**.

Sens des décisions :

| Décision | Sens |
|---|---|
| GO | Fonction câblée et testée, sans réserve connue |
| GO CONDITIONNEL | Parcours principal câblé et couvert par des tests, mais des conditions écrites restent à lever |
| NO GO | Fonction absente, sans appelant, ou qui ne remplit pas son but |

**Condition commune à tous les modules internes** : `server.py` refuse de démarrer en production (`server.py:596-598`, `672-674`, seuls DEV et REC sont admis). `prod_private_business_runtime.py:1-6` se décrit comme « not yet an executable CLI ». Aucun module interne ne peut donc recevoir un GO simple.

## 2. Synthèse

| # | Module | Décision | Raison principale |
|---|---|---|---|
| 1 | Vitrine publique | GO CONDITIONNEL | Export statique câblé ; formulaire non constructible tant que des champs légaux sont vides |
| 2 | Expertises et offres | GO CONDITIONNEL | Pages câblées ; aucune des 11 fiches produit n'est approuvée |
| 3 | CMS | **NO GO** | Aucun lanceur, éditeur sans appel à l'API |
| 4 | CRM | GO CONDITIONNEL | Câblé et testé ; statuts non reliés aux devis et missions |
| 5 | Organisations et contacts | GO CONDITIONNEL | Câblé ; pas de fiche contact séparée |
| 6 | Prospects et opportunités | GO CONDITIONNEL | Doublon possible à la conversion |
| 7 | Tâches commerciales | GO CONDITIONNEL | Câblé ; commerciaux non alertés |
| 8 | Devis | GO CONDITIONNEL | PDF toujours marqué « RECETTE » ; acceptation possible sans preuve |
| 9 | Contrats | GO CONDITIONNEL | Registre de preuves, pas de signature électronique |
| 10 | Consultants | GO CONDITIONNEL | Câblé ; statut non lié aux missions |
| 11 | Missions | GO CONDITIONNEL | CRA refusé impossible à corriger (bloquant) |
| 12 | Facturation | GO CONDITIONNEL | Registre interne de créances, pas une facture légale |
| 13 | Encaissements | GO CONDITIONNEL | Pas de correction ; trésorerie sans le SaaS |
| 14 | Abonnements SaaS | GO CONDITIONNEL | La suspension n'arrête ni la facturation ni le MRR |
| 15 | Gestion documentaire | GO CONDITIONNEL | Quota total de 20 Mio sans suppression (bloquant) |
| 16 | Portail client | GO CONDITIONNEL | Section « Documents contractuels » toujours vide |
| 17 | Support | **NO GO** | Le client ne voit pas la réponse, l'équipe n'est pas alertée |
| 18 | Notifications | GO CONDITIONNEL | Visibles par ADMIN et DIRECTION seulement |
| 19 | Cockpit de direction | GO CONDITIONNEL | Câblé ; trésorerie sans le SaaS |
| 20 | Interconnexion Kora Finance | **NO GO** | Aucun appelant, aucun transfert |
| 21 | DSIG AI Gateway | **NO GO** | Aucun appelant, refusé en PROD |

Bilan : 0 GO, 17 GO CONDITIONNEL, 4 NO GO.

## 3. Anomalies par gravité

### Élevée

| ID | Anomalie | Preuve | Scénario d'échec |
|---|---|---|---|
| A1 | Un CRA refusé ne peut plus être saisi | `missions.py:11` (unicité mission, consultant, jour), `missions.py:101-107`, `own_activity.py:32-36` | Un consultant saisit 0,5 jour au lieu de 1. Le chef de projet refuse. La nouvelle saisie reçoit 409 « CRA déjà enregistré ». Ce jour n'est jamais compté ni facturé en régie. |
| A2 | Coffre documentaire limité à 20 Mio au total, sans suppression | `documents.py:10`, `documents.py:100` ; aucun `DELETE FROM documents` dans l'application | Après environ 20 fichiers de 1 Mio, versions comprises, tout dépôt est refusé par « Quota documentaire atteint. », sans solution dans l'interface. |
| A3 | La réponse du support n'arrive pas au client | `client_portal.py:76-78` (pas de champ `resolution`), `dist/client-portal.js` | L'équipe résout un ticket avec une explication. Le client voit « RESOLU » sans l'explication. |
| A4 | Un ticket client n'alerte personne | `client_portal.py:121-125` (seulement un événement d'audit) ; aucune lecture de `customer_tickets` hors `crm.py` et `client_portal.py` | Un client signale une panne. Si personne n'ouvre le CRM, le ticket dépasse son délai sans aucun signal. |

### Moyenne

| ID | Anomalie | Preuve | Scénario d'échec |
|---|---|---|---|
| A5 | La trésorerie ignore les encaissements SaaS mais compte toutes les dépenses | `treasury.py:67-74`, `reporting.py:92` ; affichage `dist/direction.js` (« Flux de trésorerie enregistrés ») et `dist/billing.js:49` | Un client SaaS paie 10 000 000 GNF. Le tableau affiche 0 en entrée et un flux net négatif. Seule la consolidation (`reporting.py:16-59`) compte le SaaS. |
| A6 | Le PDF du devis porte toujours le filigrane de recette | `quote_pdf.py:33`, `40`, `161-162` ; aperçu `dist/quotes.js:35` | Sans modification du code, chaque proposition envoyée à un vrai client affiche « RECETTE — DOCUMENT NON CONTRACTUEL ». |
| A7 | Un devis peut être créé ou passé en ACCEPTE sans transmission ni preuve | `quotes.py:89`, `138-158` ; option présente dans `dist/quotes.html` ; puis `missions.py:54`, `79-82` | Un commercial choisit « Accepté » dans le formulaire. Une mission peut être créée sans preuve d'accord ni contrat signé enregistré. |
| A8 | Doublon d'opportunité à la conversion d'une demande | `request_conversion.py:35`, `43-49` | Un commercial déplace le prospect automatique en QUALIFIE, puis convertit la demande. Une deuxième opportunité est créée et le pipeline est compté deux fois. L'écran annonce bien « Créer une opportunité CRM » (`dist/admin.js:17-18`), mais sans parler de doublon. |
| A9 | La suspension SaaS n'a pas d'effet financier ni technique | `crm.py:339-348`, `389-390`, `299-330` | Un abonnement suspendu reste compté dans le MRR et proposé à la facturation. Aucun accès produit n'est coupé. |
| A10 | Les responsables opérationnels n'ont pas accès aux notifications | `accounts.py:6-17` | Une tâche en retard crée un rappel que le commercial concerné ne peut pas lire. Même cas pour PROJET (CRA) et COMPTABLE (jalons). |
| A11 | Aucune correction d'un encaissement | `billing.py:408-494` (création seulement) | Un paiement saisi avec un mauvais montant reste dans les totaux. |
| A12 | Un seul agenda pour toute l'entreprise | `appointments.py:28` | Deux commerciaux veulent deux rendez-vous à 10 h. Le second reçoit 409 « Créneau occupé ». |

### Faible

| ID | Anomalie | Preuve | Scénario d'échec |
|---|---|---|---|
| A13 | Limites de débit communes derrière un proxy | `server.py:497-505`, `authentication.py:78` (adresse TCP directe) ; `contact_service.py:44-45`, `240` | Derrière un proxy, tous les visiteurs partagent la même limite : 10 essais de connexion par minute pour tout le monde. Pour le contact public, 60 requêtes par heure, même invalides, bloquent le formulaire. |
| A14 | Recherche sensible aux majuscules accentuées | `quotes.py:110`, `crm.py:1160` (`lower()` de SQLite est limité à l'ASCII) | Chercher « école » ne trouve pas « École ». La recherche globale n'a pas ce défaut. |
| A15 | La même personne peut saisir et valider un CRA | `missions.py:91-107` | Un compte PROJET saisit puis valide seul des jours facturables. |
| A16 | Listes tronquées | `crm_tasks.py:101` (200), `appointments.py:46-48` (100) | Au-delà de la limite, des éléments ne sont plus dans la liste. |

## 4. Détail par module

### 4.1 Vitrine publique — GO CONDITIONNEL
- **Présent** : export statique `scripts/build-public-site.mjs`, image `Dockerfile.public`, règles `deploy/public/Caddyfile` (bloque `/api`).
- **Partiel** : le formulaire est refusé tant que des champs légaux manquent (`scripts/build-public-site.mjs:348`). `applicable_law` et `supervisory_authority` sont vides (`scripts/legal-content.mjs:42-43`). Il reste un lien e-mail. Le site est construit sans blog.
- **Câblage** : le contact public est un service séparé, `contact_service.py`, refusé sans `DSIG_CONTACT_ENABLED=1` (`:228`). Le passage vers le CRM est manuel (`contact_import.py`). Aucun minuteur pour `--notify` n'est versionné dans `deploy/`, alors que `CONTACT_SERVICE_V174.md:72` demande de le planifier.
- **Tests** : `test_contact_service.py`, `test_contact_import.py`, `test_server.py:408`, `scripts/test-public-*.mjs`.
- **Tests manquants** : parcours complet formulaire public vers CRM (non trouvé).
- **Risque** : une demande reçue reste ignorée si personne ne lance la notification (A13 aussi).
- **Conditions** : faire valider les champs légaux ; planifier et surveiller `--notify` et `--purge`.

### 4.2 Expertises et offres — GO CONDITIONNEL
- **Présent** : `dist/expertise.js`, offres (`scripts/build-public-site.mjs:155-170`), secteurs (`:221`).
- **Partiel** : les 11 produits ont `approved:false` (`scripts/product-approvals.mjs:13-26`). Aucune fiche produit n'est donc exportée : c'est voulu. Les offres ne sont que des demandes par e-mail.
- **Incohérence** : deux catalogues existent. `crm.py:34-100` a 8 produits, `scripts/product-content.mjs` en a 11, avec des identifiants différents (`minefleet360` et `minefleet-360`). Aucun test de concordance trouvé.
- **Tests** : `scripts/test-public-*.mjs`, `test_server.py:408`.
- **Condition** : approbation métier écrite des fiches à publier.

### 4.3 CMS — NO GO
- **Présent** : modules privés `scripts/public-cms-*.mjs`.
- **Non opérationnel** : `createPrivateCmsAuthRuntime` n'est importé que par `public-cms-loopback-https.mjs`, lui-même importé seulement par des tests. Aucun lanceur. L'éditeur (`public-cms-articles/editor.mjs`) télécharge un brouillon JSON et n'appelle jamais `/api/cms/articles`. Les modules d'audit, de revue et de reprise ne servent que dans des tests.
- **Aucune** route dans `server.py`, aucun écran dans l'application.
- **Tests** : `.github/workflows/cms.yml`, `test_cms_draft_integrity_evidence.py`. Ils prouvent des briques, pas un CMS utilisable.

### 4.4 CRM — GO CONDITIONNEL
- **Câblage** : `crm.py:1095-1216`, table `opportunities`, écrans `dist/crm.js:24-35` et `dist/crm-board.js`.
- **Partiel** : le statut est libre. Accepter un devis (`quotes.py:162-191`) ou créer une mission (`missions.py:75-85`) ne met pas l'opportunité à jour. Les e-mails commerciaux passent par le logiciel de messagerie de l'utilisateur.
- **Tests** : `test_server.py`, `test_business_routes.py`, navigateur (non lancé).
- **Tests manquants** : cohérence entre statut d'opportunité, devis et mission.
- **Risque** : taux de transformation faux dans le cockpit si un commercial oublie un statut.
- **Non vérifié** : fonctions partenaires (`crm.py:427-682`), `crm_emails.py`.

### 4.5 Organisations et contacts — GO CONDITIONNEL
- **Câblage** : `organizations.py:12-115`, vue 360 `client_overview.py`, écrans `dist/organizations.js`, `dist/client.js:23`.
- **Partiel** : il n'existe pas de fiche contact. Nom et e-mail sont des champs de l'opportunité. Une personne présente dans deux affaires est saisie deux fois.
- **Tests** : `test_business_routes.py:394` (passer un client en prospect ferme le portail).
- **Condition** : accepter par écrit l'absence de fiche contact, ou la créer.

### 4.6 Prospects et opportunités — GO CONDITIONNEL
- **Câblage** : `POST /api/requests` (`server.py:483-516`), `lead_automation.py:50-79`, `request_conversion.py:24-62`, `dist/admin.js`.
- **Tests** : `test_lead_automation.py:72` (e-mail déjà connu), `:101` (conversion normale).
- **Tests manquants** : conversion d'un prospect déjà déplacé ou marqué DUPLICATE.
- **Anomalie** : A8. **Condition** : réutiliser l'opportunité existante.

### 4.7 Tâches commerciales — GO CONDITIONNEL
- **Câblage** : `crm_tasks.py:21-164`, `dist/taches.js:11` ; rendez-vous `appointments.py`, `dist/appointments.js`.
- **Tests** : `test_crm_tasks.py`, `test_appointments.py`.
- **Anomalies** : A10, A12, A16. Les heures des rendez-vous sont en UTC ; l'écran l'indique.
- **Condition** : rendre les retards visibles au commercial concerné.

### 4.8 Devis — GO CONDITIONNEL
- **Câblage** : tables `quotes.py:17-45`, calcul `:73-81`, routes `:96-191`, PDF `quote_pdf.py`, écran `dist/quotes.js`.
- **Présent** : calcul décimal, marge interne, transmission et décision avec preuve texte.
- **Partiel** : aucun envoi réel, aucune TVA.
- **Tests** : `test_quote_pdf.py`, `test_quote_followups.py`, `test_server.py`, `test_business_integrity.py`. `test_quote_pdf.py:44` **exige** le filigrane de recette.
- **Tests manquants** : refus d'une acceptation directe sans preuve.
- **Anomalies** : A6, A7, A14. **Conditions** : filigrane selon l'environnement et mentions validées ; acceptation seulement avec preuve.

### 4.9 Contrats — GO CONDITIONNEL
- **Câblage** : `quotes.py:47-71` (référence, date, preuve), renouvellements `contracts.py:13-55` avec double validation (`:44`), écran `dist/missions.js`.
- **Partiel** : pas de signature électronique, pas de fichier joint au contrat à cet endroit, contrat non obligatoire pour créer une mission (A7).
- **Tests** : `test_business_integrity.py:101`, `test_server.py`.
- **Condition** : décider si le contrat signé est obligatoire avant une mission.

### 4.10 Consultants — GO CONDITIONNEL
- **Câblage** : `consultants.py:12-95`, `dist/consultants.js:8`.
- **Partiel** : créer une mission ne change pas le statut du consultant. Il reste « DISPONIBLE » et proposé dans la liste. Une mission à dates qui se chevauchent est toutefois refusée par le serveur (`missions.py:84`, `89`).
- **Tests** : `test_server.py:2068`.
- **Condition** : lier le statut aux missions ou écrire la procédure manuelle.

### 4.11 Missions — GO CONDITIONNEL
- **Câblage** : `missions.py:9-119`, `own_activity.py:6-36`, écrans `dist/missions.js`, `dist/my-activity.js`.
- **Tests** : `test_server.py:890` et suivantes (droits, double saisie, clôture, coûts).
- **Tests manquants** : CRA refusé puis ressaisi.
- **Anomalies** : A1 (**à corriger avant tout usage réel**), A15.

### 4.12 Facturation — GO CONDITIONNEL
- **Câblage** : `billing.py:185-494`, `credit_notes.py`, `billing_automation.py`, écran `dist/billing.js`.
- **Partiel** : registre interne de créances HT. Pas de TVA, pas de PDF de facture, référence saisie à la main. Ce n'est **pas** un outil de facturation légale.
- **Partiel** : les relances portent « [REC TEST] » (`billing_automation.py:115-129`) et ne sont planifiées qu'en REC.
- **Tests** : `test_business_integrity.py:57-75`, `test_credit_notes.py`, `test_billing_automation.py`, `test_server.py`.
- **Condition** : garder un outil de facturation légale à côté ; l'écrire dans les procédures.

### 4.13 Encaissements — GO CONDITIONNEL
- **Câblage** : `billing.py:408-494`, `treasury.py`, `reconciliation.py`, `dist/billing.js`.
- **Partiel** : saisie manuelle après paiement. Pas de paiement en ligne. `mobile_payment_reconciliation.py` n'a **aucun appelant hors tests** : non opérationnel.
- **Tests** : `test_server.py:1076-1092`, `test_mobile_payment_reconciliation.py` (brique isolée).
- **Tests manquants** : trésorerie avec un encaissement SaaS ; correction d'une erreur.
- **Anomalies** : A5, A11. **Condition** : corriger ou indiquer clairement « hors SaaS » ; ajouter une contre-écriture.

### 4.14 Abonnements SaaS — GO CONDITIONNEL
- **Câblage** : tables `crm.py:132-224`, factures `:226-281`, métriques `:335-361`, cycle de vie `:903-943`, abonnements `:945-1008` ; écrans `dist/crm.js:60-160`, `dist/billing.js:106-159`.
- **Partiel** : c'est un registre commercial. Il ne pilote aucun produit. Pas d'avoir SaaS.
- **Tests** : `test_server.py:1694`, `1910`, `1981`, `1994`, `2025`, `test_notification_automation.py`.
- **Tests manquants** : effet d'une suspension sur MRR et facturation.
- **Anomalie** : A9. **Condition** : fixer la règle métier de suspension, puis la tester.

### 4.15 Gestion documentaire — GO CONDITIONNEL
- **Câblage** : `documents.py:9-106`, `antivirus.py`, `dist/documents.js`.
- **Présent** : chiffrement, empreinte sha256, antivirus au dépôt et au téléchargement, versions.
- **Partiel** : seul ADMIN a ce droit (`accounts.py:6-17`). L'objet lié se saisit par identifiant technique.
- **Tests** : `test_business_routes.py:250`, `427-429`, `test_server.py`.
- **Tests manquants** : atteinte du quota.
- **Anomalie** : A2 (**à corriger avant tout usage réel**).

### 4.16 Portail client — GO CONDITIONNEL
- **Câblage** : `client_portal.py:25-127`, `dist/client-portal.js:4-12`.
- **Non opérationnel** : « Documents contractuels » est dans le menu, mais le serveur renvoie toujours une liste vide (`client_portal.py:28-31`).
- **Tests** : `test_server.py:1337`, `test_business_routes.py:371-399`, `test_rec_object_isolation.py` et `test_rec_saas_isolation.py` (ces deux derniers non lancés).
- **Conditions** : retirer ou terminer la section documents ; corriger A3.

### 4.17 Support — NO GO
- **Câblage** : `crm.py:765-839`, table `customer_tickets`, `dist/crm.js:181-198`, dépôt par `client_portal.py:121-125`.
- **Pourquoi NO GO** : le dépôt fonctionne, mais le client ne lit pas la réponse (A3) et l'équipe n'est pas alertée (A4). Pas de fil d'échange. Deux états seulement. Priorité toujours NORMALE depuis le portail.
- **Tests** : `test_server.py:1337-1443` (création et isolement), navigateur `browser_e2e.py:1493` (non lancé).
- **Tests manquants** : réponse visible côté client, alerte de ticket en retard.

### 4.18 Notifications — GO CONDITIONNEL
- **Câblage** : `notifications.py:8-112`, `alerts.py:10-38`, `dist/notifications.js`, `dist/alerts.js`. Le calcul dépend de `server.py --refresh-notifications` (`:630-643`).
- **Partiel** : minuteur fourni seulement pour REC (`deploy/systemd/dsig-rec-notifications.timer`) ; rien d'équivalent dans `deploy/systemd/staged-prod`. Pas d'e-mail pour le personnel. Les messages clients sont réservés à REC (`contact_mail.py:88-91`).
- **Tests** : `test_server.py:729`, `752`, `774`, `test_notification_automation.py`, `test_notification_actor_evidence.py`, `test_contact_mail.py`.
- **Anomalies** : A4, A10. État réel des minuteurs : **non vérifié**.

### 4.19 Cockpit de direction — GO CONDITIONNEL
- **Câblage** : `direction.py:14-65`, `controlling.py:24-52`, `reporting.py`, `weekly_report.py`, écrans `dist/direction.js`, `dist/rapport.js:16`, `dist/reporting.js`.
- **Présent** : montants séparés par devise, sans conversion.
- **Tests** : `test_server.py:1149`, `1540`, `1833-1848`, `test_weekly_report.py`.
- **Anomalies** : A5 ; taux de transformation lié à des statuts manuels (4.4).
- **Condition** : corriger A5 avant d'utiliser le flux net pour décider.

### 4.20 Interconnexion Kora Finance — NO GO
- **Présent** : `kora_export.py:11-74` prépare un lot proposé, avec `transfer_executed=False` et `import_authorized=False`.
- **Non opérationnel** : aucun appelant hors tests. Ni route, ni écran, ni commande, ni appel à Kora. Les factures SaaS sont exclues.
- **Tests** : `test_kora_export.py`, `test_kora_export_verification.py`, `test_kora_export_contract_v264.py`. Ils valident un format, pas une liaison.

### 4.21 DSIG AI Gateway — NO GO
- **Présent** : client `dsig_ai.py` et tri de demandes `ai_request_triage.py`.
- **Non opérationnel** : aucun import hors tests, ni route, ni écran, ni table. Désactivé par défaut et refusé en PROD (`dsig_ai.py:109-110`). `docs/AI_GATEWAY_INTEGRATION.md` conclut aussi à un NO-GO d'activation.
- **Tests** : `test_dsig_ai.py`, `test_ai_request_triage.py`, avec une passerelle simulée.

## 5. Tests réellement exécutés

Commande : `~/dsig-wt/run-tests.sh /home/ubuntu/dsig-wt-b/readiness [timeout 580] python -m unittest ...` (conteneur isolé, sans réseau).

| Lot | Modules | Résultat |
|---|---|---|
| 1 | `test_business_routes`, `test_business_integrity`, `test_credit_notes`, `test_lead_automation`, `test_crm_tasks`, `test_appointments`, `test_recruitment`, `test_quote_pdf`, `test_quote_followups`, `test_billing_automation` | 72 tests en 130,7 s — OK |
| 2 | `test_notification_automation`, `test_notification_actor_evidence`, `test_contact_mail`, `test_contact_delivery`, `test_contact_service`, `test_contact_import`, `test_weekly_report`, `test_global_search`, `test_retention`, `test_kora_export`, `test_kora_export_verification`, `test_kora_export_contract_v264`, `test_mobile_payment_reconciliation`, `test_dsig_ai`, `test_ai_request_triage` | 92 tests en 27,6 s — OK |
| 3 | `test_server` | 64 tests en 92,3 s — OK |

Total : 228 tests, 0 échec, 0 erreur. Le lot 1 a pris 9 min 33 s au total, attente du verrou partagé comprise.

Non lancés : suite complète, `browser_e2e`, tests Node, et tous les autres fichiers `test_*.py`.

Un test vert montre que le comportement prévu par ce test est respecté. Il ne contredit pas les anomalies de la section 3, qui ne sont pas couvertes.

## 6. Ordre de correction proposé

1. A1, A2, A3, A4.
2. A5, A6, A7, A8.
3. A9 à A12, puis A13 à A16.
4. Pour chaque correction : un test qui échoue avant et passe après.
