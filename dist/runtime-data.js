/* Read current data on the same Site. Hosting may serve original static files before Worker routing. */
(()=>{'use strict';const nativeFetch=window.fetch.bind(window);window.fetch=function(input,init){let url;try{url=new URL(typeof input==='string'||input instanceof URL?input:input.url,window.location.href)}catch{return nativeFetch(input,init)}if(url.origin===window.location.origin&&!url.pathname.startsWith('/api/')&&/\.(?:json|json\.gz|csv)$/.test(url.pathname)){url.pathname='/api/data'+url.pathname;return nativeFetch(input instanceof Request?new Request(url,input):url,init)}return nativeFetch(input,init)}})();

// The retired host occurs as an opaque key in historical datasets. Never
// contact it. Public player links use a local ID, including old HTML templates.
(()=>{
 'use strict';
 const retired=url=>/(^|\.)tennisexplorer\.com\.?$/i.test(url.hostname);
 const next=window.fetch.bind(window);
 window.fetch=function(input,init){
  const url=new URL(typeof input==='string'||input instanceof URL?input:input.url,window.location.href);
  if(retired(url))return Promise.reject(new TypeError('Archive only'));
  return next(input,init);
 };
 window.rallybookArchiveKey=value=>/^rb:[a-z0-9-]+$/.test(value||'')?
  'https://www.tennisexplorer.com/player/'+value.slice(3)+'/':value;
 if(typeof document==='undefined'||typeof MutationObserver==='undefined')return;
 function relink(el){
  let url;
  try{url=new URL(el.getAttribute('href'),location.href)}catch{return}
  if(url.origin===location.origin&&['/player.html','/career.html','/surface-stats.html','/coverage.html'].includes(url.pathname)){
   const key=/^https?:\/\/(?:www\.)?tennisexplorer\.com\/player\/([a-z0-9-]+)\/?$/i.exec(url.searchParams.get('source'));
   if(key){url.searchParams.set('source','rb:'+key[1]);el.href=url.pathname+url.search}
   return;
  }
  if(!retired(url))return;
  const player=/^\/player\/([a-z0-9-]+)\/?$/i.exec(url.pathname);
  el.removeAttribute('target');
  if(player)el.href='/player.html?source=rb%3A'+player[1];
  else if(url.pathname.startsWith('/ranking/')){
   const tour=url.pathname.includes('wta-women')?'women':'men';
   el.href='/players.html?tour='+tour+'&type='+tour+'-'+(url.searchParams.get('t')==='doubles'?'doubles':'singles');
  }else{
   el.removeAttribute('href');
   el.title='ข้อมูลย้อนหลังในคลัง Rallybook';
   if(/^(?:TennisExplorer|ที่มา|ต้นทาง|ตรวจต้นทาง|ราคาตามต้นทาง|รายละเอียดต้นทาง|เปิดต้นทาง)(?:\s*↗)?$/i.test(el.textContent.trim()))el.textContent='คลัง Rallybook';
  }
 }
 const scan=node=>{
  if(node.nodeType!==1)return;
  if(node.matches('a[href],area[href]'))relink(node);
  for(const link of node.querySelectorAll('a[href*="tennisexplorer" i],area[href*="tennisexplorer" i]'))relink(link);
 };
 new MutationObserver(changes=>{
  for(const change of changes){
   if(change.type==='attributes')scan(change.target);
   else for(const node of change.addedNodes)scan(node);
  }
 }).observe(document.documentElement,{childList:true,subtree:true,attributes:true,attributeFilter:['href']});
 scan(document.documentElement);
})();
