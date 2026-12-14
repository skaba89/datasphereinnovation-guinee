// Illustrated landscapes of the public website (V363): original drawings, written here as code.
// One light (low sun, from the left), one palette (violet dusk, gold), six depth layers. No filter, no script, no text.
const n=value=>Math.round(value*10)/10;
const G='#C6A467',GL='#E9D2A0',GD='#94733A',INK='#1E0630';
const at=(x,y,s,body,flip=false)=>'<g transform="translate('+n(x)+' '+n(y)+') scale('+(flip?-s:s)+' '+s+')">'+body+'</g>';
const p=(d,fill,extra='')=>'<path d="'+d+'" fill="'+fill+'"'+extra+'/>';
const r=(x,y,w,h,fill,extra='')=>'<rect x="'+n(x)+'" y="'+n(y)+'" width="'+n(w)+'" height="'+n(h)+'" fill="'+fill+'"'+extra+'/>';
const line=(d,stroke,width,extra='')=>'<path d="'+d+'" fill="none" stroke="'+stroke+'" stroke-width="'+width+'"'+extra+'/>';
const c=(x,y,radius,fill,extra='')=>'<circle cx="'+n(x)+'" cy="'+n(y)+'" r="'+n(radius)+'" fill="'+fill+'"'+extra+'/>';
const range=(count,fn)=>Array.from({length:count},(_,i)=>fn(i)).join('');
const gradient=(id,stops,attrs='x1="0" y1="0" x2="0" y2="1"')=>'<linearGradient id="'+id+'" '+attrs+'>'+stops.map(([o,color])=>'<stop offset="'+o+'" stop-color="'+color+'"/>').join('')+'</linearGradient>';

// Sky, sun and the flat-topped plateaus of inland Guinea.
function sky(w,h,horizon,sun){
 return '<defs>'+gradient('s',[[0,'#250538'],[.45,'#4B1672'],[.78,'#8A3F86'],[1,'#E0A06A']])+gradient('g',[[0,'#3A1150'],[1,'#1E0630']])+gradient('b',[[0,'#E4C88F'],[1,'#B08A48']])+gradient('w',[[0,'#B5688A'],[1,'#4B1C6B']])+'</defs>'+
  r(0,0,w,horizon+40,'url(#s)')+c(sun,horizon-46,150,'#F2C583',' opacity=".16"')+c(sun,horizon-46,96,'#F6D195',' opacity=".28"')+c(sun,horizon-46,56,'#FBE3B4');
}
function plateaus(w,y,fill,light,shift,height,step){
 let d='M0 '+(y+60)+'V'+y,rim='';
 for(let x=-shift;x<w;x+=step){const k=1+((x+shift)/step%3)*.28,top=y-height*k,a=x+step*.16,b=x+step*(.5+.1*((x+shift)/step%2));
  d+='L'+n(a-step*.1)+' '+n(y-height*.18)+'L'+n(a)+' '+n(top+6)+'Q'+n(a+8)+' '+n(top)+' '+n(a+22)+' '+n(top)+'L'+n(b)+' '+n(top+3)+'L'+n(b+step*.07)+' '+n(top+height*.5)+'L'+n(b+step*.24)+' '+n(y-height*.12);
  rim+='M'+n(a)+' '+n(top+6)+'Q'+n(a+8)+' '+n(top)+' '+n(a+22)+' '+n(top)+'L'+n(b)+' '+n(top+3);}
 return p(d+'L'+w+' '+y+'V'+(y+60)+'Z',fill)+line(rim,light,2.5,' stroke-linecap="round" opacity=".7"');
}
const hill=(w,y,fill,a,b)=>p('M0 '+(y+a)+'C'+n(w*.2)+' '+(y-b)+' '+n(w*.34)+' '+(y+b)+' '+n(w*.52)+' '+y+'S'+n(w*.84)+' '+(y-a)+' '+w+' '+(y+b)+'V2000H0Z',fill);

