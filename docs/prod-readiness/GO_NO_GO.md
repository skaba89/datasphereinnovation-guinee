# GO / NO GO par phase — 12 décembre 2026

| Phase | Décision | Ce qui bloque |
|---|---|---|
| D1 Vitrine publique | **NO_GO, techniquement prête** | verrou juridique, approbations |
| D2 Acquisition | **NO_GO** | verrou juridique, aucune fiche produit approuvée, parcours réel non qualifié |
| D3 Production interne | **NO_GO** | pas de mode PROD dans l'application, REC non qualifiée, gate 11/18 |
| D4 Production clients | **NO_GO** | D3, support et documents client incomplets, Kora et IA non raccordés |

Un GO REC ne vaudra jamais autorisation PROD.

## D1 — Vitrine publique

| Condition | État |
|---|---|
| CI verte sur le commit exact | PASS (`f592bdc`) |
| Image qualifiée, tests de fumée, pages et liens | PASS en isolement |
| Charge | PASS jusqu'à 250 utilisateurs |
| Retour arrière | PASS en isolement, image en service disponible sur l'hôte |
| Formulaire désactivé, routes privées absentes | PASS |
| Informations légales | **BLOCKED** : 2 champs sur 17 |
| Approbations nominatives (7 portes) | **MISSING** |

`public-release-gate.mjs` refuse toute publication de la vitrine, même sans formulaire, tant que les 17 champs ne sont pas validés. La campagne prévoit au contraire une vitrine sans formulaire si ce verrou subsiste. Le code n'a pas été modifié : l'arbitrage appartient au responsable.

## Décisions attendues

1. **Juridique.** Faire valider par un juriste `applicable_law` et `supervisory_authority` (valeur, document source, validateur) ; ou décider par écrit, après avis juridique, que la vitrine peut paraître sans formulaire avec ces deux mentions affichées « non publié ».
2. **Exploitation REC.** Arbitrer les écarts décrits dans le dossier remis hors dépôt.
3. **Clé de sauvegarde.** Générer la nouvelle clé hors VPS, au coffre, et choisir une fenêtre (`docs/BACKUP_KEY_ROTATION.md`).
4. **PR.** Relire et fusionner, puis figer un commit candidat.

## Ordre proposé après décisions

1. Fusions, puis gel du candidat et CI complète.
2. D1 : image du commit gelé, 7 portes, publication, contrôles.
3. REC : supervision rétablie, transaction précédente archivée, rotation de clé, sauvegarde et restauration réelles, recette signée, gate 18/18, activation, 72 h d'observation.
4. D3 et D4 : dossier PROD distinct.

## Commandes de publication D1 (humaines, après GO)

À exécuter par l'opérateur, depuis un checkout propre du commit approuvé. `SHA` : 40 caractères. `APPROBATION.json` : fichier privé hors dépôt, sur le modèle `deploy/public/release-gate.example.json`.

```bash
set -euo pipefail
test "$(git rev-parse HEAD)" = "$SHA" && test -z "$(git status --porcelain)"
docker inspect -f '{{.Image}}' dsig-public-vitrine-1            # noter : image de retour
docker build --pull --no-cache -f Dockerfile.public \
  --label org.opencontainers.image.revision="$SHA" \
  --build-arg DSIG_PUBLIC_EMAIL=contact@dsig-consulting.com -t "dsig-public:$SHA" .
node scripts/public-release-gate.mjs "$SHA" APPROBATION.json     # doit afficher PASS
bash scripts/deploy-public.sh "$SHA" --activate-public APPROBATION.json
curl -fsSI https://dsig-consulting.com/ | grep -i content-security-policy
curl -fsS https://dsig-consulting.com/sitemap.xml | grep -c '<loc>'
```

Retour arrière, avec l'identifiant noté plus haut :

```bash
docker tag IMAGE_NOTEE dsig-public:retour
DSIG_PUBLIC_IMAGE=dsig-public:retour docker compose -p dsig-public -f compose.public.yaml \
  up -d --no-deps --no-build --pull never --wait vitrine
```
