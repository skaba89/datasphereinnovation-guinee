# Optimisation de la CI

## Mesures avant

Source : API GitHub Actions (lecture seule), huit derniers lots complets (4 push, 4 PR) au 01/12/2026, jusqu'à `1060794e`.

| Mesure | Valeur observée |
|---|---|
| Exécutions de workflow par événement | 37 à 38 |
| Jobs par événement | 41 à 43, dont 35 jobs `cms-*` |
| Travail des 35 jobs `cms-*` | 232 à 281 s au total (médiane 6 s par job, test lui-même inférieur à 1 s) |
| Minutes arrondies par job | 65 à 76, dont 35 pour `cms-*` |
| Attente en file, par job | médiane d'un lot 9 à 278 s ; maximum 391 s |
| Durée totale d'un lot | 756 à 848 s (médianes ci-dessous) |

Médianes par job : `real-docker-transaction` 784,5 s, `docker-smoke` 307 s, `browser-acceptance` 262 s,
`regression (3.12)` 249,5 s, `regression (3.10)` 226,5 s, `pip-audit` 38 s, `public-docker-smoke` 26,5 s.
Le chemin critique est `real-docker-transaction` ; la saturation de la file vient des 35 jobs `cms-*`.

## Changements

- Les 35 workflows `cms-*.yml` deviennent `cms.yml` : un job, une étape par commande. Chaque étape s'exécute même si une
  autre échoue (`!cancelled()`) et tout échec fait échouer le job. 39 invocations deviennent 38 : la seule commande en
  double (`test-public-cms-new-article-export.mjs`) n'est exécutée qu'une fois.
- `test_ci_workflows.py` fige les 38 commandes d'origine, leurs étapes et leur exécution, les noms lus par la gate,
  les cinq jobs de `ci.yml`, et vérifie que chaque `scripts/test-*` et `scripts/test_*` est exécuté sur push.
- `rec_release_gate.py` exige individuellement les neuf étapes de sécurité du SHA exact (présentes une seule fois,
  terminées, réussies), au lieu de neuf workflows ; `cms.yml` devient obligatoire pour `required_ci`.
- `ci.yml` : les tests Node et Pillow s'exécutaient à l'identique (Python 3.12, Node 22) dans les deux jambes de la
  matrice ; ils s'exécutent une seule fois. `fail-fast: false` : un échec 3.10 ne masque plus un échec 3.12.
- Annulation des exécutions dépassées pour les PR uniquement. Sur push, le groupe contient l'identifiant de
  l'exécution : elle n'est ni annulée ni remplacée.
- `set -euo pipefail` par défaut (`ci.yml`, `cms.yml`, `ci-public.yml`, `ci-business.yml`).

## Défaut corrigé

Quatre contrôles négatifs de `public-docker-smoke` (formulaire refusé, mode invalide, page légale dans le sitemap,
code REC dans l'image contact) étaient écrits `! commande`. Bash n'applique pas `errexit` à une commande niée : ils ne
pouvaient pas échouer. Ils sont désormais bloquants.

## Non retenu

- Cache pip : l'installation des dépendances applicatives prend moins de 5 s. Cache Playwright : l'étape (médiane 44 s)
  comprend les paquets système, non couverts par le cache, et n'est pas sur le chemin critique.
- Cache Buildx : `Build local image` prend 9 s ; un cache partagé affaiblirait la provenance de l'image qualifiée.
- La suite Python reste exécutée sur 3.10, 3.12 et dans l'image isolée : trois environnements distincts. Deux tests
  REC réels représentent environ 58 s sur 286 s (mesure locale, 1740 tests, Python 3.12).

## Mesures après

Push `e349f5a4` sur `main`, 01/12/2026 (un seul lot mesuré) : 4 exécutions, 10 jobs, tous réussis ; attente en file 2 à
3 s par job ; job CMS unique 17 s ; durée totale 863 s, toujours fixée par `real-docker-transaction` (860 s). Le gain porte
sur la file et les jobs, pas sur la durée d'un lot isolé.

Les valeurs réelles sont celles des exécutions de la PR qui introduit ce fichier, reportées dans sa description.
Pour les relire :

```bash
gh api "repos/skaba89/datasphereinnovation-guinee/actions/runs?head_sha=<SHA>&per_page=100" \
  --jq '.workflow_runs[] | [.id, .path, .event, .conclusion, .run_started_at, .updated_at] | @tsv'
gh api "repos/skaba89/datasphereinnovation-guinee/actions/runs/<ID>/jobs" \
  --jq '.jobs[] | [.name, .conclusion, .created_at, .started_at, .completed_at] | @tsv'
```
