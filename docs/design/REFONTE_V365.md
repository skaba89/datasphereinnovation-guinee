# V365 — Refonte premium de la vitrine et DSIG Software Collection

État au 15 décembre 2026. Branche `claude/dsig-refonte-premium-v365`, partie de `main` `6d447fe` (#917).
**Activation accordée par le responsable le 15/12/2026.** `Dockerfile.public` construit désormais le site
avec `--collection` et copie `scripts/public-collection.css`. La mise en production reste le parcours
habituel sur le VPS (image du commit exact, enregistrement du gate, `deploy-public.sh`), effectué par une personne habilitée.
Aucun produit n'est approuvé : le catalogue public ne montre que les familles de solutions.

Documents associés : [design system](REFONTE_V365_DESIGN_SYSTEM.md) · captures dans [`refonte-v365/captures/`](refonte-v365/captures/).

## 1. Audit de l'existant (DESIGN-01)

| Point | Constat |
|---|---|
| `main` | `6d447fe`, fusion #917 (V364, photos) du 15 décembre 2026 |
| PR ouvertes | Aucune. Branches de travail existantes : documentation REC/PROD et CMS (`docs/*`, `feat/cms-*`) ; aucune ne touche `public-premium.mjs`, `public-collection*` ni la page d'accueil |
| Version réellement déployée | `https://dsig-consulting.com/` le 15 décembre 2026 : `index.html`, `en.html`, `offres-saas.html` et `sitemap.xml` **identiques octet pour octet** à `node scripts/build-public-site.mjs DIR contact@dsig-consulting.com --without-blog --signature --design` sur `6d447fe` (bundle `public-0545abd6f33c1622.css`, 110 URL, CSP stricte servie, `Last-Modified` 14 décembre 19:43 GMT). La table « production `e9cfe4a7` » de `docs/PUBLIC_SITE_RELEASE_READINESS.md` (mesure du 2 décembre) n'est plus à jour |
| Chaîne de génération | `build-public-site.mjs` → `applySignature` (accueil institutionnel) → `applyPremium` (V363/V364, toutes les pages) ; CMS : palettes, typographie, espacements, ordre de l'accueil et du menu, éditoriaux, médias |
| Accueil actuel | 11 sections, 10 480 px de haut en desktop, 13 961 px en mobile ; visuel principal : camion minier photographié au Texas (étiqueté « exemple fictif ») ; formulaire absent, contact par e-mail |
| Catalogue | 11 produits dans `product-content.mjs`, **aucun approuvé** dans `product-approvals.mjs` : aucune fiche exportée. Page « Solutions » : 12 familles de solutions |
| Noms commerciaux | Décision du 13 décembre (matrice de preuves) : Académie Guinéenne (`gestion-scolaire-pro`), MineFleet360, FretSignal (`logistiq-360-africa`), DossierGO (`tender360-africa`), Kora Finance, MakitiPlus, GuineaCare, Agri360 Africa, CodeRoute Guinée, Rights360 Africa, Adressage intelligent. Le brief cite d'anciens noms : les noms du dépôt sont conservés |
| Photos | Registre `public-photos.mjs` (licences libres). Photos réellement prises en Guinée : `palais` (Palais du Peuple, Conakry, Soman, CC BY 2.5) et `route` (route de Coyah, Sayd224, CC BY 4.0) |
| LinkedIn | Aucune URL officielle dans le dépôt : aucun lien n'est inventé. À fournir |
| Verrous | `product-approvals.mjs`, `legal-content.mjs`, `public-release-gate.mjs`, formulaire refusé à la construction, dérogation V359 limitée : **inchangés** |
| Tests de référence | 52/52 tests Node publics de la CI au vert avant intervention |
| Défaut latent trouvé | `--design` échouait dès qu'une fiche produit était exportée (« no photograph for produits-… ») : la première approbation d'un produit aurait cassé le build de production. Corrigé (voir § 7) |

## 2. Variantes (DESIGN-02 à 04)

Les trois variantes et la finale sont le **même HTML exécuté**, avec une feuille différente
(`node scripts/preview-public-collection.mjs a|b|c|final`) : captures réelles Chromium, pas d'images générées.

| Variante | Captures |
|---|---|
| A — Corporate Minimal | `variante-a-home-desktop.webp`, `variante-a-home-mobile.webp` |
| B — Purple Premium | `variante-b-home-desktop.webp`, `variante-b-home-mobile.webp` |
| C — African Tech Premium | `variante-c-home-desktop.webp`, `variante-c-home-mobile.webp` |
| Comparaison des quatre hero | `comparaison-variantes.webp` |

**Proposition finale** : structure blanche et aérée de A, header, boutons et appel à l'action violets de B,
photographie moderne sous licence et liseré tissé discret de C.

## 3. Ce qui change (option `--collection`)

### Accueil en cinq sections
1. **Hero** deux colonnes : sur-titre, « Accélérez votre transformation numérique. », description, « Parlons de votre projet » → page Contact, « Découvrir nos solutions » → catalogue ; photo moderne de travail sur données (`analyse`, Matthew Henry, licence Burst, déjà au registre `public-photos.mjs`), traitement violet discret, sans légende de lieu car la photo n'a pas été prise en Guinée et ne montre ni DSIG ni un client. Choix demandé après revue : la photo du Palais du Peuple était jugée datée.
2. **Expertises** : quatre cartes (Data & IA, Conseil & transformation, Développement & logiciels métiers, Appels d'offres & marchés) liées à leurs pages existantes + « Voir toutes nos expertises ».
3. **Logiciels métiers** : sans produit approuvé, trois familles de solutions (mines, éducation, finance) sans annonce de disponibilité ; dès qu'un produit est approuvé, jusqu'à trois produits approuvés. Bouton « Explorer toutes nos solutions ».
4. **Notre différence et secteurs** : trois arguments, six secteurs en pastilles (institutions publiques, mines et industries, entreprises, éducation, santé, agriculture). Pas de « Ils nous font confiance ».
5. **Appel à l'action** « Construisons votre prochain projet. », « Contacter DSIG », adresse e-mail et rappel de confidentialité.

### Pages dédiées (contenu déplacé sans réécriture)
| Page FR / EN | Contenu |
|---|---|
| `/expertises.html` / `/expertise.html` | 29 expertises en 6 domaines, technologies, modes d'intervention, accompagnement |
| `/a-propos.html` / `/about.html` | Entreprise, cofondateurs, méthode, exemple fictif (camion), institutions publiques, parcours du fondateur (distinct des réalisations DSIG), carrières |
| `/contact.html` / `/contact-us.html` | Bloc contact existant, inchangé (e-mail, notice de confidentialité, pas de formulaire) |
| `/logiciels.html` / `/software.html` | DSIG Software Collection |

Les anciennes ancres de l'accueil (`/#apropos`, `/#carriere`, `/#offres`…) sont réécrites dans tout le site et,
pour les liens déjà partagés, redirigées côté navigateur vers la nouvelle page. Aucune URL n'est supprimée ;
la matrice de conformité fictive reste uniquement sur la page Appels d'offres.

### Navigation
Accueil · Expertises (4 domaines, modes d'intervention, toutes les expertises — accès direct Appels d'offres) ·
Logiciels · Secteurs · À propos · Contact · FR/EN · bouton « Parlons de votre projet ». Sous-menus `<details>`
utilisables sans JavaScript, Échap et clic extérieur ; menu mobile sous 1100 px. Aucun lien vers CRM, ERP, CMS ou REC.

### Catalogue digital
Titre et sous-titre du brief ; recherche instantanée (insensible aux accents), filtres secteur et besoin,
nombre de résultats annoncé (`aria-live`), réinitialisation, état sans résultat ; grille 3/2/1 colonnes.
Sans produit approuvé : message « Les fiches produits seront publiées ici après validation… » et les 12 familles.
En aperçu privé (`--catalogue-preview`, `noindex`, hors sitemap) : les 11 fiches, bandeau « Aperçu interne ».

### Fiche produit (modèle A–H)
Hero (icône de famille — aucun logo officiel fourni —, nom, secteur, proposition de valeur, statut réel, bouton
de présentation privée), problématiques (3), **périmètre à présenter** (le dépôt ne prouve pas des
fonctionnalités : libellé honnête conservé), bénéfices recherchés sans chiffre, utilisateurs cibles,
galerie (« aucune capture autorisée à ce jour »), disponibilité et hébergement, contact contextualisé.
Aucune démonstration publique, aucun lien REC.

### Catalogue PDF
`node scripts/build-catalogue-pdf.mjs SORTIE public|internal` : A4 portrait, FR et EN, version numérique
(liens cliquables, PDF balisé avec signets) et version impression (fonds clairs, URL imprimées).
Textes lus dans l'export public et les mêmes modules : pas de seconde source de vérité.
- **public** : 7 pages aujourd'hui (couverture, présentation, expertises, différence, écosystème, méthode, contact) + une page par produit approuvé ;
- **internal** : 18 pages, chaque page marquée « Brouillon confidentiel — non destiné à diffusion ».
Aperçus : `pdf-fr-public-numerique.webp`, `pdf-fr-interne-numerique.webp`, `pdf-en-public-impression.webp`.

## 4. Rapport SEO et performance (laboratoire)

Mesures de **laboratoire** (Lighthouse 12, profil mobile throttlé par défaut, Chromium local, export servi en gzip
comme Caddy). Ce ne sont pas des mesures d'utilisateurs réels : l'INP n'est pas mesurable ainsi (TBT = 0 ms).

| Page | Perf. | Access. | Bonnes pratiques | SEO | LCP | CLS | Poids |
|---|---|---|---|---|---|---|---|
| Accueil actuel (production) | 100 | 100 | 100 | 100 | 1,7 s | 0 | 173 Kio |
| Accueil V365 | 100 | 100 | 100 | 100 | 1,8 s | 0 | 112 Kio |
| Home EN V365 | 100 | 100 | 100 | 100 | 1,7 s | 0 | — |
| Catalogue V365 | 100 | 100 | 100 | 100 | 1,5 s | 0 (0,24 corrigé) | 89 Kio |
| À propos V365 | 100 | 100 | 100 | 100 | 1,6 s | 0 | 90 Kio |

HTML de l'accueil : 8,9 → 4,6 Kio gzip. CSS unique haché : 6,3 → 9,9 Kio gzip (budget testé ≤ 16 Kio).
Polices : 72 Kio (deux variables latin) contre 48 Kio (Archivo) ; Archivo n'est plus demandé.
SEO : 118 URL indexables (110 + 8), canonical, hreflang FR/EN/x-default, Open Graph et JSON-LD
(WebPage + BreadcrumbList) sur les nouvelles pages, robots et redirections inchangés, aucune fiche non approuvée
dans le sitemap. À confirmer après publication : Search Console et mesures terrain (CrUX) depuis la Guinée.

## 5. Rapport d'accessibilité

- axe-core 4.14 (règles WCAG 2.0/2.1/2.2 A et AA + bonnes pratiques) : **0 violation** sur 26 exécutions (13 pages × 390 et 1440 px, fiches produits incluses).
- `test-public-collection-browser.py` : aucun débordement horizontal sur 14 pages × 7 largeurs (360, 390, 430, 768, 1024, 1440, 1920) ; cibles ≥ 24 px (WCAG 2.5.8, un défaut corrigé sur « En détail ») ; menu mobile et sous-menus au clavier (Entrée, Échap, retour du focus) ; filtres, compteur, état vide ; contraste rendu des boutons ≥ 4,5 ; focus visible ; `prefers-reduced-motion`.
- Contrastes des jetons : voir le design system (minimum texte 6,78).
- Limites : pas d'audit avec lecteur d'écran réel ni de test utilisateur ; conformité WCAG 2.2 AA **non certifiée**, objectif soutenu par les tests automatisés ci-dessus.

## 6. Résultats des tests (15 décembre 2026)

| Suite | Résultat |
|---|---|
| 52 tests Node publics de la CI (`ci.yml`, job « Public SEO export ») | 52/52 (53/53 avec le nouveau test) |
| `scripts/test-public-collection.mjs` (nouveau, ajouté à la CI) | OK : adresses conservées + 8, porte produits, 5 sections, liens et ancres, CSP, absence de formulaire, budgets, contrastes, cas d'un produit approuvé de test, aperçu `noindex`, PDF public/interne |
| `scripts/test-public-collection-browser.py` (nouveau, ajouté au job navigateur) | 7/7 |
| `scripts/test-public-buttons-browser.py` (existant) | 3/3 au premier passage ; puis échec intermittent de `test_published_home_leads_to_email_without_form` (`en.html`, `to_be_in_viewport`) **reproduit à l'identique sur `main` sans aucune modification** : instabilité préexistante, non corrigée ici |
| axe-core, Lighthouse | voir § 4 et 5 (hors CI, exécutés localement) |
| Docker public (`ci-public.yml`) et CMS | Pas de Docker dans la session : l'étape de build de l'image a été reproduite avec Node 22 sur les seuls fichiers copiés par `Dockerfile.public` (5 tests préalables + build + Caddyfile : OK, 118 pages indexables). `ci-public.yml` (déclenchement manuel) reste à lancer |

Les assertions existantes n'ont pas été modifiées.

## 7. Fichiers modifiés

| Fichier | Changement |
|---|---|
| `scripts/public-collection.mjs`, `.css`, `-content.mjs` | Nouvelle couche (accueil, pages, catalogue, fiches, variantes) |
| `scripts/build-public-site.mjs` | Option `--collection` (exige `--design`), pages ajoutées au sitemap |
| `scripts/public-premium.mjs` | Correctif : une fiche produit prend la photo de son secteur. Sortie actuelle inchangée (aucune fiche exportée) |
| `scripts/build-catalogue-pdf.mjs`, `catalogue-pdf.css` | Catalogue PDF |
| `scripts/preview-public-collection.mjs` | Prévisualisation locale |
| `deploy/public/assets/fonts/` | Manrope et Inter (OFL) |
| `.github/workflows/ci.yml` | Ajout des deux nouveaux tests |

## 8. Prévisualisation locale

```bash
node scripts/preview-public-collection.mjs                      # finale, export public → http://127.0.0.1:8765/
node scripts/preview-public-collection.mjs final --catalogue-preview   # avec les 11 fiches internes
node scripts/preview-public-collection.mjs b --port=8766        # variante B
DSIG_CHROMIUM=/chemin/chrome node scripts/build-catalogue-pdf.mjs /tmp/catalogue public
```

## 9. Dossier de qualification avant publication

Décisions attendues du responsable, **dans cet ordre** :
1. Choisir la variante (finale proposée) et valider les textes du brief tels qu'intégrés.
2. **Fait le 16/12/2026 (V374, option C retenue par le responsable) :** la photo de l'accueil devient le Palais du Peuple à Conakry (`palais`, Soman, CC BY 2.5, crédit sur `credits-photos.html`). Note d'origine : valider la photo du hero (`analyse`, licence Burst, crédit sur `credits-photos.html`). Elle n'a pas été prise en Guinée : une photographie professionnelle récente réalisée à Conakry, avec cession de droits, renforcerait l'ancrage local. Il suffira alors de l'ajouter au registre et de changer `heroPhoto` dans `scripts/public-collection.mjs`. La couverture du PDF garde la photo du Palais du Peuple.
   **Mise à jour du 17/12/2026 (V380, à la demande du responsable : « une photo moderne, premium et professionnelle, parlante pour les visiteurs ») :** la photo de l'accueil devient un entretien de conseil (`entretien`, Nappy, CC0), choisie parmi trois options comparées en rendu réel. Elle ne montre ni l'équipe ni un client de DSIG. Le Palais du Peuple reste sur les pages À propos, Secteurs et Administrations, et sur la couverture du catalogue PDF.

   **Mise à jour du 19/12/2026 (V384) :** le responsable ne retient ni le Palais du Peuple (remis par la vitrine LinkedIn, #937) ni l'entretien, et délègue le choix. L'accueil montre une consultante qui conçoit une solution au tableau (`tableau`, WOCInTech/Nappy, CC0), cadrée sur la personne (`object-position` dédié). Elle illustre la donnée, l'architecture et le conseil, sans représenter l'équipe ni un client de DSIG. Le Palais du Peuple reste sur À propos, Secteurs, Administrations et la couverture du catalogue PDF.

   **Mise à jour du 21/12/2026 (V385) :** le responsable n'adhère pas davantage à la photo et choisit, parmi trois maquettes comparées en rendu réel, l'option B : accueil sur fond violet nuit avec une illustration de marque (sources → plateforme data → tableau de pilotage, violet et or), intégrée en SVG, bilingue, décorative pour les lecteurs d'écran. Chiffres purement illustratifs, sans client ni promesse de produit. Plus aucune personne inconnue sur l'accueil.
   **Mise à jour du 17/12/2026 (vitrine LinkedIn, à la demande du responsable : « Conserver la photo du Palais du Peuple ») :** retour à `palais` ; titre « Fiabilisez vos données et modernisez vos systèmes d'information en Guinée. » ; cas « Exemple illustratif » sous le premier écran. Voir `docs/design/VITRINE_LINKEDIN.md`.
3. Fournir l'URL LinkedIn officielle (non affichée tant qu'elle n'est pas fournie).
4. Pour chaque produit à publier : enregistrement complet dans `product-approvals.mjs` (approbateur, date, statut), logo officiel et captures réelles anonymisées si souhaitées. Rien n'a été approuvé ici.
5. Revue sur appareils réels (Android d'entrée de gamme, connexion 3G) et lecteur d'écran.
6. Activation : fait dans `Dockerfile.public` (option `--collection` et copie de `public-collection.css`) ; reste le parcours de publication habituel (CI du commit exact, enregistrement du gate, `deploy-public.sh`). Le gate juridique, le refus du formulaire et la dérogation V359 restent inchangés.
7. Après publication : `public-postdeploy-smoke.mjs` (à étendre aux 8 nouvelles pages), Search Console, mesures terrain.

Retour arrière : retirer l'option `--collection` ; aucune donnée ni configuration VPS n'est concernée.

## Formulaire de contact (V365, demandé par le responsable le 15/12/2026)

- Le formulaire V175 (nom, organisation, e-mail, type de demande, sujet facultatif, message, consentement, pot de miel) s'affiche dans le nouveau design, **sur les pages Contact uniquement**. L'accueil garde le bloc « Construisons votre prochain projet. », qui mène à la page Contact.
- **Toujours verrouillé** : `--form` échoue tant que `legal-content.mjs` n'est pas complet (manquent : `applicable_law`, `supervisory_authority`, à fournir par une revue juridique avec source et validateur nommé). Aucune valeur n'a été inventée.
- `build-public-site.mjs` : `--form` est accepté avec le design seulement si `--collection` est présent ; sans collection, le refus d'origine est conservé.
- Tests : `test-public-collection.mjs` (section 9, avec données juridiques fictives réservées au test) ; `test-public-collection-browser.py` (mise en page de 360 à 1920 px, validation, envoi réussi et envoi en échec contre une API simulée, accueil sans formulaire). `test-public-signature.mjs` : le formulaire de l'aperçu privé reste interdit en production ; le formulaire V175 n'est admis qu'avec `--collection`. axe-core : 0 violation sur les pages avec formulaire.
- Correctif : la règle CSS qui neutralise le bloc contact de l'accueil (PR #919) s'appliquait aussi à la page Contact et cassait sa mise en page. Elle est désormais limitée à l'accueil (`body.cx-home`). Un test navigateur couvre ce cas.
- Mise en service : ordre de `PUBLIC_FORM_V175.md` (données juridiques, service de contact sur le VPS, image `enabled`, gate, preuve d'envoi réel, `DSIG_CONTACT_ENABLED=1`).
