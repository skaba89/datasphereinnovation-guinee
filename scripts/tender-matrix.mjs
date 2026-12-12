// Compliance matrix of the tender expertise page (V281). Every row is fictional and labelled as such.
export const tenderMatrix={
 fr:{title:'Exemple de matrice de conformité — données fictives',
  intro:'Cet exemple est entièrement fictif : il ne correspond à aucune consultation, aucun client ni aucune offre de DSIG. Il montre comment chaque exigence est reliée à un document, un responsable et un écart.',
  scroll:'Faites défiler le tableau horizontalement pour voir toutes les colonnes.',
  columns:['Exigence','Document','Statut','Responsable','Écart'],
  rows:[
   ['Architecture technique','Annexe A — dossier d’architecture','Conforme','Architecte solution','Aucun écart relevé','Joindre la version relue.'],
   ['Plan de formation','Annexe B — programme de formation','À compléter','Responsable formation','Durée des ateliers absente','Préciser les durées et les publics.'],
   ['Planning de livraison','Annexe C — calendrier détaillé','En cours de revue','Chef de projet','Jalon de recette à confirmer','Faire valider le jalon en interne.'],
   ['Attestations administratives','Dossier administratif','Manquant','Responsable administratif','Une attestation à renouveler','Demander la pièce à l’organisme émetteur.'],
   ['Bordereau des prix','Offre financière','En cours de revue','Responsable financier','Total à recontrôler','Effectuer une double vérification.']],
  actions:'Action suivante pour chaque exigence',
  stepsTitle:'Notre méthode d’accompagnement',
  steps:['Lecture du dossier de consultation et relevé des exigences.','Répartition des pièces, des responsables et des échéances.','Rédaction technique, planning et budget avec vos équipes.','Revue de conformité avant le dépôt.'],
  note:'Le soumissionnaire reste responsable de son offre et de son dépôt. Aucun résultat d’attribution n’est garanti.',
  cta:'Parler de mon dossier'},
 en:{title:'Illustrative compliance matrix — fictional data',
  intro:'This example is entirely fictional: it does not relate to any tender, client or bid of DSIG. It shows how each requirement is linked to a document, an owner and a gap.',
  scroll:'Scroll the table horizontally to see every column.',
  columns:['Requirement','Document','Status','Owner','Gap'],
  rows:[
   ['Technical architecture','Annex A — architecture file','Compliant','Solution architect','No gap identified','Attach the reviewed version.'],
   ['Training plan','Annex B — training programme','To complete','Training manager','Workshop duration missing','Specify durations and audiences.'],
   ['Delivery schedule','Annex C — detailed schedule','Under review','Project manager','Acceptance milestone to confirm','Have the milestone approved internally.'],
   ['Administrative certificates','Administrative file','Missing','Administration manager','One certificate to renew','Request the document from the issuing body.'],
   ['Price schedule','Financial bid','Under review','Finance manager','Total to be rechecked','Carry out a second check.']],
  actions:'Next action for each requirement',
  stepsTitle:'How we support you',
  steps:['Review of the tender documents and list of requirements.','Allocation of documents, owners and deadlines.','Technical writing, schedule and budget with your teams.','Compliance review before submission.'],
  note:'The bidder remains responsible for its bid and its submission. No award is guaranteed.',
  cta:'Discuss your tender'}
};
export const tenderMatrixCss='.corporate-expertise .tender-matrix{max-width:100%;min-width:0;margin-top:32px;color:#42566e;line-height:1.7}.corporate-expertise .tender-matrix h2,.corporate-expertise .tender-matrix h3{color:#08182f;line-height:1.35;overflow-wrap:anywhere}.corporate-expertise .tender-matrix h3{font-size:20px;margin:28px 0 12px}.corporate-expertise .tender-matrix ol{padding-left:22px}.tender-matrix-scroll{max-width:100%;overflow-x:auto;border:1px solid #dce5ef;border-radius:12px;background:#fff}.tender-matrix-scroll:focus-visible{outline:2px solid #1249a0;outline-offset:3px}.tender-matrix table{width:100%;min-width:760px;border-collapse:collapse;font-size:15px;line-height:1.5}.tender-matrix th,.tender-matrix td{padding:12px 16px;text-align:left;vertical-align:top}.tender-matrix tbody th,.tender-matrix tbody td{border-top:1px solid #dce5ef}.tender-matrix thead th{background:#08182f;color:#fff}.tender-matrix tbody th{color:#08182f}.tender-matrix dl{margin:0}.tender-matrix dt{color:#08182f;font-weight:700}.tender-matrix dd{margin:0 0 10px}.corporate-expertise .tender-matrix .btn{background:#006e69;color:#fff}.corporate-expertise .expertise-detail-hero .tag{color:#006e69}@media(min-width:960px){.tender-matrix .tender-matrix-hint{display:none}}';
export function renderTenderMatrix(lang,contactUrl,esc){
 const m=tenderMatrix[lang];
 return '<section class="sector-insight tender-matrix"><h2><span id="tender-matrix-title">'+esc(m.title)+'</span></h2><p>'+esc(m.intro)+'</p>'+
  '<p class="tender-matrix-hint">'+esc(m.scroll)+'</p><div class="tender-matrix-scroll" role="region" aria-labelledby="tender-matrix-title" tabindex="0"><table aria-labelledby="tender-matrix-title"><thead><tr>'+m.columns.map(column=>'<th scope="col">'+esc(column)+'</th>').join('')+'</tr></thead><tbody>'+
  m.rows.map(([requirement,...cells])=>'<tr><th scope="row">'+esc(requirement)+'</th>'+cells.slice(0,4).map(cell=>'<td>'+esc(cell)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'+
  '<h3>'+esc(m.actions)+'</h3><dl>'+m.rows.map(row=>'<dt>'+esc(row[0])+'</dt><dd>'+esc(row[5])+'</dd>').join('')+'</dl>'+
  '<h3>'+esc(m.stepsTitle)+'</h3><ol>'+m.steps.map(step=>'<li>'+esc(step)+'</li>').join('')+'</ol><p>'+esc(m.note)+'</p>'+
  '<p><a class="btn" href="'+esc(contactUrl)+'">'+esc(m.cta)+'</a></p></section>';
}
