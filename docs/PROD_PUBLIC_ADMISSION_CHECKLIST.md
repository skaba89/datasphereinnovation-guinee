# DSIG — Admission progressive de la vitrine publique

Statut : procédure de préparation, aucun PASS ni déploiement accordé. La vitrine est indépendante du CRM/ERP. Conserver Caddy, REC, les autres applications et leurs volumes inchangés.

## Conditions de publication

Le mécanisme `scripts/public-release-gate.mjs` exige une identité juridique complète, une révision exacte, le domaine dsig-consulting.com et le contact commercial approuvé, ainsi que les sept contrôles ci-dessous. Le dossier privé doit contenir `sha`, `domain`, `email` et `gates`. Chaque contrôle ne devient PASS qu'après revue humaine de ses preuves, avec `status`, `reviewer`, `evidence`. Ne jamais substituer une déclaration à une preuve. Ne pas modifier le gate pour faciliter une publication.

| Contrôle | Preuve attendue |
|---|---|
| ci_exact_sha | Exécutions CI complètes réussies sur le SHA à publier |
| commercial_contact | Contact approuvé, correspondance avec le label de l'image |
| legal_privacy_review | 17 champs confirmés avec sources officielles et relecteur ; pas de formulation inventée |
| dns_proxy_review | DNS, certificat et routes du proxy existant vérifiés |
| rec_isolation | REC restreinte et contrôles internes réussis |
| rollback_plan | Image précédente identifiée, disponible, retour arrière qualifié |
| owner_approval | Autorisation de publication de la révision finale par le responsable |

## Exécution

1. Utiliser un checkout propre du SHA approuvé et une image publique qualifiée portant les labels de révision et de contact attendus. Conserver les preuves d'intégrité et de revue graphique. Toute modification juridique implique un nouveau SHA et une nouvelle qualification publique.
2. Constituer le dossier privé hors dépôt, permissions 0600. Aucune clé ni donnée confidentielle dans le dépôt. Exécuter le gate officiel sur ce dossier ; un résultat FAIL interdit la publication.
3. Après admission explicite, utiliser `scripts/deploy-public.sh SHA --activate-public PRIVATE_RECORD.json` depuis le checkout approuvé. Ne pas lancer une commande Compose alternative pour éluder le gate.
4. Vérifier HTTPS et certificat, accueil FR/EN, /healthz, /sitemap.xml, pages légales, navigation, contact commercial et absence du Blog si le candidat l'exclut. Comparer les identités des services REC et proxy avant/après. Enregistrer les résultats.
5. En cas d'échec, arrêter la promotion et appliquer le plan de retour arrière approuvé. Le script officiel tente un rollback en cas d'échec de démarrage ; les échecs de vérification HTTPS après démarrage nécessitent aussi une décision de rollback tracée.

## Réserves

L'accord de principe de la direction ne vaut pas preuve de validation des deux champs juridiques encore ouverts ni admission d'une image future. Les preuves historiques doivent être revues pour leur périmètre et leur fraîcheur. Une qualification réseau isolée ne constitue pas une migration du réseau actif. Le présent document n'autorise ni publication, ni activation REC, ni rotation de clé.
