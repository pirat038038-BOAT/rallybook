// Football-Data.co.uk domestic league results from user-selected CSV files.
// This provider is isolated: names must never join scheduled games or timestamped odds.
(function(root){
'use strict';
const provider='Football-Data.co.uk · ไฟล์ในเครื่อง';
const leagues={
 E0:['England','Premier League'],E1:['England','Championship'],
 D1:['Germany','Bundesliga'],I1:['Italy','Serie A'],SP1:['Spain','La Liga'],
 F1:['France','Ligue 1'],N1:['Netherlands','Eredivisie'],P1:['Portugal','Primeira Liga'],
 B1:['Belgium','Belgian Pro League'],T1:['Turkey','Süper Lig'],
 SC0:['Scotland','Scottish Premiership'],G1:['Greece','Super League Greece']
};
const mandatory=['Div','Date','HomeTeam','AwayTeam','FTHG','FTAG'];
const clean=s=>typeof s==='string'?s.trim():'';
const result=(a,b)=>a>b?'H':a<b?'A':'D';
const goal=v=>/^\d{1,2}$/.test(v)?Number(v):null;
const validName=s=>s.length>0&&s.length<=120&&/\p{L}/u.test(s)&&!/[\p{Cc}\p{Cf}<>\uFFFD]/u.test(s)&&!/^[-+=@]/.test(s);
const club=(country,name)=>JSON.stringify(['football-data.co.uk',country,name.toLowerCase()]);
function matchDay(value){
 const parts=/^(\d{1,2})\/(\d{1,2})\/(\d{2}|\d{4})$/.exec(value);
 if(!parts)return '';
 const [,day,month,yy]=parts;
 // The archive began in 1993. Older files have two-digit years.
 const year=yy.length===4?+yy:+yy>=93?1900+Number(yy):2000+Number(yy);
 if(year<1993)return '';
 const iso=year+'-'+month.padStart(2,'0')+'-'+day.padStart(2,'0');
 const t=Date.parse(iso);
 if(!Number.isFinite(t)||new Date(t).toISOString().slice(0,10)!==iso)return '';
 return iso;
}
function seasonOf(date,div){
 const year=Number(date.slice(0,4)),month=Number(date.slice(5,7));
 // The interrupted 2019-20 season spilled into July, and in Italy into 2 August.
 const extended=date.startsWith('2020-07-')||div==='I1'&&/^2020-08-0[12]$/.test(date);
 const start=month<7||extended?year-1:year;
 return start+'-'+String(start+1).slice(-2);
}
function price(v){
 if(!/^\d+(?:\.\d+)?$/.test(v))return null;
 const n=Number(v);
 return n>1&&n<100000?n:null;
}
function handicap(v){
 if(!/^[+-]?\d+(?:\.\d+)?$/.test(v))return null;
 const n=Number(v);
 return Math.abs(n)<=99&&Number.isInteger(n*4)?(n||0):null;
}
function prices(get){
 const out=[];
 for(const [prefix,phase,spread] of [['B365','archive','AHh'],['B365C','archiveClose','AHCh']]){
  function market(key,columns,line){
   const prices=columns.map(col=>price(get(prefix+col)));
   if(prices.includes(null)||key==='ah'&&line===null)return;
   out.push({market:key,period:'ft',unit:null,line,prices,phase,book:'Bet365',at:null});
  }
  market('1x2',['H','D','A'],null);
  market('ou',['>2.5','<2.5'],2.5);
  market('ah',['AHH','AHA'],handicap(get(spread)));
 }
 return out;
}
function parse(raw,fields,today){
 if(!raw||typeof raw!=='object'||Array.isArray(raw))return null;
 const get=k=>fields.has(k)&&Object.hasOwn(raw,fields.get(k))?clean(raw[fields.get(k)]):'';
 const div=get('Div'),date=matchDay(get('Date'));
 if(!Object.hasOwn(leagues,div)||!date||date>today)return null;
 const [country,league]=leagues[div];
 const name=k=>get(k).normalize('NFC').replace(/ +/g,' ');
 const a=name('HomeTeam'),b=name('AwayTeam');
 if(!validName(a)||!validName(b))return null;
 const ak=club(country,a),bk=club(country,b);
 if(ak===bk)return null;
 const h=goal(get('FTHG')),v=goal(get('FTAG'));
 if(h===null||v===null||get('FTR')&&get('FTR')!==result(h,v))return null;
 const p=goal(get('HTHG')),q=goal(get('HTAG'));
 // Regular-time league games only. An invalid half does not erase a valid final.
 const complete=p!==null&&q!==null&&p<=h&&q<=v&&(!get('HTR')||get('HTR')===result(p,q));
 const periods=complete?[[p,q],[h-p,v-q]]:[];
 const id=JSON.stringify([div,date,...[ak,bk].sort()]);
 return {provider,localArchive:true,id,date,time:'',start:'',a,b,ak,bk,home:'a',country,league,
  kind:'league',gender:'men',discipline:'teams',round:'',surface:'',season:seasonOf(date,div),
  group:JSON.stringify([country,league,'men','teams']),score:[h,v],periods,quotes:prices(get),
  detail:'วันที่ตามไฟล์ต้นทาง · ไม่มีเวลายืนยันการบันทึกราคา'};
}
function build(existing,files){
 // A file name is not evidence of the division, season, match or capture time.
 const seen=new Map();
 const today=new Date().toISOString().slice(0,10);
 let read=0,invalid=0,duplicates=0,conflicts=0;
 for(const file of files){
  if(!Array.isArray(file?.headers)||!Array.isArray(file.rows))throw Error('ไฟล์ฟุตบอลไม่มีหัวตารางหรือข้อมูล');
  const fields=new Map(file.headers.map(key=>[clean(key),key]));
  if(fields.size!==file.headers.length||fields.has('')||!mandatory.every(k=>fields.has(k)))
   throw Error('ตรวจหัวตาราง Football-Data.co.uk ต้องมี Div, Date, HomeTeam, AwayTeam, FTHG และ FTAG โดยไม่มีชื่อคอลัมน์ซ้ำ');
  for(const raw of file.rows){
   read++;
   const r=parse(raw,fields,today);
   if(!r){invalid++;continue}
   const prior=seen.get(r.id);
   if(!prior){seen.set(r.id,{row:r,n:1});continue}
   prior.n++;
   // A reversed venue or conflicting score/price quarantines every copy.
   if(prior.row&&JSON.stringify(prior.row)!==JSON.stringify(r))prior.row=null;
  }
 }
 const rows=[];
 for(const {row,n} of seen.values()){
  if(!row){conflicts+=n;continue}
  rows.push(row);duplicates+=n-1;
 }
 rows.sort((a,b)=>b.date.localeCompare(a.date)||a.id.localeCompare(b.id));
 const count=fn=>rows.reduce((n,r)=>n+Number(fn(r)),0);
 const summary=[
  ['ลีกที่มีผล',new Set(rows.map(r=>r.league)).size],
  ['ฤดูกาล',new Set(rows.map(r=>r.season)).size],
  ['มีสกอร์ทั้งสองครึ่ง',count(r=>r.periods.length===2)],
  ['มีราคา Bet365',count(r=>r.quotes.length>0)]
 ];
 for(const [phase,title] of [['archive','ชุดแรกในไฟล์'],['archiveClose','ราคาปิด']]){
  for(const [market,label] of [['1x2','1X2'],['ah','A/H'],['ou','O/U 2.5']])
   summary.push([title+' · '+label,count(r=>r.quotes.some(q=>q.phase===phase&&q.market===market))]);
 }
 summary.push(['แถวที่ข้อมูลนัดไม่ถูกต้องหรือไม่รองรับลีก',invalid],['แถวซ้ำที่ตัดออก',duplicates],['แถวขัดแย้งที่ตัดออก',conflicts]);
 return {provider,rows,read,rejected:read-rows.length,summary};
}
const api=Object.freeze({build});
if(typeof module!=='undefined'&&module.exports)module.exports=api;
else root.ResearchImportFootball=api;
})(typeof window!=='undefined'?window:globalThis);