// Objects. Each one is drawn at its own size, its base on y=0, and placed with at().
function wheel(x,y,radius){
 return c(x,y,radius,'#12031C')+'<circle cx="'+x+'" cy="'+y+'" r="'+(radius-4)+'" fill="none" stroke="#3B2348" stroke-width="7" stroke-dasharray="9 7"/>'+c(x,y,radius*.7,'#1F0B2C')+c(x,y,radius*.5,GD)+c(x-2,y-2,radius*.43,G)+c(x,y,radius*.2,'#4A2F14')+
  range(8,i=>c(x+Math.cos(i*Math.PI/4)*radius*.33,y+Math.sin(i*Math.PI/4)*radius*.33,radius*.045,'#6B4E20'));
}
// Haul truck, facing left, 540 x 330.
export function truck(){
 const load='M196 -292C214 -330 252 -322 272 -344C300 -372 338 -356 358 -366C392 -380 420 -344 446 -338C474 -330 494 -306 508 -286Z';
 return '<ellipse cx="290" cy="0" rx="300" ry="17" fill="#0E0217" opacity=".6"/>'+
  p('M70 -150L210 -150L232 -124H470L482 -84H70Z','#5C431C')+p('M232 -124H470L473 -114H236Z',GD)+p('M372 -124L392 -178H420L436 -124Z','#5C431C')+r(236,-120,84,50,'#6B4E20',' rx="9"')+r(236,-120,84,15,GD,' rx="7"')+
  p(load,'#8E4332')+p('M196 -292C214 -330 252 -322 272 -344C300 -372 338 -356 358 -366C344 -340 300 -338 284 -312C262 -304 236 -306 222 -290Z','#D08A5E')+
  // Dump body with its canopy over the cab.
  p('M44 -290L190 -298L512 -288L540 -272L462 -160L236 -132L200 -236L48 -272Z','url(#b)')+p('M462 -160L236 -132L226 -160L478 -184Z',GD)+p('M44 -290L190 -298L512 -288L540 -272L532 -268L190 -282L46 -274Z',GL)+p('M48 -272L200 -236L205 -222L52 -264Z','#6B4E20')+
  range(5,i=>{const x=262+i*50;return p('M'+x+' -280L'+(x+13)+' -280L'+(x+7-i*2)+' '+(-143-i*6)+'L'+(x-5-i*2)+' '+(-142-i*6)+'Z','#A07D3E')+p('M'+x+' -280h4l'+(-6-i*2)+' '+(137-i*6)+'h-4Z',GL);})+
  // Cab, deck, guard rail, radiator and ladder.
  p('M92 -232L178 -226V-152H84Z','#F3EADB')+p('M150 -228L178 -226V-152H150Z','#C9B79F')+p('M99 -222L142 -220V-182H92Z','#3C1A58')+p('M99 -222L118 -221L104 -182H92Z','#8F6BB0')+r(153,-218,19,38,'#3C1A58')+
  r(30,-154,186,9,GL)+r(30,-146,186,6,GD)+line('M34 -154V-184H84M34 -169H84M59 -184V-154',GL,4)+
  p('M34 -140H108V-74H40Z',G)+p('M34 -140H48L52 -74H40Z',GL)+r(54,-130,46,44,'#2A1038',' rx="3"')+range(5,i=>r(58,-126+i*8,38,3,'#6B4E20'))+
  r(20,-80,108,20,'#2A1038',' rx="4"')+c(32,-96,8,'#FFF1CC')+
  line('M186 -146L206 -74M200 -146L220 -74M189 -130H204M193 -114H209M198 -98H213',GL,3.5)+
  wheel(142,-56,56)+wheel(404,-62,62);
}
function wagon(x,loaded=true){return (loaded?p('M'+(x+8)+' -46Q'+(x+40)+' -66 '+(x+82)+' -46Z','#B0603F'):'')+p('M'+x+' -48H'+(x+90)+'L'+(x+82)+' -14H'+(x+8)+'Z',G)+p('M'+x+' -48H'+(x+90)+'l-1 5H'+(x+1)+'Z',GL)+range(3,i=>r(x+22+i*22,-43,4,28,GD))+c(x+22,-8,8,INK)+c(x+68,-8,8,INK)+r(x+84,-18,14,4,INK);}
export function train(wagons=6){
 const x=118;
 return p('M0 -14V-40Q4 -56 24 -58H50V-74H104V-14Z','#F3EADB')+p('M56 -68H76V-48H56ZM82 -68H98V-48H82Z','#3C1A58')+r(0,-34,104,9,G)+r(0,-16,108,8,INK)+c(20,-8,8,INK)+c(44,-8,8,INK)+c(84,-8,8,INK)+c(4,-42,4,'#FFF1CC')+range(wagons,i=>wagon(x+i*98));
}
export function ship(){
 return p('M0 -44H470L440 0H36Z','#2A0B40')+p('M0 -44H470L466 -38H4Z',G)+p('M16 -18H454L440 0H36Z','#8E4332')+r(382,-128,58,84,'#F3EADB')+r(424,-128,16,84,'#C9B79F')+range(4,i=>r(388,-120+i*18,32,7,'#3C1A58'))+r(398,-150,20,24,G)+
  range(6,i=>range(1+(i*7+2)%3,k=>r(38+i*55,-66-k*22,50,20,[G,'#8E4332','#7A4AA5','#E9D2A0'][(i+k*2)%4])+range(5,j=>r(44+i*55+j*9,-63-k*22,2,14,'#1E0630',' opacity=".35"'))));
}
export function crane(){
 return line('M30 0V-250M110 0V-250M30 -110H110M30 -110L110 -250M110 -110L30 -250',G,8)+r(14,-262,112,14,GL)+line('M-190 -262H210',G,9)+line('M70 -330L-180 -264M70 -330L200 -264M50 -262L70 -330L92 -262',GL,4)+r(60,-250,34,24,'#F3EADB')+line('M-120 -258V-150M-96 -258V-150',GL,2.5)+r(-134,-150,52,20,'#8E4332');
}
function tower(x,w,h,tone,seed){
 const cols=Math.floor((w-12)/16),rows=Math.floor((h-18)/22);
 return r(x,-h,w,h,tone)+r(x,-h,4,h,'#B98BB0',' opacity=".55"')+range(rows,j=>range(cols,i=>r(x+10+i*16,-h+12+j*22,8,11,(i*5+j*3+seed)%4===0?'#FBE3B4':'#5B2A7C',(i*5+j*3+seed)%4===0?'':' opacity=".8"')));
}
export function city(w){
 const set=[[92,150],[70,220],[110,118],[64,262],[96,182],[120,132],[74,236],[88,160],[104,204],[60,124]];let x=0,out='';
 for(let i=0;x<w;i++){const [a,h]=set[i%set.length];out+=tower(x,a,h,i%2?'#2B0B42':'#35104F',i);x+=a+(i%3?4:26);}
 return out;
}
export function palm(h=170){
 return line('M0 0C10 '+(-h*.4)+' -6 '+(-h*.7)+' 8 '+(-h),'#16041F',9,' stroke-linecap="round"')+[[-74,-6],[-58,-40],[-22,-56],[24,-58],[62,-38],[78,-2],[-56,30],[60,34]].map(([x,y])=>p('M8 '+(-h)+'Q'+n(8+x*.5)+' '+n(-h+y-18)+' '+(8+x)+' '+(-h+y+18)+'Q'+n(8+x*.5)+' '+n(-h+y+4)+' 8 '+(-h)+'Z','#16041F')).join('');
}
function pylon(){return line('M-34 0L-9 -230M34 0L9 -230M-9 -230L0 -262L9 -230M-28 -56L22 -110M28 -56L-22 -110M-20 -118L14 -172M20 -118L-14 -172M-62 -196H62M-48 -158H48M-9 -230L-62 -196M9 -230L62 -196',G,4);}
function institution(){
 return r(-260,-20,520,20,'#8F6BB0')+r(-236,-40,472,20,'#F3EADB')+r(-206,-176,412,136,'#4B1C6B')+range(7,i=>r(-196+i*62,-176,20,136,'#F3EADB')+r(-182+i*62,-176,6,136,'#C9B79F'))+r(-222,-196,444,22,'#F3EADB')+p('M-222 -196L0 -272L222 -196Z',G)+p('M-176 -202L0 -262L176 -202Z','#4B1C6B')+c(0,-224,13,GL)+line('M0 -272V-350',GL,5)+p('M2 -350Q34 -362 66 -346V-308Q34 -322 2 -310Z',G);
}
function plant(){
 return p('M0 0V-110L60 -150V-110L120 -150V-110L180 -150V-110L240 -150V0Z','#35104F')+line('M0 -110L60 -150V-110L120 -150V-110L180 -150V-110L240 -150',GL,4)+range(5,i=>r(18+i*44,-76,28,30,'#FBE3B4',i%2?' opacity=".9"':' opacity=".35"'))+
  [[290,250],[340,210]].map(([x,h])=>p('M'+x+' 0L'+(x+6)+' '+(-h)+'h22L'+(x+34)+' 0Z','#4B1C6B')+r(x+5,-h+18,24,12,G)+p('M'+x+' 0L'+(x+6)+' '+(-h)+'h5L'+(x+9)+' 0Z','#B98BB0')).join('')+
  [400,486,572].map(x=>r(x,-128,76,128,G)+r(x,-128,14,128,GL)+r(x+60,-128,16,128,GD)+'<ellipse cx="'+(x+38)+'" cy="-128" rx="38" ry="12" fill="'+GL+'"/>'+line('M'+x+' -84H'+(x+76)+'M'+x+' -42H'+(x+76),GD,3)).join('')+line('M240 -60H400M476 -104H486M562 -104H572',GL,7);
}
// Mast, school, clinic, drums, market, warehouse, houses, bank and office front.
const mast=(h)=>line('M-46 0L-7 '+(-h)+'M46 0L7 '+(-h)+range(6,i=>{const y=-h*i/6,a=46-39*i/6,b=46-39*(i+1)/6,z=-h*(i+1)/6;return 'M'+n(-a)+' '+n(y)+'L'+n(b)+' '+n(z)+'M'+n(a)+' '+n(y)+'L'+n(-b)+' '+n(z);}),G,5)+line('M0 '+(-h)+'v-40',GL,4)+c(0,-h-44,6,'#FFF1CC')+[-1,1].map(k=>r(k*14-5,-h+6,10,46,'#F3EADB')+c(k*26,-h+86,19,'#F3EADB')+c(k*22,-h+86,12,'#C9B79F')).join('')+[34,58,82].map(q=>line('M'+(-q)+' '+(-h-44-q*.5)+'A'+q+' '+q+' 0 0 0 '+(-q)+' '+(-h-44+q*.5)+'M'+q+' '+(-h-44-q*.5)+'A'+q+' '+q+' 0 0 1 '+q+' '+(-h-44+q*.5),GL,4,' opacity=".6" stroke-linecap="round"')).join('');
const block=(w,h,wall,roof,doors)=>r(0,-h,w,h,wall)+r(w*.9,-h,w*.1,h,'#C9B79F')+p('M-18 '+(-h)+'L22 '+(-h-46)+'H'+(w-22)+'L'+(w+18)+' '+(-h)+'Z',roof)+p('M-18 '+(-h)+'L22 '+(-h-46)+'H'+(w*.3)+'L'+(w*.22)+' '+(-h)+'Z','#D08A5E')+range(doors,i=>r(22+i*(w-44)/doors,-h+26,(w-44)/doors-18,h*.42,'#3C1A58')+r(22+i*(w-44)/doors,-h+26,8,h*.42,'#FBE3B4'));
const drum=()=>p('M-62 -190Q-58 -110 -22 -84L-34 0H34L22 -84Q58 -110 62 -190Z','url(#b)')+p('M-62 -190Q-58 -110 -22 -84L-34 0H-16L-8 -84Q-34 -120 -36 -190Z',GL)+range(7,i=>line('M'+(-56+i*18.5)+' -186L'+n(-44+i*14.6)+' -122','#6B4E20',3)+line('M'+(-47+i*18.5)+' -186L'+n(-44+i*14.6)+' -122','#6B4E20',3))+'<ellipse cx="0" cy="-190" rx="64" ry="17" fill="#F3EADB"/><ellipse cx="0" cy="-189" rx="46" ry="11" fill="#D9C3A3"/>'+line('M-21 -84H21',GD,7);
const stall=(tone,i)=>line('M6 0V-120M174 0V-120',GL,6)+range(6,k=>p('M'+(k*30)+' -150h30v34q-15 16 -30 0Z',k%2?'#F3EADB':tone))+r(10,-52,160,52,'#4B1C6B')+r(4,-58,172,10,GL)+range(5,k=>c(32+k*29,-68,13,[G,'#D08A5E','#8E4332'][(k+i)%3]));
const lorry=()=>r(84,-150,250,120,'#F3EADB')+r(84,-150,250,12,'#fff')+r(314,-150,20,120,'#C9B79F')+r(84,-70,250,14,G)+p('M0 -30V-76L22 -118H76V-30Z',G)+p('M10 -78L28 -110H58V-78Z','#3C1A58')+r(0,-34,334,10,INK)+[38,232,290].map(x=>c(x,-18,20,'#12031C')+c(x,-18,9,G)).join('');
const bank=()=>r(-190,-14,380,14,'#8F6BB0')+r(-170,-210,340,196,'#F3EADB')+r(140,-210,30,196,'#C9B79F')+r(-186,-232,372,24,G)+range(4,i=>r(-146+i*80,-184,44,60,i%2?'#FBE3B4':'#3C1A58'))+r(-40,-104,80,90,'#3C1A58')+line('M0 -104V-14',GL,3)+[-146,94].map(x=>r(x,-104,52,60,'#3C1A58')).join('')+c(0,-272,36,G)+c(-3,-275,30,GL)+c(0,-272,19,G);
const office=()=>r(0,-330,520,330,'#2B0B42')+r(0,-330,520,12,G)+range(5,j=>range(8,i=>r(18+i*62,-304+j*62,50,46,(i*3+j*5)%4<2?'#FBE3B4':'#5B2A7C')+((i*3+j*5)%4===0?c(43+i*62,-278+j*62,8,'#3C1A58')+p('M'+(29+i*62)+' '+(-258+j*62)+'q14 -18 28 0Z','#3C1A58'):'')));
// Stepped walls of an open pit, seen from the haul road.
function pit(x,y,w,steps,h){
 return range(steps,i=>{const inset=(steps-1-i)*w*.05,top=y+i*h;return p('M'+n(x+inset)+' '+(top+h+3)+'L'+n(x+inset+26)+' '+top+'H2000V'+(top+h+3)+'Z',['#5A2568','#4E1E60','#431857','#39124D','#300D43'][i%5])+line('M'+n(x+inset+26)+' '+top+'H2000',['#C98A72','#B27578','#95607C','#7C4C7C','#643B76'][i%5],3);});
}
const rocks=(list)=>list.map(([x,y,s])=>at(x,y,s,p('M0 0L10 -22L34 -30L58 -18L66 0Z','#12031C')+p('M0 0L10 -22L34 -30L26 -12Z','#5A2568'))).join('');
const svg=(w,h,body,align='xMidYMax')=>'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 '+w+' '+h+'" width="'+w+'" height="'+h+'" preserveAspectRatio="'+align+' slice">'+body+'</svg>\n';

