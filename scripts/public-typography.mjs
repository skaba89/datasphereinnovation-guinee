// Bounded heading sizes, no arbitrary CSS or remote fonts.
export const defaultTypography=Object.freeze({heroMobile:26,heroDesktop:36,h1Mobile:24,h1Desktop:28,h2Mobile:21,h2Desktop:26,h3Mobile:18,h3Desktop:20,h4Mobile:16,h4Desktop:17});
const ranges=Object.freeze({heroMobile:[24,32],heroDesktop:[28,44],h1Mobile:[22,28],h1Desktop:[24,36],h2Mobile:[20,26],h2Desktop:[22,32],h3Mobile:[17,22],h3Desktop:[18,26],h4Mobile:[16,20],h4Desktop:[16,22]});
export function requireTypography(input){
 const keys=Object.keys(defaultTypography);
 if(!input||typeof input!=='object'||Array.isArray(input)||Object.keys(input).length!==keys.length||!keys.every(k=>Object.hasOwn(input,k)&&Number.isInteger(input[k])&&input[k]>=ranges[k][0]&&input[k]<=ranges[k][1]))throw Error('Invalid public typography');
 for(const device of ['Mobile','Desktop']){
  const sizes=['hero','h1','h2','h3','h4'].map(k=>input[k+device]);
  if(sizes.some((n,i)=>i>0&&n>sizes[i-1]))throw Error('Invalid heading hierarchy');
 }
 for(const role of ['hero','h1','h2','h3','h4'])if(input[role+'Mobile']>input[role+'Desktop'])throw Error('Invalid responsive heading sizes');
 return Object.freeze(Object.fromEntries(keys.map(k=>[k,input[k]])));
}
export function typographyCss(input=defaultTypography){
 const t=requireTypography(input);
 const clamp=(role,vw)=>'clamp('+t[role+'Mobile']+'px,'+vw+'vw,'+t[role+'Desktop']+'px)';
 return 'body h1,body .sector-intro h1,body.corporate-expertise .expertise-detail-hero h1{font-size:'+clamp('h1',2.2)+';line-height:1.2;letter-spacing:-.025em}body.corporate-premium .hero h1{font-size:'+clamp('hero',2.8)+';line-height:1.18;letter-spacing:-.025em}body h2,body .sector-insight h2,body .sector-directory h2,body.corporate-premium .section h2,body.corporate-premium .about h2{font-size:'+clamp('h2',1.9)+';line-height:1.25;letter-spacing:-.02em}body h3,body.corporate-premium .corporate-pillar-grid h3,body.corporate-premium .corporate-institution>h3,body.corporate-premium .corporate-leadership>h3,body.corporate-premium .expertise-group>h3{font-size:'+clamp('h3',1.5)+';line-height:1.35}body h4,body.corporate-premium .corporate-leadership-grid h4,body.corporate-premium .corporate-institution-grid h4,body.corporate-premium .expertise-grid h4{font-size:'+clamp('h4',1.3)+';line-height:1.4}@media(max-width:480px){body h1,body .sector-intro h1,body.corporate-expertise .expertise-detail-hero h1{font-size:'+t.h1Mobile+'px}body.corporate-premium .hero h1{font-size:'+t.heroMobile+'px}}';
}
