# Matrice de couverture métier

Périmètre : ce que `server.py` route réellement et les pages de `dist/`. Une cellule cite le test qui la couvre ;
« — » signifie **non couvert**. Les tests pilotent le vrai serveur HTTP sur une base SQLite temporaire, sauf mention contraire.

## Légende des preuves

| Code | Test |
|---|---|
| M | `test_business_routes.RouteMatrixTests.test_rbac_matrix_over_http` (toutes les routes x 10 rôles, 6 rôles sans MFA, anonyme, jeton forgé ; base inchangée) |
| D | `RouteMatrixTests.test_every_route_is_declared` / `test_undeclared_route_is_detected` (routes lues dans le code : une route non déclarée échoue) |
| O | `RouteMatrixTests.test_csrf_on_every_mutating_route` |
| V | `RouteMatrixTests.test_body_controls_on_every_mutating_route` |
| T | `test_business_routes.TenantIsolationTests` |
| K | `test_business_integrity.ConcurrencyTests`, R : `RequestConcurrencyTests` |
| S | `test_business_integrity.SessionTests` |
| P | `test_business_integrity.PersistenceTests.test_state_survives_process_restart` (arrêt brutal du processus) |
| X | `test_business_integrity.RobustnessTests`, F : `PublicFormTests` |
| SRV | `test_server.IntakeTests.<test>` ; UI : `browser_e2e.<test>` (Playwright, exécuté en CI) |
| B | `test_rec_business_acceptance.AcceptanceTests` (serveur réel intact et serveurs volontairement cassés) |

L'autorisation (M, D, O) et la validation du corps (V) couvrent **toutes** les routes authentifiées ; elles ne sont pas répétées.
L'application est mono-entreprise : le personnel partage les données ; seuls le portail client, l'activité consultant,
les tâches commerciales et les sessions sont cloisonnés. « n/a » : ressource interne sans cloisonnement par organisation
(un client ou un consultant y reçoit 403, preuve T avec identifiants réels).

## Fonctions présentes

