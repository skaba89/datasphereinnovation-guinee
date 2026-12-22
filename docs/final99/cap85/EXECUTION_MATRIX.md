# CAP 85 — Registre d'exécution V383–V402

Mis à jour à chaque PR. Statuts : TODO, EN_COURS, IMPLEMENTED, TESTED_LOCAL, CI_PASS, REC_VERIFIED, PROD_VERIFIED, BLOCKED, NO_GO,
NOT_APPLICABLE. Responsable d'intégration des fichiers partagés (catalogue, CMS, design system, `build-public-site.mjs`) :
un seul agent à la fois, déclaré ici.

| Id | Objectif | Responsable | Branche / worktree | Fichiers réservés | Dépend de | Statut au 19/12 | Preuves / PR | Blocage humain |
|---|---|---|---|---|---|---|---|---|
| V383 | Audit non destructif du VPS | Claude Code | `docs/final99-cap85-g0` / `dsig-wt/cap85` | `docs/final99/cap85/VPS_AUDIT_REDACTED.md` | — | EN_COURS | relevés privés + synthèse publique | — |
| V384 | Finalisation rotation REC, alerte de rotation inachevée, rebasage de la sonde de dérive | Claude Code + opérateur | `fix/final99-v384-*` | `rec_key_rotation*.py`, sondes REC | — | IMPLEMENTED (rotation close 18/12, #939) ; sonde à rebaser | #938, #939 | accord pour modifier la sonde sur le serveur |
| V385 | Restauration réelle B2 | opérateur + Claude | — | — | — | REC_VERIFIED (18/12, RPO 3 s, RTO 4 s) | preuve privée `evidence-…161651Z.json` | — |
| V386 | Release gate du candidat `d14a05e` | opérateur | — | — | V385 | BLOCKED | admission `QUALIFIED_INACTIVE` | étapes 8–9 : attestation clés privées + 2 signatures |
| V387 | Supervision et observation 72 h | Claude + opérateur | `feat/final99-v387-*` | `REC_SUPERVISION.md`, sondes | V386 | TODO | — | démarre après GO |
| V388 | Qualification réelle Resend | Claude | — | `contact_service.py` | — | PROD_VERIFIED (19/12 alerte, 21/12 accusé visiteur, reçus par le propriétaire) | #943 | — |
| V389 | Formulaire de contact | Claude | — | `scripts/build-public-site.mjs` (bloc contact) | — | PROD_VERIFIED (21/12, 9f048ac) | #940, #943 | — |
| V390 | Parcours contact → CRM | Claude | `feat/final99-v390-langue-crm` / `dsig-wt/cap85` | `contact_import.py`, `server.py` (colonne `language`), tests | V388, V389 | TESTED_LOCAL (22/12, images réelles isolées) | `V390_CONTACT_CRM.md` | transfert réel après activation REC |
| V391 | Dossier MineFleet 360 (22/12) | Claude | dossier privé | aucun fichier de la démo | — | TODO | — | approbation nominative |
| V392 | Dossier Gestion Scolaire (26/12) | Claude | dossier privé | aucun fichier de la démo | — | TODO | — | approbation nominative |
| V393 | Dossier Kora Finance | Claude | dossier privé | — | — | TODO | — | approbation nominative |
| V394 | Dossier MakitiPlus | Claude | dossier privé | aucun changement du dépôt pilote | — | TODO | — | approbation nominative |
| V395 | Catalogue digital premium V2 | à désigner | `feat/final99-v395-*` | `scripts/public-collection.mjs`, styles | décision photo d'accueil | BLOCKED | — | choix photo d'accueil (#936 contre #937) |
| V396 | Catalogue PDF | à désigner | `feat/final99-v396-*` | générateur PDF | V395 | TODO | — | — |
| V397 | Qualification CMS | Claude | `test/final99-v397-*` | tests CMS | — | TODO | — | — |
| V398 | Qualification CRM/ERP/portail | Claude | `test/final99-v398-*` | tests E2E | — | TODO | — | — |
| V399 | Intégration DSIG AI Gateway | Claude | `feat/final99-v399-*` | connecteur sous drapeau désactivé | instance Gateway autorisée | TODO | — | — |
| V400 | Performance, sécurité, non-régression | Claude | `test/final99-v400-*` | rapports | — | TODO | — | environnement de charge isolé |
| V401 | Juridique et gouvernance | Claude (dossier) | `docs/final99-v401-*` | `docs/LEGAL_*` | — | TODO | — | 2 champs juridiques à valider |
| V402 | Audit final CAP 85 | Claude | — | `MATURITY_SCORE.md`, `GO_NO_GO.md` | tous | TODO | — | — |
