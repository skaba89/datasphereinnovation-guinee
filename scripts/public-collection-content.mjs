// V365 "DSIG Software Collection": bilingual copy of the premium redesign (homepage in five sections,
// navigation, catalogue). Editorial text only. No client, figure, price, certification or availability:
// products appear only through product-approvals.mjs, and the solution families come from
// public-solution-families.mjs (already published on the Solutions page).
export const collectionText=Object.freeze({
 fr:{
  nav:{label:'Navigation principale',menu:'Menu',home:'Accueil',expertise:'Expertises',software:'Logiciels',sectors:'Secteurs',about:'À propos',contact:'Contact',
   allExpertise:'Toutes nos expertises',offers:'Nos modes d’intervention',tenders:'Appels d’offres & marchés',catalogue:'DSIG Software Collection',solutions:'Solutions par secteur',allSectors:'Tous les secteurs',
   company:'L’entreprise',method:'Notre méthode',founder:'Parcours du fondateur',careers:'Carrières',institutions:'Institutions publiques',cta:'Parlons de votre projet',switchTo:'English'},
  hero:{eyebrow:'CONSEIL · DATA · IA · LOGICIELS',title:'Fiabilisez vos données et modernisez vos systèmes d’information en Guinée.',
   lead:'DSIG Consulting accompagne les entreprises et institutions en Guinée et en Afrique avec des expertises et des solutions métiers adaptées à leurs ambitions.',
   primary:'Parlons de votre projet',secondary:'Découvrir nos solutions'},
  // Illustrative case under the first screen: a typical need, labelled as such. No client, no figure, no measured result.
  example:{label:'Exemple illustratif',title:'Des chiffres dispersés à un pilotage fiable',
   steps:[['Problème métier','Les chiffres d’activité arrivent de plusieurs fichiers ; chaque réunion commence par chercher la bonne version.'],
    ['Intervention','Inventaire des sources, règles de qualité partagées, base centralisée et tableau de bord alimenté automatiquement.'],
    ['Résultat observable','Une seule source de référence pour la direction, et les écarts signalés avant la réunion plutôt que pendant.']],
   note:'Cas type construit à partir de besoins fréquents : il ne décrit ni un client ni un résultat mesuré.'},
  expertise:{title:'Des expertises au service de vos ambitions',lead:'Quatre domaines, une même exigence : des résultats utiles à votre organisation.',more:'En savoir plus',all:'Voir toutes nos expertises',
   cards:[
    ['data','Data Engineering & Intelligence Artificielle','Fiabiliser vos données, puis les exploiter pour suivre, analyser et anticiper.','/expertise-data-engineering.html'],
    ['strategy','Conseil & Transformation digitale','Clarifier vos priorités numériques et conduire le changement par étapes.','/expertise-transformation-digitale-strategie.html'],
    ['code','Développement & Logiciels métiers','Concevoir et faire évoluer les applications qui portent vos processus.','/expertise-developpement-logiciel.html'],
    ['tender','Appels d’offres & Marchés','Structurer vos réponses : analyse du dossier, conformité, offre technique.','/expertise-appels-d-offres-marches.html']]},
  software:{title:'Des logiciels conçus pour vos métiers',lead:'Des familles de solutions pensées pour les réalités des organisations africaines. Chaque solution est présentée en rendez-vous privé, selon votre contexte.',
   family:'Famille de solutions',forWho:'Pour',action:'Explorer toutes nos solutions',status:'Disponibilité confirmée lors d’une présentation privée.'},
  difference:{title:'Notre différence',lead:'Un partenaire technologique ancré localement, exigeant sur la méthode.',
   items:[['tech','Expertise technologique','Data, IA, architecture, cybersécurité et développement, avec des pratiques d’ingénierie éprouvées.'],
    ['local','Compréhension des enjeux locaux','Connectivité, sites éloignés, cadre institutionnel : nous partons de la réalité du terrain guinéen.'],
    ['near','Accompagnement de proximité','Un interlocuteur identifié, des points d’étape réguliers et un transfert de compétences à vos équipes.']],
   sectorsTitle:'Secteurs accompagnés',all:'Tous les secteurs'},
  sectors:[['administrations','Institutions publiques'],['mines','Mines et industries'],['services-entreprises','Entreprises'],['education','Éducation'],['sante','Santé'],['agriculture','Agriculture']],
  cta:{title:'Construisons votre prochain projet.',lead:'Présentez votre organisation et votre besoin en quelques lignes : nous revenons vers vous pour en parler.',action:'Contacter DSIG',note:'N’envoyez ni données sensibles, ni document personnel lors du premier contact.'},
  footer:{tagline:'Conseil, Data, IA et logiciels métiers pour les entreprises et institutions en Guinée et en Afrique.',where:'Conakry, Guinée · France',legal:'Mentions légales',privacy:'Confidentialité',credits:'Crédits photos',top:'Retour en haut',useful:'Liens utiles'},
  pages:{
   expertise:{path:'/expertises.html',title:'Expertises | DSIG Consulting',description:'Data, IA, architecture SI, cybersécurité, finance et supply chain : les expertises de DSIG Consulting pour les organisations en Guinée et en Afrique.',
    kicker:'Expertises',h1:'Toutes nos expertises',lead:'Six domaines, vingt-neuf expertises, et trois façons de travailler ensemble.'},
   about:{path:'/a-propos.html',title:'À propos | DSIG Consulting',description:'DataSphere Innovation Guinée (DSIG Consulting) : notre entreprise, notre méthode, le parcours du fondateur et nos engagements.',
    kicker:'À propos',h1:'DataSphere Innovation Guinée',lead:'Une entreprise technologique basée à Conakry, en lien avec la France.'},
   contact:{path:'/contact.html',title:'Contact | DSIG Consulting',description:'Contactez DSIG Consulting à Conakry pour présenter votre projet Data, IA ou logiciel métier.',
    kicker:'Contact',h1:'Parlons de votre projet',lead:'Une question, un besoin, une présentation privée d’une solution : écrivez-nous.'},
   catalogue:{path:'/logiciels.html',title:'DSIG Software Collection | Logiciels métiers',description:'Découvrez l’écosystème de logiciels métiers DSIG adaptés aux organisations africaines : transport, mines, éducation, finance, commerce, administration.',
    kicker:'DSIG Software Collection',h1:'Des solutions pour chaque métier',lead:'Découvrez notre écosystème de logiciels métiers adaptés aux organisations africaines.'}},
  catalogue:{search:'Rechercher une solution',searchHint:'Nom, secteur, besoin…',sector:'Secteur',need:'Besoin',any:'Tous',reset:'Réinitialiser les filtres',
   count:['solution affichée','solutions affichées'],empty:'Aucune solution ne correspond à ces critères.',emptyAction:'Réinitialiser les filtres',
   emptyHelp:'Toutes nos solutions ne sont pas présentées ici. Décrivez votre besoin : nous vous orientons vers la famille adaptée.',emptyContact:'Parlons de votre projet',
   discover:'Découvrir',ask:'Demander une présentation',families:'Familles de solutions',products:'Fiches produits',
   pending:'Les fiches produits seront publiées ici après validation de leur contenu et de leur disponibilité.',
   internal:'Aperçu interne : fiches non approuvées, ne pas diffuser.',status:'Statut',noscript:'Les filtres nécessitent JavaScript ; toutes les solutions restent listées ci-dessous.'},
  needs:{operations:'Opérations et actifs',finance:'Finance et pilotage',administration:'Administration et documents',commerce:'Ventes et stocks',public:'Services aux usagers'},
  sheet:{problems:'Problématiques adressées',scope:'Périmètre à présenter',scopeNote:'Sujets abordés en présentation privée ; ils ne constituent pas une liste de fonctionnalités vérifiées.',benefits:'Bénéfices recherchés',benefitsNote:'Objectifs à évaluer selon votre contexte, sans engagement de résultat.',
   users:'Utilisateurs cibles',gallery:'Galerie',galleryNote:'Aucune capture d’écran n’est autorisée à ce jour. Les captures réelles, anonymisées et approuvées seront ajoutées ici.',
   availability:'Disponibilité',hosting:'Conditions d’hébergement',contact:'Demander une présentation privée',contactNote:'Périmètre, disponibilité et conditions sont confirmés après étude. Aucune démonstration publique.',back:'Toutes les solutions'}
 },
 en:{
  nav:{label:'Main navigation',menu:'Menu',home:'Home',expertise:'Expertise',software:'Software',sectors:'Industries',about:'About',contact:'Contact',
   allExpertise:'All our expertise',offers:'How we engage',tenders:'Tenders & procurement',catalogue:'DSIG Software Collection',solutions:'Solutions by industry',allSectors:'All industries',
   company:'The company',method:'Our method',founder:'Founder’s experience',careers:'Careers',institutions:'Public institutions',cta:'Discuss your project',switchTo:'Français'},
  hero:{eyebrow:'CONSULTING · DATA · AI · SOFTWARE',title:'Make your data reliable and modernise your information systems in Guinea.',
   lead:'DSIG Consulting supports companies and institutions in Guinea and across Africa with expertise and business solutions tailored to their ambitions.',
   primary:'Discuss your project',secondary:'Explore our solutions'},
  example:{label:'Illustrative example',title:'From scattered figures to reliable steering',
   steps:[['Business problem','Activity figures come from several files; every meeting starts by looking for the right version.'],
    ['Intervention','Inventory of sources, shared quality rules, a central database and a dashboard fed automatically.'],
    ['Observable result','A single reference source for management, with discrepancies flagged before the meeting rather than during it.']],
   note:'A typical case built from frequent needs: it describes neither a client nor a measured result.'},
  expertise:{title:'Expertise that serves your ambitions',lead:'Four fields, one standard: results that are useful to your organisation.',more:'Learn more',all:'See all our expertise',
   cards:[
    ['data','Data Engineering & Artificial Intelligence','Make your data reliable, then use it to monitor, analyse and anticipate.','/expertise-en-data-engineering.html'],
    ['strategy','Consulting & Digital transformation','Clarify your digital priorities and lead change step by step.','/expertise-en-transformation-digitale-strategie.html'],
    ['code','Development & Business software','Design and evolve the applications that carry your processes.','/expertise-en-developpement-logiciel.html'],
    ['tender','Tenders & Procurement','Structure your bids: file analysis, compliance, technical proposal.','/expertise-en-appels-d-offres-marches.html']]},
  software:{title:'Software designed for your business',lead:'Solution families designed for the realities of African organisations. Each solution is presented in a private meeting, in your context.',
   family:'Solution family',forWho:'For',action:'Explore all our solutions',status:'Availability confirmed during a private presentation.'},
  difference:{title:'What makes us different',lead:'A technology partner rooted locally, demanding on method.',
   items:[['tech','Technology expertise','Data, AI, architecture, cybersecurity and development, with proven engineering practices.'],
    ['local','Understanding of local challenges','Connectivity, remote sites, institutional framework: we start from the reality on the ground in Guinea.'],
    ['near','Close support','One identified contact, regular checkpoints and skills transfer to your teams.']],
   sectorsTitle:'Industries we support',all:'All industries'},
  sectors:[['administrations','Public institutions'],['mines','Mining and industry'],['services-entreprises','Businesses'],['education','Education'],['sante','Healthcare'],['agriculture','Agriculture']],
  cta:{title:'Let’s build your next project.',lead:'Tell us about your organisation and your needs in a few lines: we will get back to you to discuss them.',action:'Contact DSIG',note:'Please do not send sensitive data or personal documents in your first message.'},
  footer:{tagline:'Consulting, data, AI and business software for companies and institutions in Guinea and Africa.',where:'Conakry, Guinea · France',legal:'Legal notice',privacy:'Privacy',credits:'Photo credits',top:'Back to top',useful:'Useful links'},
  pages:{
   expertise:{path:'/expertise.html',title:'Expertise | DSIG Consulting',description:'Data, AI, systems architecture, cybersecurity, finance and supply chain: DSIG Consulting expertise for organisations in Guinea and Africa.',
    kicker:'Expertise',h1:'All our expertise',lead:'Six fields, twenty-nine areas of expertise, and three ways to work together.'},
   about:{path:'/about.html',title:'About | DSIG Consulting',description:'DataSphere Innovation Guinée (DSIG Consulting): our company, our method, the founder’s experience and our commitments.',
    kicker:'About',h1:'DataSphere Innovation Guinée',lead:'A technology company based in Conakry, connected with France.'},
   contact:{path:'/contact-us.html',title:'Contact us | DSIG Consulting',description:'Contact DSIG Consulting in Conakry to present your data, AI or business software project.',
    kicker:'Contact',h1:'Discuss your project',lead:'A question, a need, a private presentation of a solution: write to us.'},
   catalogue:{path:'/software.html',title:'DSIG Software Collection | Business software',description:'Discover the DSIG ecosystem of business software for African organisations: transport, mining, education, finance, retail, public administration.',
    kicker:'DSIG Software Collection',h1:'Solutions for every business',lead:'Discover our ecosystem of business software designed for African organisations.'}},
  catalogue:{search:'Search for a solution',searchHint:'Name, industry, need…',sector:'Industry',need:'Need',any:'All',reset:'Reset filters',
   count:['solution shown','solutions shown'],empty:'No solution matches these criteria.',emptyAction:'Reset filters',
   emptyHelp:'Not all of our solutions are listed here. Describe your need and we will point you to the right family.',emptyContact:'Discuss your project',
   discover:'Discover',ask:'Request a presentation',families:'Solution families',products:'Product sheets',
   pending:'Product sheets will be published here once their content and availability have been approved.',
   internal:'Internal preview: unapproved sheets, do not distribute.',status:'Status',noscript:'Filters require JavaScript; all solutions remain listed below.'},
  needs:{operations:'Operations and assets',finance:'Finance and management',administration:'Administration and documents',commerce:'Sales and inventory',public:'Citizen services'},
  sheet:{problems:'Challenges addressed',scope:'Scope to be presented',scopeNote:'Topics covered in a private presentation; they are not a list of verified features.',benefits:'Expected benefits',benefitsNote:'Objectives to be assessed in your context, without any commitment on results.',
   users:'Target users',gallery:'Gallery',galleryNote:'No screenshot is authorised to date. Real, anonymised and approved screenshots will be added here.',
   availability:'Availability',hosting:'Hosting conditions',contact:'Request a private presentation',contactNote:'Scope, availability and terms are confirmed after review. No public demonstration.',back:'All solutions'}
 }
});
// Editorial classification of the existing solution families and product sectors (filter "need").
export const needBySector=Object.freeze({
 'transport-logistique':'operations',transport:'operations',logistique:'operations',mines:'operations',industrie:'operations','btp-infrastructures':'operations',agriculture:'operations','energie-environnement':'operations',
 'finance-comptabilite':'finance',immobilier:'finance',banques:'finance',
 education:'administration','services-entreprises':'administration',culture:'administration',
 'commerce-distribution':'commerce',
 administrations:'public',sante:'public',telecoms:'operations'
});
// Short sector labels for filters and cards.
export const sectorLabel=Object.freeze({
 fr:{'transport-logistique':'Transport et logistique',mines:'Mines',education:'Éducation','finance-comptabilite':'Finance','commerce-distribution':'Commerce','services-entreprises':'Entreprises',culture:'Culture',administrations:'Administrations',industrie:'Industrie',immobilier:'Immobilier',agriculture:'Agriculture','btp-infrastructures':'BTP et infrastructures',sante:'Santé'},
 en:{'transport-logistique':'Transport and logistics',mines:'Mining',education:'Education','finance-comptabilite':'Finance','commerce-distribution':'Retail','services-entreprises':'Businesses',culture:'Culture',administrations:'Public administration',industrie:'Industry',immobilier:'Real estate',agriculture:'Agriculture','btp-infrastructures':'Construction and infrastructure',sante:'Healthcare'}
});
// Old homepage anchors moved to dedicated pages: links are rewritten and old shared links redirected.
export const movedAnchors=Object.freeze({
 fr:{apropos:'/a-propos.html',approche:'/a-propos.html',references:'/a-propos.html',carriere:'/a-propos.html',institutions:'/a-propos.html',offres:'/expertises.html',accompagnement:'/expertises.html',technologies:'/expertises.html','expertise-groups':'/expertises.html'},
 en:{apropos:'/about.html',approche:'/about.html',references:'/about.html',carriere:'/about.html',institutions:'/about.html',offres:'/expertise.html',accompagnement:'/expertise.html',technologies:'/expertise.html','expertise-groups':'/expertise.html'}
});
