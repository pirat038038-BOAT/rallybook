import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import fs from 'node:fs';
const html=fs.readFileSync('dist/sports-research.html','utf8'),js=fs.readFileSync('dist/research-navigation.js','utf8');
function boot(url='https://example.test/sports-research.html?sport=tennis'){
 const location=new URL(url),handlers={};let scroll=null,changes=0;
 const element=(props={})=>{const attrs=new Map(),events={};return {hidden:false,open:false,dataset:{},textContent:'',classList:{toggle(){}},setAttribute:(k,v)=>attrs.set(k,v),removeAttribute:k=>attrs.delete(k),getAttribute:k=>attrs.get(k),addEventListener:(k,f)=>events[k]=f,fire:(k,e)=>events[k]?.(e),scrollIntoView(){scroll=this.id},...props}};
 const panels=[...html.matchAll(/id="(research-module-\d{2})" data-research-group="([a-z]+)"/g)].map(m=>element({id:m[1],dataset:{researchGroup:m[2]}}));
 const menus=[...html.matchAll(/data-research-menu="([a-z]+)"><summary>([^<]+)/g)].map(m=>element({dataset:{researchMenu:m[1]},querySelector:()=>({firstChild:{textContent:m[2]}})}));
 const sports=[...html.matchAll(/data-research-sport="([a-z]+)"/g)].map(m=>element({dataset:{researchSport:m[1]}}));
 const links=[...html.matchAll(/data-research-module="\d{2}" href="(#[^"]+)"/g)].map(m=>element({hash:m[1]}));
 const root=element({querySelectorAll:k=>({'[data-research-menu]':menus,'[data-research-sport]':sports,'[data-research-module]':links}[k])});
 const select=element({value:location.searchParams.get('sport')||'football',dispatchEvent(e){changes++;this.fire(e.type,e)}});
 const status=element(),name=element(),view=element();
 const doc={getElementById:k=>({'research-all':root,sport:select,'research-selected-sport':name,'research-sport-detail':status,'research-view-label':view}[k]),querySelectorAll:()=>panels};
 vm.runInNewContext(js,{document:doc,location,URL,Event,history:{replaceState:(_,__,u)=>{location.href=u.href}},window:{addEventListener:(k,f)=>handlers[k]=f}});
 return {panels,menus,sports,links,select,location,name,status,view,scroll:()=>scroll,changes:()=>changes,hash(h){location.hash=h;handlers.hashchange()}};
}
test('default opens performance and always retains scope',()=>{const t=boot();assert.equal(t.name.textContent,'เทนนิส');assert.ok(t.panels.filter(p=>!p.hidden).every(p=>['scope','performance'].includes(p.dataset.researchGroup)));assert.equal(t.panels.filter(p=>!p.hidden).length,10)});
test('deep link to model and all view',()=>{const t=boot('https://example.test/sports-research.html?sport=football#research-module-34');assert.equal(t.scroll(),'research-module-34');assert.equal(t.panels.filter(p=>!p.hidden).length,8);t.hash('#research-all');assert.equal(t.panels.filter(p=>!p.hidden).length,53)});
test('switch sport preserves the page and requests explicit load through existing scope change',()=>{const t=boot();let prevented=false;t.sports.find(a=>a.dataset.researchSport==='badminton').fire('click',{button:0,preventDefault(){prevented=true}});assert.ok(prevented);assert.equal(t.select.value,'badminton');assert.equal(t.changes(),1);assert.equal(t.location.searchParams.get('sport'),'badminton');assert.equal(t.scroll(),'research-module-01');assert.equal(t.name.textContent,'แบดมินตัน')});
test('category links and back navigation preserve sport scope',()=>{const t=boot();t.hash('#research-module-48');assert.equal(t.panels.filter(p=>!p.hidden).length,7);t.hash('#research-module-26');assert.equal(t.panels.filter(p=>!p.hidden).length,10);assert.equal(t.select.value,'tennis');assert.equal(t.changes(),0)});

const marker=js.indexOf('/* Module finder:');
const finderCode=js.slice(js.indexOf('const norm=',marker),js.indexOf("const query=document.getElementById('research-find-query')",marker));
const {findModules,validFavorites}=vm.runInNewContext(finderCode+'\n;({findModules,validFavorites})');
const catalog=[{id:'01',title:'01 · ขอบเขตข้อมูล',short:'',group:'scope',groupLabel:'ขอบเขตข้อมูล'},{id:'03',title:'03 · Head to Head',short:'H2H',group:'performance',groupLabel:'ฟอร์มและการแข่งขัน'},{id:'34',title:'34 · Model Performance',short:'ความน่าเชื่อถือ',group:'models',groupLabel:'โมเดลและการทดสอบ'}];
const idsOf=r=>Array.from(r,x=>x.id);
test('finder supports Thai, English, numeric and combined queries',()=>{assert.deepEqual(idsOf(findModules(catalog,{query:'h2h'})),['03']);assert.deepEqual(idsOf(findModules(catalog,{query:'โมเดล performance'})),['34']);assert.deepEqual(idsOf(findModules(catalog,{query:'３４'})),['34']);assert.deepEqual(idsOf(findModules(catalog,{query:'ขอบเขต'})),['01']);assert.deepEqual(idsOf(findModules(catalog,{query:'unknown'})),[])});
test('finder filters category and favorite IDs together',()=>{assert.deepEqual(idsOf(findModules(catalog,{group:'models',favoritesOnly:true,favorites:['03','34']})),['34']);assert.deepEqual(idsOf(findModules(catalog,{favoritesOnly:true,favorites:[]})),[]);assert.equal(findModules(catalog).length,3)});
test('favorite storage validates IDs and rejects malformed data',()=>{assert.deepEqual(Array.from(validFavorites('["03","03","34","99",1]',catalog)),['03','34']);assert.deepEqual(Array.from(validFavorites('invalid',catalog)),[]);assert.deepEqual(Array.from(validFavorites('{}',catalog)),[])});
