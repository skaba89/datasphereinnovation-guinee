// Portfolio governance (V371): verified state of every product, read by the dashboard and the tests.
// Generated from the private qualification of 15 Dec 2026; security details stay private (public repository).
// Statuses: rempli, partiel, manquant. Score = (rempli + 0.5 × partiel) / 6. Nothing here approves a product.
export const portfolioGovernance=[
 {
  "ordre": 1,
  "produit": "MineFleet 360",
  "slug": "minefleet-360",
  "depot": "minefleet360",
  "statut": "non vérifié",
  "criteres": {
   "disponibilite": "rempli",
   "fonctionnelle": "partiel",
   "technique": "partiel",
   "securite": "partiel",
   "captures": "rempli",
   "statut_commercial": "manquant"
  },
  "constats": {
   "disponibilite": "Instance joignable le 2026-12-15 : minefleet.51-75-248-4.sslip.io répond 200, certificat TLS valide (39 j restants). Page de connexion par espace de travail.",
   "fonctionnelle": "Répétition consignée le 2026-12-14 sur une instance de démonstration aux données fictives : 12 parcours et 8 scénarios déroulés ; vérification de l'instance 41/41 le 2026-12-16. Confirmation métier par la direction attendue.",
   "technique": "CI 7/8 sur 6c5ba834 (aucun échec) ; HSTS et CSP présents.",
   "securite": "Contrôles automatisés en place (analyse statique en CI, recherche de secrets, tests d'isolation des espaces de travail, audit des dépendances le 2026-12-16). Revue de sécurité indépendante non réalisée.",
   "captures": "38 écrans réels capturés le 16/12 avec un compte en lecture seule de la société de démonstration : pages remplies de données fictives, bandeau « sociétés, personnes et opérations fictives » sur chaque page.",
   "statut_commercial": "Aucune offre, tarif ni conditions de service validés par la direction."
  },
  "score": 58,
  "decision": "NO-GO publication",
  "approbateur": "",
  "derniere_verification": "2026-12-16",
  "note": "Adresse technique sslip.io, sans domaine commercial."
 },
 {
  "ordre": 2,
  "produit": "Gestion Scolaire Pro (Académie Guinéenne)",
  "slug": "gestion-scolaire-pro",
  "depot": "gestion-scolaire-pro",
  "statut": "non vérifié",
  "criteres": {
   "disponibilite": "rempli",
   "fonctionnelle": "partiel",
   "technique": "partiel",
   "securite": "manquant",
   "captures": "partiel",
   "statut_commercial": "manquant"
  },
  "constats": {
   "disponibilite": "Instance joignable le 2026-12-15 : academy-guineenne.org répond 200, certificat TLS valide (37 j restants).",
   "fonctionnelle": "18 scénarios joués le 16/12 sur une copie de démonstration aux données fictives : 13 réussis (dont 4 avec défaut), 3 partiels, 1 non démontrable sans e-mail, 1 échec en cours de correction. Confirmation métier par la direction attendue.",
   "technique": "CI 5/6 sur d5a0d8ea (aucun échec) ; HSTS présent, CSP absente ; test de charge en échec dès 25 utilisateurs (relevé antérieur).",
   "securite": "Aucune validation de sécurité documentée.",
   "captures": "Écrans publics réels capturés le 15/12 ; 90 captures d'écrans métier sur données fictives le 16/12, sélection et validation à faire.",
   "statut_commercial": "Aucune offre, tarif ni conditions de service validés par la direction."
  },
  "score": 42,
  "decision": "NO-GO publication",
  "approbateur": "",
  "derniere_verification": "2026-12-16",
  "note": "Nom affiché « Academy Guinéenne » ≠ « Académie Guinéenne » retenu."
 },
 {
  "ordre": 3,
  "produit": "Kora Finance",
  "slug": "kora-finance",
  "depot": "kora-finance",
  "statut": "non vérifié",
  "criteres": {
   "disponibilite": "rempli",
   "fonctionnelle": "partiel",
   "technique": "partiel",
   "securite": "partiel",
   "captures": "partiel",
   "statut_commercial": "manquant"
  },
  "constats": {
   "disponibilite": "Instance joignable le 2026-12-15 : kora-finance.com répond 200, certificat TLS valide (87 j restants). Démo distincte : demo.kora-finance.com.",
   "fonctionnelle": "Suite E2E automatisée sur pile complète verte à chaque CI (16/12) ; recette de mise à niveau du 08/12 réussie. Aucun parcours métier répété devant la direction.",
   "technique": "CI verte le 16/12, dont un test de restauration des sauvegardes ; HSTS et CSP présents ; supervision et sauvegardes programmées. Pas de test de charge documenté.",
   "securite": "Contrôles automatisés en CI (audit des dépendances, recherche de secrets). Revue de sécurité indépendante non réalisée.",
   "captures": "Écrans publics réels capturés le 15/12 (1440 et 390 px) ; écrans métier internes non capturés.",
   "statut_commercial": "Aucune offre, tarif ni conditions de service validés par la direction."
  },
  "score": 50,
  "decision": "NO-GO publication",
  "approbateur": "",
  "derniere_verification": "2026-12-16",
  "note": "La page d'accueil montre une illustration marquée « données fictives »."
 },
 {
  "ordre": 4,
  "produit": "MakitiPlus",
  "slug": "makitiplus",
  "depot": "makitiplus",
  "statut": "non vérifié",
  "criteres": {
   "disponibilite": "rempli",
   "fonctionnelle": "partiel",
   "technique": "partiel",
   "securite": "manquant",
   "captures": "partiel",
   "statut_commercial": "manquant"
  },
  "constats": {
   "disponibilite": "Application joignable le 2026-12-16 : makitiplus.onrender.com répond 200 en HTTPS.",
   "fonctionnelle": "Tests E2E verts en CI le 16/12. Aucun parcours métier consigné devant la direction.",
   "technique": "CI 4/4 sur b39ebf04 le 16/12 ; HSTS présent, CSP absente.",
   "securite": "Aucune validation de sécurité documentée.",
   "captures": "Page d'accueil publique réelle capturée le 16/12 (1440 et 390 px) ; aucun écran métier capturé.",
   "statut_commercial": "Aucune offre, tarif ni conditions de service validés par la direction."
  },
  "score": 42,
  "decision": "NO-GO publication",
  "approbateur": "",
  "derniere_verification": "2026-12-16",
  "note": "Adresse technique onrender.com, sans domaine commercial."
 },
 {
  "ordre": 5,
  "produit": "Guinea Tender IA (DossierGO)",
  "slug": "tender360-africa",
  "depot": "guinea-tender-ai",
  "statut": "En développement (décision du 15/12)",
  "criteres": {
   "disponibilite": "manquant",
   "fonctionnelle": "manquant",
   "technique": "partiel",
   "securite": "manquant",
   "captures": "manquant",
   "statut_commercial": "manquant"
  },
  "constats": {
   "disponibilite": "Aucune instance joignable identifiée.",
   "fonctionnelle": "Aucun parcours métier déroulé et consigné (compte de démonstration, scénario, résultat).",
   "technique": "CI de la branche principale : 12/12 contrôles réussis (commit 3e0e7b6d) ; pas d'instance pour vérifier le déploiement.",
   "securite": "Aucune validation de sécurité documentée.",
   "captures": "Aucune capture possible sans instance.",
   "statut_commercial": "Statut décidé le 15/12/2026 : en développement, non publiable, non commercialisable."
  },
  "score": 8,
  "decision": "NO-GO publication",
  "approbateur": "",
  "derniere_verification": "2026-12-15",
  "note": "Maintenu au référentiel interne."
 },
 {
  "ordre": 6,
  "produit": "Agri360 Africa",
  "slug": "agri360-africa",
  "depot": "agriguinee",
  "statut": "non vérifié",
  "criteres": {
   "disponibilite": "manquant",
   "fonctionnelle": "manquant",
   "technique": "partiel",
   "securite": "manquant",
   "captures": "manquant",
   "statut_commercial": "manquant"
  },
  "constats": {
   "disponibilite": "Aucune instance joignable identifiée.",
   "fonctionnelle": "Aucun parcours métier déroulé et consigné (compte de démonstration, scénario, résultat).",
   "technique": "CI de la branche principale : 23/23 contrôles réussis (commit 15b31c26) ; pas d'instance pour vérifier le déploiement.",
   "securite": "Aucune validation de sécurité documentée.",
   "captures": "Aucune capture possible sans instance.",
   "statut_commercial": "Aucune offre, tarif ni conditions de service validés par la direction."
  },
  "score": 8,
  "decision": "NO-GO publication",
  "approbateur": "",
  "derniere_verification": "2026-12-15",
  "note": ""
 },
 {
  "ordre": 7,
  "produit": "GuineaCare Hospital Suite",
  "slug": "guineacare",
  "depot": "guineecare-hospital-suite",
  "statut": "non vérifié",
  "criteres": {
   "disponibilite": "manquant",
   "fonctionnelle": "manquant",
   "technique": "partiel",
   "securite": "manquant",
   "captures": "manquant",
   "statut_commercial": "manquant"
  },
  "constats": {
   "disponibilite": "Aucune instance joignable identifiée.",
   "fonctionnelle": "Aucun parcours métier déroulé et consigné (compte de démonstration, scénario, résultat).",
   "technique": "CI de la branche principale : 14/14 contrôles réussis (commit 72683bc5) ; pas d'instance pour vérifier le déploiement.",
   "securite": "Aucune validation de sécurité documentée.",
   "captures": "Aucune capture possible sans instance.",
   "statut_commercial": "Aucune offre, tarif ni conditions de service validés par la direction."
  },
  "score": 8,
  "decision": "NO-GO publication",
  "approbateur": "",
  "derniere_verification": "2026-12-15",
  "note": "Données de santé : exigences de sécurité renforcées."
 },
 {
  "ordre": 8,
  "produit": "Rights360 Africa",
  "slug": "rights360-africa",
  "depot": "rights360-africa",
  "statut": "non vérifié",
  "criteres": {
   "disponibilite": "manquant",
   "fonctionnelle": "manquant",
   "technique": "partiel",
   "securite": "manquant",
   "captures": "manquant",
   "statut_commercial": "manquant"
  },
  "constats": {
   "disponibilite": "Aucune instance joignable identifiée.",
   "fonctionnelle": "Aucun parcours métier déroulé et consigné (compte de démonstration, scénario, résultat).",
   "technique": "CI de la branche principale : 8/8 contrôles réussis (commit dd935aff) ; pas d'instance pour vérifier le déploiement.",
   "securite": "Aucune validation de sécurité documentée.",
   "captures": "Aucune capture possible sans instance.",
   "statut_commercial": "Aucune offre, tarif ni conditions de service validés par la direction."
  },
  "score": 8,
  "decision": "NO-GO publication",
  "approbateur": "",
  "derniere_verification": "2026-12-15",
  "note": ""
 },
 {
  "ordre": 9,
  "produit": "LogistiQ 360 Africa (FretSignal)",
  "slug": "logistiq-360-africa",
  "depot": "guinee-logistique",
  "statut": "En développement (décision du 15/12)",
  "criteres": {
   "disponibilite": "manquant",
   "fonctionnelle": "manquant",
   "technique": "partiel",
   "securite": "manquant",
   "captures": "manquant",
   "statut_commercial": "manquant"
  },
  "constats": {
   "disponibilite": "Instance de recette déclarée mais en erreur 502 le 15/12.",
   "fonctionnelle": "Aucun parcours métier déroulé et consigné (compte de démonstration, scénario, résultat).",
   "technique": "CI de la branche principale : 3/3 contrôles réussis (commit aa625193) ; pas d'instance pour vérifier le déploiement.",
   "securite": "Aucune validation de sécurité documentée.",
   "captures": "Aucune capture possible sans instance.",
   "statut_commercial": "Statut décidé le 15/12/2026 : en développement, non publiable, non commercialisable."
  },
  "score": 8,
  "decision": "NO-GO publication",
  "approbateur": "",
  "derniere_verification": "2026-12-15",
  "note": "Maintenu au référentiel interne."
 },
 {
  "ordre": 10,
  "produit": "CodeRoute Guinée",
  "slug": "coderoute-guinee",
  "depot": "CodeRouteGuinee",
  "statut": "non vérifié",
  "criteres": {
   "disponibilite": "rempli",
   "fonctionnelle": "manquant",
   "technique": "partiel",
   "securite": "manquant",
   "captures": "partiel",
   "statut_commercial": "manquant"
  },
  "constats": {
   "disponibilite": "Instance joignable le 2026-12-15 : coderoute.51-75-248-4.sslip.io répond 200, certificat TLS valide (39 j restants).",
   "fonctionnelle": "Aucun parcours métier déroulé et consigné (compte de démonstration, scénario, résultat).",
   "technique": "CI 45/54 sur e87ea698 avec 9 échecs ; HSTS présent, CSP absente.",
   "securite": "Aucune validation de sécurité documentée.",
   "captures": "Écrans publics réels capturés le 15/12 (1440 et 390 px) ; écrans métier internes non capturés.",
   "statut_commercial": "Aucune offre, tarif ni conditions de service validés par la direction."
  },
  "score": 33,
  "decision": "NO-GO publication",
  "approbateur": "",
  "derniere_verification": "2026-12-15",
  "note": "Mandat institutionnel affiché à prouver avant toute publication."
 },
 {
  "ordre": 11,
  "produit": "Solutions d’adressage numérique",
  "slug": "adressage-intelligent",
  "depot": "guinea-address-360",
  "statut": "non vérifié",
  "criteres": {
   "disponibilite": "manquant",
   "fonctionnelle": "manquant",
   "technique": "partiel",
   "securite": "manquant",
   "captures": "manquant",
   "statut_commercial": "manquant"
  },
  "constats": {
   "disponibilite": "Aucune instance joignable identifiée.",
   "fonctionnelle": "Aucun parcours métier déroulé et consigné (compte de démonstration, scénario, résultat).",
   "technique": "CI de la branche principale : 22/22 contrôles réussis (commit c744434d) ; pas d'instance pour vérifier le déploiement.",
   "securite": "Aucune validation de sécurité documentée.",
   "captures": "Aucune capture possible sans instance.",
   "statut_commercial": "Aucune offre, tarif ni conditions de service validés par la direction."
  },
  "score": 8,
  "decision": "NO-GO publication",
  "approbateur": "",
  "derniere_verification": "2026-12-15",
  "note": ""
 }
];
