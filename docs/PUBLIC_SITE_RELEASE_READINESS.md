# Mise à jour du site public dsig-consulting.com — état et prérequis

## État au 14 décembre 2026

| Point | État |
|---|---|
| Champs juridiques | 15 sur 17 renseignés ; restent `applicable_law` et `supervisory_authority` (avis externe signé) |
| Gate de publication | Bloqué par défaut : 2 champs et 7 approbations liées au commit exact. Dérogation possible du propriétaire, voir ci-dessous |
| Version candidate | Sans formulaire ni blog, 110 pages ; anciennes adresses du blog redirigées |
| Notice de confidentialité | Contrôlée contre l'export par `scripts/test-public-privacy-controls.mjs` |
| Prestataire de messagerie | `node scripts/check-public-mail-provider.mjs` juste avant publication |
| Journaux, HSTS | Purge à 365 jours active ; `max-age=31536000` servi |

### Dérogation du propriétaire (V359)

Le propriétaire peut publier avant l'avis juridique externe, au moyen d'un bloc `legal_waiver` dans
l'enregistrement privé (statut `ACCEPTED_BY_OWNER`, champs concernés, nom, preuve, date) et du statut
`WAIVED_BY_OWNER` pour `legal_privacy_review`. Cette dérogation :
- **n'est pas une validation juridique** : le résultat indique `WAIVED_BY_OWNER_EXTERNAL_ADVICE_PENDING` ;
- couvre uniquement `applicable_law` et `supervisory_authority`, qui restent vides ; les pages continuent
  d'afficher « Mentions incomplètes » ;
- ne dispense d'aucune des 6 autres approbations ni d'aucune obligation légale ;
- ne permet pas le formulaire de contact, toujours refusé à la construction.

Les sections suivantes conservent les mesures du 2 décembre 2026 ; ce tableau prévaut en cas d'écart
(notamment sur les 17 champs, HSTS et le nombre de pages).

## Mesures du 2 décembre 2026

En lecture seule. Aucune publication n'a été faite.

## 1. Écart entre la production et `main`

| Mesure | Production | `main` |
|---|---|---|
| Commit de l'image `dsig-public-vitrine-1` | `e9cfe4a7` (#150, 23 novembre 2026) | `9ae6b6e` et suivants |
| Commits d'écart | — | 1810, dont 596 fusions ; 230 touchent la vitrine |
| URL du sitemap / pages indexables exportées | 96 | 120 |
| `Content-Security-Policy` | **absente** | stricte (`deploy/public/Caddyfile`, ajoutée par `765bad1`) |
| `Permissions-Policy`, `Cross-Origin-Opener-Policy` | **absentes** | présentes |
| `Strict-Transport-Security` (proxy frontal partagé) | `max-age=86400` | inchangé, hors image |

Conséquence : les travaux de vitrine et de CMS fusionnés depuis le 23 novembre (thème, typographie,
navigation, sous-menus, éditoriaux secteurs, offres, expertises et blog, direction, institution,
médias…) ne sont pas visibles du public, et les en-têtes de sécurité du navigateur ne sont pas servis.

## 2. Pourquoi la vitrine n'est pas mise à jour

`scripts/deploy-public.sh` exige un enregistrement d'approbation privé validé par
`scripts/public-release-gate.mjs`. Ce gate est **FAIL par construction** tant que
`legalReadiness()` (`scripts/legal-content.mjs`) n'est pas complet. Champs manquants sur `main` (17) :

| Section | Champs |
|---|---|
| Éditeur | dénomination sociale, forme juridique, capital, RCCM, NIF, siège social, représentant légal, directeur de la publication |
| Hébergeur | raison sociale, adresse, contact |
| Données personnelles | responsable du traitement, prestataire de messagerie, conservation des e-mails, conservation des journaux, cadre juridique applicable, autorité de contrôle |

Chaque valeur exige `confirmed: true`, une référence de document officiel (`source`) et un validateur
humain nommé (`validatedBy`). Aucune valeur n'est déduite ni inventée. Le statut publié aujourd'hui
est « Projet de société en structuration » : si l'immatriculation n'existe pas encore, RCCM et NIF ne
peuvent pas être renseignés, et la mise à jour reste bloquée jusqu'à décision.

## 3. Décisions attendues du responsable

1. Fournir les documents officiels des 17 champs, ou décider d'un autre traitement juridique des
   mentions (revue juridique requise ; le code ne doit pas être affaibli pour contourner le gate).
2. Renseigner les 7 portes de l'enregistrement privé (`deploy/public/release-gate.example.json`) :
   CI du commit exact, contact commercial, revue juridique, revue DNS et proxy, isolation REC, plan
   de rollback, approbation du propriétaire.
3. Proxy frontal partagé : passer `Strict-Transport-Security` à une durée longue (par exemple
   `max-age=31536000`) après vérification que tous les sous-domaines servis restent en HTTPS. Le
   proxy est partagé avec d'autres applications : modification soumise à accord, hors de ce dépôt.

## 4. Publication, une fois débloquée

Image `dsig-public:<sha>` construite par le chemin officiel, puis
`scripts/deploy-public.sh <sha> --activate-public <enregistrement>` : vérifie le gate, la révision et
le contact de l'image, ne touche ni le proxy ni la REC, et revient automatiquement à l'image précédente
si le conteneur n'est pas sain. Contrôles après publication : `node scripts/public-postdeploy-smoke.mjs`
(pages, redirections, en-têtes de sécurité, absence de formulaire), sitemap à 110 URL et
`scripts/monitor-public.py`.
