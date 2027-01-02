# Business Suite 360 P03 — Revue de l'architecture PROD verrouillée

Le code courant refuse PROD avant les opérations applicatives; le Compose
`compose.prod.yaml` ajoute son verrou indépendant, son volume et son réseau.
Les validateurs `prod_compose`, `prod_config`, `prod_review`, `prod_startup` et la
release gate REC existent déjà : ne pas les remplacer, ni retirer leurs refus.
L'architecture cible garde un projet, des secrets, un volume, une origine HTTPS,
un port réservé et une supervision séparés. Pas d'activation.

`business_prod_review.py` est une façade **hors ligne** ciblée sur la preuve de
forme du préfixe de `server.py:main` (AST, identité SHA-256) et les deux
validateurs de topologie et configuration existants. Un changement de préfixe
impose une revue explicite. Aucun démarrage, Docker, connexion, migration ni
écriture de données; les rapports ne dévoilent ni secrets ni paramètres privés.
La vérification statique ne prouve pas l'absence d'effets de bord dans les imports
ou l'intégralité des chemins d'exécution: la suite `test_prod_lock` sur le vrai
checkout reste nécessaire. La forme AST ne prouve pas le comportement runtime.

Entrée JSON privée via stdin: `expected_server_sha256` (établi indépendamment
depuis le commit revu), `expected_image` (référence immuable validée),
`expected_port` (port choisi après inventaire), `compose` (JSON résolu),
`rec`, `candidate` (environnements de référence). Ne jamais publier ce JSON,
ni les environnements, ni les logs bruts. Exécuter sur un poste de confiance
avec permissions privées, après vérification de la provenance du checkout:

    python3 business_prod_review.py < /chemin/prive/review.json

La sortie PASS signifie seulement cohérence des entrées hors ligne et forme
du verrou; **production_authorized=false**. Ce contrôle ne remplace ni
l'ancrage/signature G01–G10, ni l'anti-rejeu, ni la qualification réelle de
l'image, du proxy, du premier démarrage, de ClamAV et des restaurations.
REC, vitrine et services partagés inchangés.

Tests: `python3 -m unittest -v test_business_prod_review test_prod_compose test_prod_config`.
Données fictives, aucune exécution du serveur PROD. Une preuve réelle de
séparation des secrets et des ressources reste une action privée distincte.
**NO-GO PROD**, aucun déploiement.

## Point du 2 janvier 2027

Les tests du lot, `test_prod_compose`, `test_prod_config` et `test_prod_lock`
ont été rejoués ensemble sur l'assemblage local des huit lots : verrou inchangé,
démarrage PROD toujours refusé. Aucune revue d'une configuration réelle n'a été faite.