| Fonction | Routes `/api/admin/` | Pages | Nominal | Erreur / validation | Persistance | Concurrence | Isolation | UI | Non-régression |
|---|---|---|---|---|---|---|---|---|---|
| Formulaire public | `POST /api/requests` | index, en, expertise | SRV valid_request_persists | F, X, SRV invalid_requests | P | F, R | F (aucune lecture publique) | public_intake_and_catalogue | test_form_fields |
| Demandes | `requests*` | admin | SRV admin_filter_workflow_and_audit | SRV request_workflow_assignment | P | R | n/a | crm_prospect_conversion, request_conversion_says_what_it_does | test_lead_automation, test_request_conversion_reuse, test_retention |
| Aide au tri par IA (V310), désactivée par défaut : suggestion jamais appliquée, décision humaine tracée | `requests/ID/triage` | admin | test_request_triage | test_request_triage (échec, refus, candidatures exclues) | P | test_request_triage (une à la fois, reprise) | n/a | ai_request_triage | test_request_triage, effacement compris |
| Authentification, MFA, sessions | `/api/auth/*` | connexion | SRV mfa_and_shared_session | S | SRV login_session_committed | S | S | admin_mfa_all_modules | test_rec_named_auth / session_lifecycle |
| Comptes et rôles | `accounts` | accounts | SRV named_accounts | SRV account_deletion_and_archive | — | S (activation) | n/a | account_lifecycle | test_rec_rbac_matrix |
| Audit | `audit` | audit | B audit_read | SRV (filtres) | — | — | n/a | admin_mfa_all_modules | B |
| CRM, opportunités | `crm`, `crm/ID` | crm | SRV crm_lifecycle | SRV crm_qualification | P | K | n/a | crm_kanban_pipeline | test_global_search |
| Score d'aide à la décision (V292) : calculé à la lecture, jamais stocké, ne modifie rien | `requests`, `crm` (champ `lead_score`, tri `crm?sort=score`) | admin, crm | test_lead_scoring | test_lead_scoring (tri, bornes, anonymisées, candidatures) | n/a (aucune écriture) | n/a | RH sans score, test_lead_scoring | crm_score_and_acquisition | test_lead_scoring |
| Cockpit d'acquisition (V295) : lecture seule | `crm/acquisition` | crm | test_acquisition_cockpit | test_acquisition_cockpit (période, base vide) | n/a (aucune écriture) | n/a | n/a | crm_score_and_acquisition | test_acquisition_cockpit |
| Organisations, vue 360 | `crm/organizations*` | crm, client | SRV organization_directory | SRV prospect_client_conversion | P | K, R | n/a | client_360_sheet | B crm_read |
| Tâches | `crm/tasks` | taches | test_crm_tasks | X, test_crm_tasks | — | — | T | commercial_tasks | test_crm_tasks |
| Rendez-vous | `crm/appointments` | appointments | test_appointments | X | — | — | n/a | tender_pipeline_and_appointment, diary_owner_pages | test_appointments, test_appointment_owners |
| Modèles et e-mails préparés (pas d'envoi) | `crm/email*` | modeles-email | test_crm_emails | X, test_crm_emails | — | — | n/a | client_email_templates | test_crm_emails |
| Devis, PDF | `quotes*` | quotes | SRV quote_lifecycle | SRV quote_transmission | P | K | T (PDF refusé) | quote_templates | test_quote_pdf |
| Contrats, renouvellements | `quotes/ID/contract`, `missions/ID/renewals` | missions | SRV end_to_end_prospect_to_paid | T (renouvellement croisé, auto-validation) | P | K | T | contract_renewal | test_rec_contract_mission |
| Missions, équipes, CRA | `missions*` | missions | SRV mission_lifecycle | SRV mission_lifecycle | P | K | T | browser_prospect_to_paid | test_rec_contract_mission, test_activity_separation |
| Activité consultant | `my-activity` | my-activity | T | T | — | — | T | consultant_scope | test_rec_object_isolation |
| Créances, jalons, échéancier | `billing/*` | billing | SRV end_to_end_prospect_to_paid | SRV mission_lifecycle | P | K | T | fixed_price_milestones | test_rec_billing_payment |
| Paiements | `billing/payments` | billing | id. | X (référence) | P | K (double, partiel, référence) | T | browser_prospect_to_paid | B finance |
| Correction d'encaissement (V328), prestations et SaaS : contre-écriture demandée puis validée par une autre personne | `billing/payment-corrections` | billing | test_treasury_corrections | test_treasury_corrections (montant, devise, solde, refus) | — | test_treasury_corrections (validations simultanées) | T (matrice des rôles) | payment_correction_and_suspended_subscription | test_treasury_corrections |
| Suspension SaaS (V329) : hors MRR actif, aucune préparation pour une période débutant pendant la suspension | `crm/saas-subscriptions*` | crm, direction | test_treasury_corrections | test_treasury_corrections | — | K (version) | n/a | payment_correction_and_suspended_subscription | test_treasury_corrections |
| Avoirs sur créances | `billing/credit-notes` | billing, client-portal | test_credit_notes | test_credit_notes (dépassement, devise, référence) | — | test_credit_notes (avoirs simultanés) | test_credit_notes | — | test_credit_notes |
| Relances | `billing/reminders` | billing | SRV | test_billing_automation | — | — | n/a | — | test_quote_followups |
| Étapes commerciales sans suite, doublons | `notifications`, `crm` | crm | test_commercial_followups | X (doublon) | — | — | n/a | duplicate_opportunity_and_followup_reminder | — |
| Décaissements, trésorerie (prestations et SaaS) | `billing/expenses`, `planned-expenses` | billing | SRV finance_page_sizes, test_treasury_corrections | SRV mission_lifecycle | — | — | n/a | fixed_price_milestones | B finance |
| Rapprochement | `billing/reconciliation` | billing, direction | test_rec_reconciliation (handler) | id. (quatre yeux) | — | — | n/a | — | B finance |
| Lots de créances pour Kora (V331) : préparés, approuvés par une autre personne, signés, téléchargés ; **aucune transmission** | `billing/kora-batches*` | billing | test_kora_handoff | test_kora_handoff (clé absente, fichier altéré, créances modifiées, accusé invalide) | — | test_kora_handoff (un lot par contenu) | T (matrice des rôles) | kora_and_mobile_money_four_eyes | test_kora_export* |
| Relevés Mobile Money (V332) : import manuel CSV, encaissement après validation par une autre personne ; **aucun accès opérateur** | `billing/mobile-payments*` | billing | test_mobile_payments | test_mobile_payments (écarts, doublons, téléphones refusés) | — | test_mobile_payments (validation unique) | T (matrice des rôles) | kora_and_mobile_money_four_eyes | test_payment_batch_validation_v262 |
| Plafond du coffre documentaire (V335), réglable de 1 à 32 Mio, par organisation en option | `documents` (champ `usage`) | documents | test_document_quota | test_document_quota (démarrage refusé) | n/a | — | n/a | kora_and_mobile_money_four_eyes | test_document_quota |
| SaaS : offres, abonnements, factures | `crm/saas-*`, `billing/saas-*` | crm, billing | SRV saas_offer_lifecycle | SRV saas_billing_boundaries | — | — | test_rec_saas_isolation | saas_offer_draft | SRV |
| Changement d'offre SaaS | `crm/saas-subscriptions/ID/change` | crm | test_saas_changes | test_saas_changes | P | K (version) | T (matrice des rôles) | saas_offer_change | — |
| Grille tarifaire SaaS interne (V296) : proposée, puis validée par un administrateur, jamais publiée | `crm/price-grid*` | crm | test_price_grid | test_price_grid (montants, dates, chevauchement) | P | test_price_grid (validations simultanées) | n/a | price_grid_journey | test_price_grid |
| Partenaires, commissions | `crm/partners`, `billing/partner-*` | crm, billing | SRV partner_referrals | SRV partner_referrals | — | — | n/a | — | SRV |
| Support (V334) : conversation, notes internes, affectation, échéance par priorité, réouverture | `crm/customer-success*` | support | test_support, SRV customer_success | test_support (transitions, comptes non habilités, réglages) | P (tickets) | test_support (version, résolutions simultanées) | T, test_support | support_conversation_journey | test_support |
| Support côté client (V334) : messages, réouverture avec motif, un avis par résolution | `client-portal/tickets/ID*` | client-portal | test_support | test_support (notes jamais renvoyées) | — | test_support (avis simultanés) | T, test_support (autre organisation, ticket interne) | support_conversation_journey | test_support |
| Accès à l'espace client (V333) : liste en lecture seule, changement demandé par le support | `client-portal?kind=access` | client-portal | test_business_routes | test_business_routes (sujet inconnu) | — | — | test_business_routes | client_portal_session_and_support | — |
| Croissance client | `crm/customer-growth*` | crm | SRV customer_growth | id. | — | — | T | — | SRV |
| Portail client | `client-portal` | client-portal | T, B | T | — | — | T, B | client_portal_session | test_rec_object / saas_isolation |
| RH : consultants | `consultants` | consultants | SRV consultant_lifecycle | V, X | P | K | n/a | consultant_live_search | SRV |
| RH : recrutement | `recruitment` | recruitment | SRV recruitment_route | test_recruitment | — | — | n/a | recruitment_lifecycle | test_recruitment |
| Appels d'offres | `tenders` | tenders | SRV tender_lifecycle | X | — | — | n/a | tender_pipeline | SRV |
| Exigences d'appels d'offres, texte collé ou PDF avec citation de page (V341) | `tenders/ID/requirements*`, `tenders/requirements/ID` | tenders | test_tender_requirements, test_tender_pdf | test_tender_requirements | — | K (version) | T (matrice des rôles) | tender_requirement_matrix | — |
| Documents chiffrés | `documents` | documents | SRV private_documents | T (liens croisés), X | P | K | T, B | private_document_lifecycle | SRV document_rotation |
| Publication de documents au client | `documents/ID/publication`, `client-portal/documents/ID` | documents, client-portal | test_client_documents | test_client_documents (CV, mauvais destinataire, antivirus, intégrité) | — | test_client_documents (une publication active par version) | T, test_client_documents | client_portal_session | test_client_documents |
| Alertes, notifications | `alerts`, `notifications` | alerts, notifications | SRV business_alerts | SRV scheduled_notifications | — | — | n/a | contract_renewal_alerts | test_notification_automation, test_notification_scope |
| Direction, reporting | `direction*` | direction, rapport | SRV direction_and_backup | test_weekly_report | — | — | n/a | weekly_report_page | test_weekly_report |
| Contenu public servi | fichiers `dist/` | 8 pages publiques | B cms_read (octets et en-têtes) | SRV font_assets_allowlisted | n/a | n/a | B (fichiers non publiés) | public_pages_responsive | SRV |

## Fonctions absentes ou partielles

| Fonction | État réel |
|---|---|
| CMS d'édition | Absent de l'application REC. Le CMS privé des articles fonctionne à part, en local (`scripts/cms-server.mjs`, `docs/CMS_OPERATIONS.md`) : brouillon, revue, approbation, publication locale et retour arrière, sans mise en ligne ; preuves `test-public-cms-operational.mjs` et `test-public-cms-browser.py`. Jamais mis en service. `cms_read` mesure le **contenu servi**, pas une édition. |
| Paramètres | Aucun écran ni route : configuration par variables d'environnement. |
| Paiement en ligne, banque | Absents : encaissements saisis manuellement, sans connecteur. |
| Facture légale | Absente : registre interne de créances ; aucun PDF de facture. |
| Remboursement, suppression de facture ou de paiement | Absents. Les avoirs existent pour les créances de mission, dans la limite du solde dû ; ils sont absents pour les factures SaaS. |
| Signature électronique | Absente : enregistrement d'une preuve de signature. |
| Envoi d'e-mails commerciaux | Absent : message préparé puis ouvert dans la messagerie du commercial. |
| RH : congés, paie | Absents. |
| Méthodes DELETE / PUT | Non implémentées (501), preuve `test_unknown_methods_and_paths`. |
| Client : dépôt de document | Absent du portail. Le téléchargement existe pour les seules versions publiées explicitement (contrats et devis). |

## Écarts connus, non corrigés

- Les devis passés à `ACCEPTE` par le formulaire avant V324 restent utilisables : leur mission ne requiert pas de contrat signé. Depuis V324, seule la décision avec preuve donne ce statut.
- Les limites de débit (connexion, formulaire) portent sur l'adresse du visiteur, lue derrière un seul proxy de confiance (`DSIG_TRUSTED_HOPS`).
- Pas de verrouillage par compte : seules la limite par adresse (10/min) et la limite globale (120/min) freinent les essais.
- L'interface n'a pas été réexécutée localement pour ce lot ; la preuve UI est le job CI `browser-acceptance`.

## Preuve métier sur une instance (`scripts/rec_business_acceptance.py`)

Boucle locale uniquement (`127.0.0.1`, aucune redirection). Secrets par fichier 0600 du propriétaire ou stdin (`-`), jamais en argument,
jamais affichés. Le document n'est **pas signé** et n'autorise rien. Une sonde en échec ou non exécutée donne `false`.
Sans `--write-probes`, `tenant_isolation` et `rbac_negative` restent donc `false`. Avec, la seule donnée métier ajoutée
est un ticket portail dans l'organisation synthétique A (plus sessions et journal d'audit).

