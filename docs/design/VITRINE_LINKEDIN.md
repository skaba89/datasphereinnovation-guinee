# Vitrine pour les visiteurs venus de LinkedIn (17/12/2026)

Objectif : un prospect arrivé depuis LinkedIn comprend l'offre en quelques secondes et peut écrire depuis son téléphone.
Aucune adresse existante n'est modifiée. Chaque lien a sa version FR et sa version EN.

## 1. Formulaire de contact (P0)

Circuit réel, vérifié en recette locale avec `scripts/test-public-collection-crm-browser.py`. Ce test utilise le vrai
`contact_service.py`, des clés et bases jetables, une boîte de test et un CRM jetable. Aucun envoi vers une boîte
réelle, Resend ou le CRM de production.

`navigateur → POST /api/contact → base chiffrée (Fernet) → file de notification (--notify, Resend) → transfert opérateur chiffré vers le CRM (--export-crm, contact_import.py --apply, --confirm-crm)`

| Point | Résultat |
| --- | --- |
| Confirmation à l'écran | « Votre demande est enregistrée. Référence : … ». La réponse part dès l'enregistrement, avant toute notification. L'ancien texte « a bien été reçue » laissait croire à une prise en charge. |
| Erreur d'envoi (service fermé, 5xx, réseau) | « Envoi momentanément indisponible. Écrivez-nous à contact@dsig-consulting.com. » La saisie est conservée, le bouton est réactivé et rien n'est enregistré. |
| Double-clic | Un seul envoi : le bouton est verrouillé pendant l'envoi. Côté serveur, le même e-mail avec le même message dans les 10 minutes renvoie la même référence. |
| Boîte de test et CRM | Une notification par demande. Après import : une demande et un prospect par formulaire, et rien de neuf quand on rejoue le même lot. |

Le service ne peut pas être vérifié d'ici en production. Restent à tester sur le VPS :
- la planification de `--notify` toutes les 2 minutes ;
- la clé Resend ;
- la réception dans la boîte DSIG réelle ;
- le transfert vers le CRM de production.

## 2. Page Contact (P1)

- Le formulaire suit directement le titre « Parlons de votre projet ». Le second titre « Contact » et l'introduction qui le répétait sont supprimés.
- Sous le formulaire restent l'e-mail de secours et « Conakry, Guinée · France ».
- Le type de demande n'est plus présélectionné : « Choisissez… » s'affiche par défaut. Il est prérempli seulement si le lien d'origine l'indique (`?demande=devis|demonstration`, boutons `data-need`).
- Les boutons « Demander un devis » et « Demander une démonstration » des pages d'offres ouvraient l'application mail depuis V365, car le formulaire avait quitté l'accueil. Quand le formulaire est publié, ils ouvrent maintenant `/contact.html?offre=…&demande=…#request` (EN : `/contact-us.html`). Le type et le sujet y sont préremplis, et le lien e-mail prérempli reste affiché en dessous. Sans formulaire publié, les boutons gardent le lien e-mail.
- Le formulaire n'a ni téléphone ni pièce jointe. La notice de confidentialité et la case de consentement sont conservées.

## 3. Accueil (P1)

- Titre : « Fiabilisez vos données et modernisez vos systèmes d'information en Guinée. » En anglais : « Make your data reliable and modernise your information systems in Guinea. »
- Photo : le Palais du Peuple (Conakry), à la demande du responsable. Elle revient sur la photo d'entretien de V380.
- Bouton principal : « Parlons de votre projet ». Le titre et les deux boutons tiennent dans le premier écran à 390 et à 1440 px.
- Sous le premier écran, un cas en trois temps (problème métier, intervention, résultat observable) marqué « Exemple illustratif ». Il ne contient ni client, ni chiffre, ni résultat mesuré, et un test vérifie qu'aucun chiffre n'y figure.

## 4. Liens LinkedIn → pages (P2)

| Sujet de la publication | FR | EN |
| --- | --- | --- |
| Présentation générale DSIG | `/` | `/en.html` |
| Appel à prendre contact | `/contact.html` | `/contact-us.html` |
| Logiciels métiers (vue d'ensemble) | `/logiciels.html` | `/software.html` |
| Transport, flottes, logistique, fret | `/secteurs-transport-logistique.html` ou `/logiciels.html?secteur=transport-logistique` | `/sectors-transport-logistique.html` ou `/software.html?sector=transport-logistique` |
| Mines | `/secteurs-mines.html` | `/sectors-mines.html` |
| Éducation, gestion scolaire | `/secteurs-education.html` | `/sectors-education.html` |
| Finance, comptabilité, ERP | `/secteurs-finance-comptabilite.html` | `/sectors-finance-comptabilite.html` |
| Commerce, caisse, stocks | `/secteurs-commerce-distribution.html` | `/sectors-commerce-distribution.html` |
| Services publics, administrations | `/secteurs-administrations.html` | `/sectors-administrations.html` |
| Santé | `/secteurs-sante.html` | `/sectors-sante.html` |
| Data engineering | `/expertise-data-engineering.html` | `/expertise-en-data-engineering.html` |
| Appels d'offres et marchés | `/expertise-appels-d-offres-marches.html` | `/expertise-en-appels-d-offres-marches.html` |

Le paramètre `?secteur=` (ou `?sector=`) ouvre le catalogue filtré sur un secteur. Seules les valeurs connues sont prises en compte ; toute autre valeur est ignorée.

### Le cas FretSignal

FretSignal (`logistiq-360-africa`) est « En développement » et reste interne (décision du 15/12/2026). Son nom n'apparaît nulle part sur le site public, et cela ne change pas. Ajouter « FretSignal » aux mots-clés de recherche le publierait. Proposition :
1. Une publication LinkedIn qui parle de suivi du fret renvoie vers `/secteurs-transport-logistique.html` ou vers `/logiciels.html?secteur=transport-logistique`, sans nommer le produit.
2. Une recherche sans résultat (par exemple « FretSignal ») affiche : « Toutes nos solutions ne sont pas présentées ici. Décrivez votre besoin : nous vous orientons vers la famille adaptée. » Un bouton « Parlons de votre projet » l'accompagne. Ce message ne dit pas que le produit existe et n'annonce aucune disponibilité.
3. Quand FretSignal aura passé le circuit d'approbation (`product-approvals.mjs`), sa fiche le rendra trouvable par son nom, comme les autres produits approuvés.
