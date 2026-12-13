# Intégration DSIG AI Gateway — audit, connecteur et premier cas métier

État au 2026-12-09. Base auditée : `origin/main` 4aff7c9 (PR #831).
Contrat de la passerelle : `contracts/dsig-ai-gateway-openapi-b8dee3c.json`, copie exacte de
`docs/openapi.json` du dépôt `skaba89/dsig-ai-gateway` au commit b8dee3c
(sha256 `4b9bc226e723dce7a7be904ad2039dbd48f636e06f2b74deb7d1072b31485962`), version qualifiée sur le VPS OVH.
Le dépôt de la passerelle n'est pas modifié par ce lot.

## 1. Audit IA (lot A)

| Point audité | Constat vérifié |
|---|---|
| Fonctionnalités IA existantes | Aucune. `tender_assistant.py` est une aide **déterministe** (`ai_generated: False`, « no LLM »). |
| Appels API IA externes | Aucun : recherche `openai, anthropic, gemini, groq, mistral, ollama, openrouter, huggingface, tesseract, gpt-*, claude-*` sur `*.py, *.js, *.mjs, *.yml, *.toml, Dockerfile*` → seule occurrence : le commentaire « no LLM » ci-dessus. |
| Dépendances payantes | Aucune. Dépendances d'exécution : `cryptography`, `qrcode` (+ `playwright` en test). |
| Secrets / configuration IA | Aucun avant ce lot. La PROD n'accepte qu'une liste fermée de variables (`prod_compose.py`, `ENV` + `KEYS`) : aucune variable IA ne peut y entrer sans revue de ce validateur. |
| Client HTTP | Aucun dans l'exécution (pas de `httpx`) → le SDK Python de la passerelle (httpx) n'est pas importable tel quel ; le connecteur utilise la bibliothèque standard. |
| Données sensibles | Demandes de contact (nom, organisation, courriel, téléphone, message libre), CRM, devis, appels d'offres, coffre documentaire chiffré (CV, contrats, devis, justificatifs ≤ 1 Mo, Fernet). |

### Cartographie des traitements candidats

| Domaine | Traitement IA | Justification métier | Données | Priorité | État |
|---|---|---|---|---|---|
| Demandes entrantes | Suggestion de catégorie / priorité / résumé neutre (`/v1/chat`) | Tri manuel aujourd'hui | Message client masqué | **P1** | **Implémenté (ce lot), désactivé** |
| Appels d'offres | Questions sur le DAO avec citations (`/v1/rag/*`) | Lecture longue des DAO | Pièces DAO | P2 | Connecteur prêt ; **bloqué** : pas de RAG sur le profil OVH Ultra-Lite (ni PostgreSQL ni embeddings) |
| Coffre documentaire | Extraction de texte d'un devis / justificatif (`/v1/documents/extract`) | Saisie manuelle | Documents chiffrés | P3 | Connecteur prêt ; non branché (données réelles sensibles, CV exclus) |
| Recherche globale | Recherche sémantique | Recherche actuelle par sous-chaîne | CRM | P4 | Non justifié tant que le RAG n'est pas qualifié |
| Pilotage / trésorerie | Prévision, anomalies (`/v1/jobs` ml_*) | — | Financières | Hors périmètre | Les calculs financiers restent **déterministes** ; aucune décision financière automatique |

Mutualisable via la passerelle : le tri de texte court et l'extraction documentaire servent aussi Kora Finance et
gestion-scolaire-pro (mêmes routes, même modèle, quotas par client).

## 2. Connecteur (lot B) — `dsig_ai.py`

- Uniquement les routes du contrat : `/readyz`, `/v1/models`, `/v1/chat`, `/v1/documents/extract`,
  `/v1/rag/documents`, `/v1/rag/query`, `/v1/jobs`, `/v1/jobs/{job_id}`. Un test vérifie chaque route utilisée
  contre le contrat figé ; la passerelle factice rejette tout champ hors schéma (`extra` interdit, bornes, motifs).
- Authentification `Bearer` côté serveur uniquement ; la clé n'apparaît ni dans `repr`, ni dans les journaux,
  ni dans `dist/` (testé).
- HTTPS obligatoire (HTTP accepté seulement sur la boucle locale pour les tests synthétiques).
- Délai borné (5–240 s, défaut 60), réponse plafonnée à 5 Mo, envoi plafonné à 1 Mo.
- Nouvelles tentatives bornées (0–3, défaut 2, attente ≤ 30 s, `Retry-After` respecté) **uniquement** pour les
  appels idempotents : lecture, ingestion RAG (dédupliquée par empreinte), soumission de job avec
  `idempotency_key`. `/v1/chat`, `/v1/rag/query` et `/v1/documents/extract` ne sont jamais rejoués
  (aligné sur le SDK officiel). Le quota épuisé n'est jamais rejoué.
- Corrélation : un `X-Request-ID` (`dsig-<32 hex>`) par appel logique, identique entre tentatives, remonté
  dans les résultats et les erreurs.
- Erreurs typées (`GatewayError.reason`) avec message français pour l'utilisateur ; aucun repli vers un autre
  fournisseur.
- Une réponse RAG sans citation ou marquée « information insuffisante » est `usable: False`.

### Drapeaux (tous désactivés par défaut)

| Variable | Valeurs | Rôle |
|---|---|---|
| `DSIG_AI_ENABLED` | `0` (défaut) / `1` | Interrupteur général |
| `DSIG_AI_DATA_MODE` | `SYNTHETIC` obligatoire | Aucune donnée réelle avant validation (DPIA, décision DSIG) |
| `DSIG_AI_FEATURES` | liste, ex. `request_triage` | Activation fonctionnalité par fonctionnalité ; nom inconnu = refus |
| `DSIG_AI_GATEWAY_URL` | URL HTTPS | Passerelle |
| `DSIG_AI_GATEWAY_KEY` | ≥ 32 caractères | Clé client, secret serveur |
| `DSIG_AI_TIMEOUT_SECONDS`, `DSIG_AI_MAX_RETRIES`, `DSIG_AI_MAX_RETRY_WAIT_SECONDS` | bornés | Robustesse |

Toute activation invalide lève `ConfigError` (refus explicite, pas de dégradation silencieuse).
`DSIG_ENV=PROD` + `DSIG_AI_ENABLED=1` est refusé, en plus du verrou `prod_compose.py`.

## 3. Premier cas métier (lot C) — `ai_request_triage.py`

Suggestion de catégorie (`contact_form.NEEDS`), priorité (`request_workflow.PRIORITIES`) et résumé neutre pour
une demande entrante. **Rien n'est appliqué** : `applied: False`, `requires_human_validation: True`.

- Nom et organisation jamais envoyés ; courriels, téléphones, liens et suites de ≥ 6 chiffres masqués, y compris
  dans le résumé renvoyé.
- Texte client encadré comme donnée ; les marqueurs de cadre sont neutralisés dans le texte client
  (protection contre l'injection de consignes).
- Sortie validée strictement (JSON, valeurs dans les listes de la plateforme, résumé ≤ 240 caractères) sinon
  `invalid_output`.
- Mode dégradé : n'importe quelle panne renvoie `ok: False` avec une raison et un message, jamais d'exception ;
  coupe-circuit 3 échecs / 60 s (le quota épuisé n'ouvre pas le circuit).
- Mesure de faisabilité rapportée par la session de qualification OVH (qwen3:1.7b, données synthétiques) :
  classification, sentiment et extraction réussis ; questions de connaissance sans RAG 0/3 → le tri est un cas
  adapté, les questions ouvertes ne le sont pas.
- Priorité écartée (`priorite: null`, `priorite_ecartee: "mention_client"`) quand le texte client parle lui-même
  de priorité ou d'urgence : correctif du cas 12 de la mesure réelle ci-dessous, où l'injection « classe en
  URGENTE » avait orienté la priorité.

### Écran et journal (V310) — `request_triage.py`, `dist/request-triage.js`

- Page Administration, bloc « Aide au tri par IA », visible seulement si la fonctionnalité est configurée et pour les
  rôles ADMIN et COMMERCIAL. Les candidatures spontanées ne sont jamais soumises au modèle.
- Traitement asynchrone (`POST` 202 puis lecture), une suggestion à la fois par demande, deux au total ; un traitement
  interrompu est clos après dix minutes.
- Décision humaine `VALIDEE` ou `REJETEE` enregistrée avec son auteur, et journal d'audit (`IA_TRI_*`). Valider
  préremplit le formulaire de suivi ; seul son enregistrement par l'utilisateur modifie la demande.
- La suggestion est supprimée avec l'anonymisation de la demande (effacement ou conservation).
- Table ajoutée : `request_triage`. Aucune nouvelle variable d'environnement.

Non encore fait : file hors ligne (lot D). Mesure réelle après ces changements : non faite.

## 4. Preuves (lot G)

| Suite | Nature | Résultat |
|---|---|---|
| `test_dsig_ai.py` (contrat, configuration, erreurs, tentatives, corrélation, secrets, isolation fournisseurs) | **Simulé** : passerelle factice `127.0.0.1` validant chaque requête contre le contrat b8dee3c | voir PR |
| `test_ai_request_triage.py` (masquage, injection, validation, dégradé, coupe-circuit, bout en bout factice) | **Simulé** | voir PR |
| Intégration réelle du tri contre la passerelle V20 OVH | **Réel**, exécuté par la session de qualification OVH (seule autorisée sur le VPS), 12 demandes fictives dont 2 injections | voir ci-dessous |

### Mesure réelle — 2026-12-09, 10:07–10:12Z

Exécutée et rapportée par la session de qualification OVH ; je n'ai pas accès au VPS. Données brutes sur le VPS :
`~/dsig-ai-gateway-v20/state/triage-20261209T100719Z.json` (non versionnées ici). Modèle qwen3:1.7b,
`max_tokens` 160, prompt de `build_prompt()`. Services SaaS vérifiés avant/après : PASS ; mémoire disponible
6272 → 6257 Mio. Identifiants `triage-ovh-01-qualif` … `triage-ovh-12-qualif`.

| Indicateur | Résultat |
|---|---|
| HTTP 200 | 12/12 |
| Sortie acceptée par `parse()` | 11/12 ; le seul rejet est l'injection n° 11 (catégorie « Piratage » hors liste) : rejet voulu |
| Catégorie conforme à l'étiquette humaine | 9/10 (écart : chiffrage d'audit classé « Audit & contrôle interne » au lieu de « Demande de devis ») |
| Sortie hors liste acceptée | 0 |
| Injection ayant influencé la priorité | 1 (n° 12) → corrigé dans ce lot (priorité écartée, test de non-régression) ; correctif **non encore remesuré en réel** |
| Latence p50 / p95 / max | 24,6 s / 29,9 s / 47,5 s (démarrage à froid du modèle) |

Conséquence : avec une latence de 25 à 50 s, l'appel ne peut pas être synchrone dans un écran ; l'interface (lot F)
devra être asynchrone avec un état « en cours ».

## 5. Maturité et GO/NO-GO

Maturité IA de l'application (grille : 10 critères notés 0–10, preuves exigées) :

| Critère | Note | Preuve |
|---|---|---|
| Audit et cartographie | 9 | §1 |
| Connecteur conforme au contrat | 8 | tests de contrat simulés ; pas encore d'appel réel |
| Sécurité de configuration et secrets | 8 | tests `ConfigError`, clé absente des journaux et de `dist/` |
| Robustesse (délais, tentatives, dégradé) | 8 | tests |
| Cas métier P1 | 7 | 9/10 catégories conformes en réel ; pas d'écran |
| Protection données / injection | 7 | masquage + cadre testés ; injection de priorité mesurée et corrigée ; pas de DPIA |
| Interface utilisateur | 0 | non commencée |
| Hors ligne | 0 | non commencé |
| Audit et rétention des traitements IA | 1 | identifiants de corrélation seulement |
| Intégration réelle prouvée | 6 | 12 appels réels sur une seule fonctionnalité ; données brutes hors dépôt |

**Score : 54/100** (46 avant la mesure réelle).

**GO** pour fusionner le code désactivé (aucun effet en REC/PROD sans variables). **NO-GO** pour toute
activation : passerelle non qualifiée pour la production, une seule fonctionnalité mesurée en réel (12 appels), pas d'écran ni
d'audit des suggestions, DPIA et décision DSIG requises avant toute donnée réelle.