1. Création unique des organisations synthétiques (`{"admin_token":"..."}` dans un fichier 0600 ; environ 3 minutes à cause
   de la limite de connexion ; antivirus disponible requis). Les écritures synthétiques figurent ensuite dans les totaux REC.
   En cas d'échec partiel, les éléments `SYNTHETIC ACCEPTANCE ...` déjà créés restent : relancer en crée de nouveaux.

```sh
python3 scripts/rec_business_acceptance.py provision --write-probes --private-input /root/dsig-acceptance/token.json --output /root/dsig-acceptance/scenario.json
```

2. Qualification d'une candidate isolée, avant la porte de mise en production (format distinct, inutilisable comme preuve active).
   L'instance doit avoir été provisionnée de la même façon ; `--origin` vaut l'origine de l'instance.

```sh
python3 scripts/rec_business_acceptance.py run --candidate --write-probes --base-url http://127.0.0.1:PORT --origin http://127.0.0.1:PORT --release-id RELEASE --dist RELEASE_CHECKOUT/dist --private-input scenario.json --output candidate.json
```

3. Preuve liée à la génération active, après activation (`release_id` = cible) ou après retour arrière (`release_id` = source).
   La génération Docker est mesurée avant et après les sondes ; le manifeste doit désigner `release_id`. `--dist` doit être celui de cette release.

```sh
python3 scripts/rec_business_acceptance.py run --write-probes --manifest MANIFEST --transaction-id TX --release-id RELEASE --journal-head HEAD --generation-sha256 GENERATION --dist RELEASE_CHECKOUT/dist --private-input /root/dsig-acceptance/scenario.json --output /root/dsig-acceptance/evidence.json
```

Une exécution consomme 9 des 10 tentatives de connexion autorisées par minute et par adresse : attendre 60 secondes entre deux exécutions.
