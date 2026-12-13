// Téléphone : les modules empilent de nombreuses sections. Elles s’ouvrent une à une depuis leur titre ou la navigation.
// L’état est décidé au chargement ; élargir la fenêtre rouvre tout. Sans JavaScript, tout reste visible.
addEventListener('load',()=>{
 const narrow=matchMedia('(max-width:650px)'),sections=[...document.querySelectorAll('.workflow-section[id]')];
 if(!narrow.matches||sections.length<2)return;
 const buttons=new Map();
 function set(section,open){section.classList.toggle('section-closed',!open);buttons.get(section).setAttribute('aria-expanded',String(open))}
 for(const section of sections){
  const title=section.querySelector('h2');if(!title)continue;
  const button=document.createElement('button');button.type='button';button.className='section-toggle';button.append(...title.childNodes);title.append(button);
  let head=title;while(head.parentElement!==section)head=head.parentElement;head.classList.add('section-head');
  buttons.set(section,button);button.onclick=()=>set(section,section.classList.contains('section-closed'));
  set(section,'#'+section.id===location.hash);
 }
 function reveal(hash){const target=hash.length>1&&document.getElementById(decodeURIComponent(hash.slice(1))),section=target&&target.closest('.workflow-section');if(section&&buttons.has(section))set(section,true)}
 // Un clic ouvre la section tout de suite ; le hashchange du même clic arrive plus tard et ne doit pas la rouvrir.
 let clicked='';
 document.addEventListener('click',e=>{const link=e.target.closest('a[href^="#"]');if(link){clicked=link.hash;reveal(clicked)}});
 addEventListener('hashchange',()=>{if(location.hash!==clicked)reveal(location.hash);clicked=''});
 narrow.addEventListener('change',()=>{if(!narrow.matches)for(const section of buttons.keys())set(section,true)});
});
