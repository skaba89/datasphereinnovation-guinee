# Business Suite 360 P04 — DNS, TLS et Caddy, préparation uniquement

NO-GO publication : aucune modification DNS, de certificats, de Caddy ni
du proxy partagé. Le futur nom est celui déjà proposé dans `compose.prod.yaml`.
Le verrou PROD reste absolu. La vitrine, REC et les autres applications sont hors
périmètre. Ne pas ajouter de reverse_proxy, publier de port ou recharger Caddy.

## Candidat de revue indépendant

`deploy/prod-review/Caddyfile.offline` est une configuration **de laboratoire**
autonome sur un nom réservé `.invalid`, loopback, HTTP local et réponse 503.
Pas de route applicative, certificat ni upstream. Ne jamais l'importer dans
le proxy actif. Le vérificateur de forme exact fonctionne hors ligne:

    python3 business_edge_review.py

PASS = fichier conforme au modèle inerte. Ce n'est pas une analyse Caddy,
ni `caddy adapt`, ni un essai d'exécution. La qualification ultérieure devra
utiliser une image Caddy vérifiée déjà disponible, en isolation sans réseau,
sans montage du proxy et sans aucun port hôte publié. Le modèle de routage
effectif et sa politique d'accès ne seront préparés qu'après une autorisation
distincte, avec revue de l'origine HTTPS et des contrôles d'authentification.

## Observation réseau facultative, sans changement

Après accord de l'opérateur, fournir hors Git la liste **indépendamment
approuvée** des adresses publiques attendues (JSON
`{"expected_public_addresses":["ADRESSE_APPROUVEE"]}`, remplacer l'indication).
Le script ne lit aucun secret et ne produit pas de détails d'infrastructure:

    python3 business_edge_review.py --observe < /chemin/prive/expected.json

Cette action fait seulement une résolution DNS locale du nom prévu et une
poignée de main TLS avec SNI exact sur chaque IP approuvée, sans HTTP,
certificat émis ou accès proxy. Elle ne s'exécute jamais par défaut.
Si le DNS est absent ou diverge, aucune connexion TLS. La chaîne TLS et le
nom sont vérifiés par le trust store du poste. La résolution locale ne prouve
ni l'autorité DNS ni la propagation globale; la communication peut laisser
des traces côté résolveur/serveur. Le rapport est un instantané, pas une
autorisation, et ne démontre ni l'absence de route, ni le routage, ni la santé
du métier. L'absence DNS peut être correcte tant que PROD est verrouillé.

## Portes ultérieures

- Vérifier le propriétaire DNS, la configuration et le plan de retour arrière.
- Confirmer l'isolation du proxy et les ressources privées par inventaire
  approuvé hors dépôt, sans reprendre les valeurs d'autres environnements.
- Qualifier Caddy et TLS en laboratoire; vérifier les politiques de cookies,
  origine, MFA et limites, sans divulguer les données réelles.
- Revoir le candidat de routage, les preuves, la propagation et les tests
  post-déploiement avant autorisation humaine. Ne jamais effectuer ces actions
  par ce script.

Tests: `python3 -m unittest -v test_business_edge_review`. Les réponses DNS/TLS
sont injectées pour éprouver les refus; ni Caddy, ni une observation réseau
réelle ne sont exécutés ici. `production_authorized=false` en toute circonstance.
