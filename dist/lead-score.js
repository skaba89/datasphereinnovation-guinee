// V292: read-only view of the advisory lead score. Text nodes only; the server computes everything.
function leadScoreView(score,subject){
 const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n};
 if(!score.eligible)return el('small','lead-score-none',score.reason);
 const box=el('details','lead-score'),summary=el('summary','',score.score===null?'Score à établir':'Score '+score.score+'/100 · connu à '+score.documented+' %');
 summary.setAttribute('aria-label',(score.score===null?'Score à établir':'Score '+score.score+' sur 100, connu à '+score.documented+' %')+' pour '+subject+', détail du calcul');
 box.append(summary,el('p','lead-score-notice',score.notice),
  el('p','','Informations connues : '+score.documented+' %. Score possible si tout le reste est confirmé : '+score.potential+'/100.'));
 const list=(title,items,line)=>{
  if(!items.length)return;
  const ul=el('ul');for(const item of items){const li=el('li');li.append(el('strong','',line(item)),document.createTextNode(' '+item.reason));ul.append(li)}
  box.append(el('p','lead-score-title',title),ul);
 };
 list('Facteurs',score.factors,f=>f.label+' : '+f.points+'/'+f.max+'.');
 list('Informations manquantes',score.missing,m=>m.label+(m.max?' : '+m.max+' points possibles.':' :'));
 return box;
}
