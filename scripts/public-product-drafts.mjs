// Editorial proposals only; deliberately not imported by the public export.
const entries=[
 ['Gestion Scolaire Pro','Éducation','Gestion administrative, pédagogique et financière','Education','Administrative, academic and financial management'],
 ['Kora Finance','Finance','Facturation et pilotage financier','Finance','Invoicing and financial management'],
 ['MineFleet 360','Mines','Suivi de flotte et maintenance','Mining','Fleet monitoring and maintenance'],
 ['Tender360 Africa','Marchés','Analyse des dossiers et préparation des offres','Procurement','Tender review and bid preparation'],
 ['MakitiPlus','Commerce','Ventes, stocks et points de vente','Retail','Sales, inventory and point of sale'],
 ['GuineaCare','Santé','Gestion des processus hospitaliers','Healthcare','Hospital workflow management'],
 ['Agri360 Africa','Agriculture','Pilotage des activités agricoles','Agriculture','Agricultural operations management'],
 ['LogistiQ 360 Africa','Logistique','Pilotage du transport et de la logistique','Logistics','Transport and logistics management'],
 ['Adressage intelligent','Collectivités','Adressage et données territoriales','Local government','Addressing and territorial data'],
 ['CodeRoute Guinée','Mobilité','Préparation au code de la route','Mobility','Road rules training'],
 ['Rights360 Africa','Administration','Gestion des processus de droits','Administration','Rights management workflows']
];
export const productDrafts=Object.freeze(entries.map(([name,sector,benefit,sectorEn,benefitEn])=>Object.freeze({name,fr:Object.freeze({sector,benefit}),en:Object.freeze({sector:sectorEn,benefit:benefitEn}),availability:'UNVERIFIED',publication_authorized:false,public_demo:false})));