const W=1600;
function banner(objects,{sun=1120,horizon=330,ground='url(#g)',far=true}={}){
 return svg(W,480,sky(W,480,horizon,sun)+(far?plateaus(W,horizon,'#8C4A8E','#E7B08A',130,62,420):'')+plateaus(W,horizon+22,'#5F2A78','#B9739A',300,44,520)+objects(horizon,ground));
}
const road=(y,fill)=>hill(W,y,fill,10,8);
// The three names of the same truck, and the single identifier painted on it. Text is drawn twice: wide and narrow screens.
const tag=(x,y,w,who,id,to,big,tx=x+w/2)=>{const [k,a,b]=big?[102,32,40]:[70,18,26];
 return line('M'+(x+w/2)+' '+(y+k)+'v30L'+tx+' '+to,'#FFF6E4',big?3:2)+c(tx,to,big?9:7,'#FFF6E4')+r(x,y,w,k,'#FFF6E4',' rx="6"')+
  '<text x="'+(x+18)+'" y="'+(y+(big?38:27))+'" font-size="'+a+'" fill="#574A66">'+who+'</text><text x="'+(x+18)+'" y="'+(y+(big?82:56))+'" font-size="'+b+'" font-weight="700" fill="#250538">'+id+'</text>';};
export function homeScene(sources,one,label){
 const [[a,b],[d,e],[f,g]]=sources;
 const plate='<g transform="translate(1262 560)"><rect width="176" height="62" rx="6" fill="#250538"/><text x="88" y="45" font-size="42" font-weight="700" fill="#E9D2A0" text-anchor="middle">'+one+'</text></g>';
 return scenes.accueil().replace('<svg ','<svg class="hero-scene" role="img" aria-label="'+label+'" ').replace('</svg>\n',plate+
  '<g class="tags-wide">'+tag(985,272,172,d,e,690,false)+tag(1175,212,172,a,b,700,false)+tag(1365,272,190,f,g,520,false)+'</g>'+
  '<g class="tags-narrow">'+tag(712,250,262,d,e,690,true,1010)+tag(992,110,262,a,b,700,true,1210)+tag(1272,250,310,f,g,520,true)+'</g></svg>');
}
export const scenes=Object.freeze({
 // First screen of the home pages: tall, the truck on the right, calm sky on the left for the title.
 accueil:()=>svg(1600,900,sky(1600,900,560,792)+plateaus(1600,560,'#94508F','#EDB98D',60,96,430)+plateaus(1600,590,'#6B3080','#C07D9C',250,66,560)+
  at(70,640,.62,train(8))+line('M0 641H1000','#E9D2A0',2.5,' opacity=".55"')+p('M0 642H1600V900H0Z','#4A1B62')+pit(1010,520,600,5,30)+
  hill(1600,690,'#33104A',12,16)+[[150,700,.55],[196,704,.42],[520,700,.5]].map(([x,y,s])=>at(x,y,s,palm())).join('')+
  p('M0 770C420 736 900 752 1600 742V900H0Z','url(#g)')+line('M0 812C460 786 980 800 1600 790M0 858C520 836 1040 846 1600 838','#5A2568',5,' opacity=".8"')+
  at(892,834,1.16,truck())+rocks([[60,884,1],[720,892,.8],[800,886,.5],[1530,892,.9]]),'xMaxYMax'),
 mines:()=>banner((h,g)=>pit(760,h-74,700,5,26)+road(h+62,g)+at(1000,h+126,.66,truck())+rocks([[420,h+132,.8],[930,h+136,.5]])),
 route:()=>banner((h,g)=>at(820,h+36,.8,train(7))+line('M0 '+(h+37)+'H1600',GL,2.5)+road(h+44,g)+at(1480,h+64,.8,palm())+at(760,h+60,.6,palm())+p('M900 480C1010 420 1180 400 1600 396V480Z','#4B1C6B')+line('M1120 478C1250 440 1400 430 1600 428',GL,5,' stroke-dasharray="40 26"')),
 port:()=>banner((h)=>r(0,h+10,W,170,'url(#w)')+range(9,i=>line('M'+(560+i*118)+' '+(h+60+(i*37)%70)+'h'+(50+(i*23)%60),'#F2C583',3,' opacity=".45"'))+at(1010,h+78,.92,ship())+at(1490,h+92,.95,crane())+p('M1380 '+(h+90)+'H1600V480H1340Z','#1E0630')+line('M1380 '+(h+90)+'H1600',GL,4),{sun:860}),
 usine:()=>banner((h,g)=>road(h+40,'#33104A')+at(880,h+76,1.02,plant())+road(h+84,g)+at(1560,h+96,.8,palm())),
 chantier:()=>banner((h,g)=>at(820,h+50,.8,city(760))+at(1190,h+62,1.0,crane())+road(h+60,g)+rocks([[900,h+110,.8],[1440,h+116,.9]])),
 energie:()=>banner((h,g)=>road(h+40,'#33104A')+p('M1080 '+(h+90)+'L1130 '+(h-40)+'H1600V'+(h+90)+'Z','#C9B79F')+p('M1130 '+(h-40)+'H1600V'+(h-30)+'H1126Z','#F3EADB')+range(5,i=>p('M'+(1176+i*88)+' '+(h-26)+'h34l8 116h-50Z','#F0D9B4')+p('M'+(1182+i*88)+' '+(h-26)+'h9l-2 116h-12Z','#FFF6E4'))+road(h+84,g)+at(760,h+92,.95,pylon())+at(960,h+84,.7,pylon())+line('M701 '+(h-94)+'Q830 '+(h-28)+' 917 '+(h-53)+'M819 '+(h-94)+'Q920 '+(h-40)+' 1003 '+(h-53)+'Q1080 '+(h-30)+' 1160 '+(h-40),GL,2)),
 champs:()=>banner((h)=>p('M0 '+(h+14)+'H1600V480H0Z','#3A1150')+range(16,i=>p('M'+n(1180+(i-8)*26)+' '+(h+16)+'L'+n(1180+(i-8)*190)+' 480h84L'+n(1180+(i-8)*26+11)+' '+(h+16)+'Z',i%2?'#B08A48':'#6B4E20'))+line('M0 '+(h+15)+'H1600',GL,3)+at(840,h+24,.75,palm())+at(1440,h+22,.6,palm())+at(1490,h+24,.75,palm())+at(1290,h+34,.5,r(-60,-80,120,80,'#F3EADB')+p('M-84 -74L0 -140L84 -74Z','#8E4332')+r(-14,-44,28,44,'#3C1A58'))),
 ville:()=>banner((h,g)=>at(760,h+66,.96,city(880))+road(h+72,g)+at(730,h+96,.85,palm())+at(1330,h+92,.6,palm())),
 telecoms:()=>banner((h,g)=>road(h+40,'#33104A')+at(1240,h+96,1,mast(300))+at(900,h+60,.5,mast(300))+at(1500,h+92,.8,palm())+road(h+86,g)),
 ecole:()=>banner((h,g)=>road(h+60,g)+at(880,h+100,1,block(480,120,'#F3EADB','#8E4332',6))+at(830,h+104,.9,palm())+at(1440,h+104,.75,palm())+line('M1400 '+(h+102)+'V'+(h-130),GL,5)+p('M1402 '+(h-130)+'q36 -12 70 4v40q-34 -14 -70 0Z',G)),
 hopital:()=>banner((h,g)=>road(h+60,g)+at(860,h+100,1,r(0,-120,560,120,'#F3EADB')+r(180,-220,200,220,'#fff')+r(360,-220,20,220,'#C9B79F')+r(540,-120,20,120,'#C9B79F')+r(258,-196,44,14,G)+r(273,-211,14,44,G)+[0,1].map(k=>range(3,i=>r(22+k*376+i*52,-88,34,36,i%2?'#FBE3B4':'#3C1A58'))).join('')+range(4,i=>r(200+i*40,-142,26,26,i%3?'#3C1A58':'#FBE3B4'))+r(246,-70,68,70,'#3C1A58')+line('M280 -70V0',GL,3)+r(-12,-128,584,10,G))+at(1490,h+104,.8,palm())),
 culture:()=>banner((h,g)=>road(h+60,g)+at(1000,h+120,1.05,drum())+at(1190,h+128,1.4,drum())+at(1390,h+120,.95,drum())),
 commerce:()=>banner((h,g)=>road(h+50,g)+[['#8E4332',780],[G,990],['#7A4AA5',1200],['#8E4332',1410]].map(([tone,x],i)=>at(x,h+104,1,stall(tone,i))).join('')),
 entrepot:()=>banner((h,g)=>road(h+54,g)+at(1060,h+90,1,r(0,-170,560,170,'#4B1C6B')+p('M-16 -170L270 -230L580 -170Z',G)+p('M-16 -170L270 -230L290 -226L40 -170Z',GL)+range(4,i=>r(24+i*134,-112,104,112,'#F3EADB')+range(5,k=>r(24+i*134,-98+k*22,104,4,'#C9B79F'))))+at(760,h+124,.95,lorry())),
 maisons:()=>banner((h,g)=>road(h+56,g)+[[800,.7,'#F3EADB'],[985,.85,'#E9D2A0'],[1200,.95,'#F3EADB'],[1430,.8,'#E9D2A0']].map(([x,s,wall])=>at(x,h+100,s,block(200,120,wall,'#8E4332',3))).join('')+at(960,h+108,.8,palm())+at(1415,h+110,.9,palm())),
 banque:()=>banner((h,g)=>at(820,h+50,.5,city(1500))+road(h+58,g)+at(1190,h+104,1,bank())+at(900,h+112,.8,palm())+at(1480,h+112,.85,palm())),
 bureaux:()=>banner((h,g)=>at(760,h+56,.6,city(1300))+road(h+62,g)+at(960,h+104,.95,office())+at(930,h+112,.9,palm())),
 institution:()=>banner((h,g)=>at(820,h+50,.62,city(1260))+road(h+58,g)+at(1180,h+100,.98,institution())+at(850,h+112,.85,palm())+at(1510,h+112,.8,palm())),
 // Survey lines laid over the relief: the landscape becomes data.
 donnees:()=>banner((h,g)=>{const y=(i,j)=>h+44+j*30-Math.sin(i*.62+j*.5)*(26-j*3)-Math.cos(i*.27)*14,x=(i,j)=>620+i*(58+j*7)-j*46;
  return road(h+40,g)+range(5,j=>line('M'+range(19,i=>(i?'L':'')+n(x(i,j))+' '+n(y(i,j))),G,1.6,' opacity=".75"'))+range(19,i=>line('M'+range(5,j=>(j?'L':'')+n(x(i,j))+' '+n(y(i,j))),G,1.2,' opacity=".45"'))+range(19,i=>range(5,j=>(i*3+j*5)%4?'':c(x(i,j),y(i,j),4.5,GL)))+
   [[6,1,96],[10,2,150],[13,1,74],[15,3,120]].map(([i,j,t])=>line('M'+n(x(i,j))+' '+n(y(i,j))+'v-'+t,GL,3)+c(x(i,j),y(i,j)-t,11,G)+c(x(i,j),y(i,j)-t,5,'#FFF6E4')).join('');})
});
