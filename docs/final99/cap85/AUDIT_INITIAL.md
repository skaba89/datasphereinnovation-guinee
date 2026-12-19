# CAP 85 — Audit initial G0 (19 décembre 2026)

Document public, expurgé : aucun secret, aucun détail exploitable. Les relevés bruts du serveur restent dans le dossier privé
d'exploitation.

## 1. Baseline vérifiée

| Élément | Constat au 19/12/2026 07:10 UTC | Source |
|---|---|---|
| `main` | `eda9dac` (V382, #939) | `git rev-parse origin/main` |
| Workflows sur `eda9dac` | DSIG CI, Dependency audit, CMS qualification, REC transaction qualification : succès | GitHub Actions |
| PR ouvertes | **1** : #940 (confirmation du formulaire sans identifiant interne) — la baseline « 0 PR » est dépassée | `gh pr list` |
| Numérotation | #940 porte le libellé V383 mais relève du chantier formulaire : elle est rattachée à **V389** ; la numérotation V383–V402 du programme est conservée | ce document |
| Vitrine en production | image construite depuis `d77236e` (17/12) ; `main` contient depuis #937 | conteneur public, page servie |
| REC active | release `a30df6c5` ; candidat `d14a05e` admis `QUALIFIED_INACTIVE` (18/12) | registre REC |
| Autorités REC | génération 3 installée (17/12), génération 2 révoquée | `rec_authority_provision status` |
| Clé de sauvegarde REC | rotation activée, close (`COMMITTED`) et archivée le 18/12 | `rec_key_rotation_cli status` |
| Restauration hors site | archive B2 du 18/12 16:16 UTC retéléchargée et restaurée sur l'image active et sur le candidat : `PASS`, RPO 3 s, RTO 4 s | `qualify-rec-restore` |
| Release gate REC | **non évalué** : étape 9 (signatures humaines) à faire, preuves de l'étape 8 à régénérer (fenêtre d'une heure expirée) | guide opérateur privé |
| Catalogue | 11 produits, 0 fiche approuvée ; scores : MineFleet 58, Kora 50, GSP 42, MakitiPlus 42, CodeRoute 33, autres 8 | `scripts/portfolio-governance.mjs` |
| Certificat HTTPS du site | valide jusqu'au 21/02/2027 | `openssl s_client` |

## 2. Écarts et conflits relevés

1. **Photo d'accueil.** Le propriétaire a demandé le 17/12 une photo « entretien » (#936, déployée). La PR #937 d'un autre agent,
   fusionnée le même jour, remet `heroPhoto='palais'`. Tout déploiement de `main` ramènerait l'ancienne photo : **décision du
   propriétaire requise avant le prochain déploiement de la vitrine.**
2. **Formulaire public.** Le programme indique « formulaire interdit tant que les contrôles juridiques ne sont pas satisfaits » ;
   il est en ligne depuis le 15/12 sur décision écrite du propriétaire (dérogation interne, `--owner-legal-waiver`). Les deux
   champs juridiques non validés restent ouverts (voir V402).
3. **Référence de demande.** Le programme demande une « confirmation avec référence unique » ; le propriétaire a demandé le 19/12
   de ne pas afficher l'identifiant. Règle retenue : la référence unique existe côté serveur et dans la notification interne,
   elle n'est pas affichée au visiteur (#940).
4. **Envoi Resend réel** : exige l'accord explicite du propriétaire (la règle en vigueur interdit tout envoi réel lors des tests).
5. **Supervision REC** : une sonde de dérive garde l'empreinte de configuration d'avant la rotation de clé du 17/12 et signale
   donc un écart attendu. Rebasage à faire par l'opérateur (V384).

## 3. Matrice initiale par fonctionnalité

GREEN = qualifiée avec preuve datée ; ORANGE = partielle ; RED = bloquante ; GRAY = non vérifiée.

| Domaine | État | Justification courte |
|---|---|---|
| Vitrine publique (pages, SEO, contact par e-mail) | GREEN | production `d77236e`, contrôles post-déploiement du 17/12 |
| Formulaire public → service de contact | ORANGE | en ligne et testé en isolement ; parcours réel jusqu'au CRM non rejoué depuis le 15/12 |
| Notifications Resend | ORANGE | configuration présente ; aucun envoi réel qualifié dans cette campagne |
| REC : autorités et clés | GREEN | génération 3 et rotation de clé closes, 18/12 |
| REC : sauvegarde locale et B2 | GREEN | sauvegarde quotidienne + restauration indépendante, 18/12 |
| REC : release gate du candidat | ORANGE | admission faite, évaluation 18/18 à produire |
| Supervision REC | ORANGE | une sonde à rebaser après rotation (alerte attendue) |
| Observation 72 h | GRAY | ne peut commencer qu'après GO du candidat |
| CRM / ERP / portail (application privée) | ORANGE | 53 parcours E2E en CI ; pas de requalification sur l'environnement déployé dans cette campagne |
| CMS | ORANGE | workflow « CMS qualification » vert ; pas de revue des rôles en environnement déployé |
| Catalogue web et PDF | ORANGE | générateurs testés ; 0 fiche approuvée |
| IA (DSIG AI Gateway) | GRAY | intégration non qualifiée contre une instance réelle |
| Performance | RED | instabilités documentées dès 25 utilisateurs sur un produit du portefeuille ; aucune mesure de charge isolée récente pour l'application principale |
| Conformité juridique | ORANGE | 15/17 champs ; `applicable_law` et `supervisory_authority` à faire valider |

## 4. Contraintes d'exécution

- Serveur partagé (6 vCPU, 11 Gio) : pas de tests de charge sur l'hôte, pas de nettoyage global Docker, aucune action sur les
  applications voisines.
- Versions gelées : démonstration MineFleet (22/12), démonstration GSP (26/12), pilote MakitiPlus : dossiers uniquement.
- Toute signature, approbation de fiche, valeur juridique ou envoi réel relève d'une personne habilitée.
