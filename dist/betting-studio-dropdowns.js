/* Rev37 62 data-validation fields, derived from workbook XML; suggestions never restrict manual input. */
(function(root,factory){const api=factory();if(typeof module==="object"&&module.exports)module.exports=api;else root.BettingDropdowns=api;})(globalThis,function(){
const columns={
"MATCH DB":"A:ID B:DATE C:TIME D:SPORT E:COUNTRY F:LEAGUE G:ROUND H:GENDER I:PRIZE J:CURRENCY K:PLAYER_A L:PLAYER_B M:MATCH_STATUS N:MINUTE O:PERIOD P:SCORE Q:SCORE R:MATCH_NOTES S:RESULT_REASON T:RESULT_NOTES U:DATE V:TIME W:SOURCE X:QA Y:PERIOD",
"SCORE DB":"B:ID C:PERIOD D:SCORE E:SCORE F:SCORE_STATUS G:DATE H:TIME I:RESULT_NOTES J:READY",
"BET DB":"A:BET_ID B:ID C:WEB_ID D:SPORT E:DATE F:TIME G:PRELIVE H:MINUTE I:PERIOD J:SCORE K:SCORE L:LIVE_NOTES M:PERIOD N:MARKET O:SELECTION P:HANDICAP Q:ODDS_FMT R:ODDS S:DECIMAL_ODDS T:STAKE U:CURRENCY V:SETTLEMENT W:BET_STATUS Z:SCORE AA:SCORE AE:BANK_ID AF:BET_NOTES AG:QA"
};
const names="ID SPORT COUNTRY GENDER CURRENCY MATCH_STATUS SCORE_STATUS READY QA PRELIVE PERIOD SCORE MINUTE MARKET SELECTION HANDICAP ODDS_FMT ODDS DECIMAL_ODDS STAKE BET_STATUS SETTLEMENT SOURCE RESULT_REASON PRIZE BANK_ID WEB_ID DATE TIME LEAGUE ROUND PLAYER_A PLAYER_B MATCH_NOTES RESULT_NOTES LIVE_NOTES BET_NOTES BET_ID".split(" ");
const list=s=>s.split("|");
const defaults={
 SPORT:list("ฟุตบอล|บาสเกตบอล|เทนนิส|วอลเลย์บอล|แบดมินตัน|ปิงปอง|เบสบอล|ฮอกกี้|อีสปอร์ต|กีฬาอื่นๆ"),
 COUNTRY:list("ไทย|อังกฤษ|สหรัฐอเมริกา|ญี่ปุ่น|จีน|มาเลเซีย|ออสเตรเลีย|ฝรั่งเศส|สเปน|เยอรมนี"),
 GENDER:list("ชาย|หญิง|ผสม"),CURRENCY:list("THB|USD|EUR|GBP|CNY|JPY|AUD"),
 MATCH_STATUS:list("UPCOMING|CONFIRMED|LIVE|FINAL|POSTPONED|CANCELLED|WITHDRAWN|RETIRED"),
 SCORE_STATUS:list("UPCOMING|LIVE|FINAL|PENDING|POSTPONED|CANCELLED|RETIRED"),
 READY:list("OK|PENDING|HOLD|REVIEW|VOID"),QA:list("OK|CHECK|PENDING|NG"),PRELIVE:list("PRE|LIVE"),
 PERIOD:["FT","HT","1H","2H","Q1","Q2","Q3","Q4",...Array.from({length:5},(_,i)=>"SET"+(i+1)),...Array.from({length:15},(_,i)=>"GAME"+(i+1)),"OT","ET","PEN","MATCH"],
 SCORE:[...Array.from({length:31},(_,i)=>String(i)),"40","45","50","75","90","100","101","120","96"],
 MINUTE:list("0|5|10|15|20|30|40|42|45|60|75|80|90|120|48|18"),
 MARKET:list("1X2|DC|AH|OU|ML|DNB|HT/FT|BTTS|SET|QUARTER"),
 SELECTION:list("A|B|X|1|2|1X|X2|12|OVER|UNDER|YES|NO|HOME|AWAY|DRAW"),
 HANDICAP:["0",...Array.from({length:10},(_,i)=>String(-(i+1)/4)),...Array.from({length:10},(_,i)=>String((i+1)/4))],
 ODDS_FMT:list("DECIMAL|HK|MALAY|INDO|AMERICAN"),
 ODDS:list("1.5|1.6|1.7|1.75|1.8|1.85|1.88|1.9|1.94|2|2.1|2.25|2.5|3|4|5|1.95|1.4|0.9|1.87|1.92|3.2|1.62"),
 DECIMAL_ODDS:list("1.5|1.6|1.7|1.75|1.8|1.85|1.88|1.9|1.94|2|2.1|2.25|2.5|3|4|5|1.95|1.4|1.87|1.92|3.2|1.62"),
 STAKE:list("50|100|150|200|250|300|500|750|1000|1500|2000|5000|10000|120|180|130|90|110|75|95|80|160"),
 BET_STATUS:list("ACTIVE|SETTLED|VOID|CANCELLED|REFUND|PENDING"),SETTLEMENT:list("FULL|REMAINING"),
 SOURCE:list("Demo|Manual|CSV|Excel|Official|Other"),RESULT_REASON:list("ปกติ|บาดเจ็บ|ถอนตัว|เลื่อนแข่งขัน|ยกเลิก|อื่นๆ"),
 PRIZE:list("0|1000|5000|10000|25000|50000|100000|250000|1000000|1500000|800000|300000")};
function index(s){return [...s].reduce((n,c)=>n*26+c.charCodeAt(0)-64,0)-1;}
const maps=Object.fromEntries(Object.entries(columns).map(([t,m])=>[t,Object.fromEntries(m.split(" ").map(x=>{const [c,n]=x.split(":");return [index(c),n];}))]));
const clean=xs=>[...new Set(xs.map(x=>String(x??"").trim()).filter(Boolean))].slice(0,195);
function create(){return Object.fromEntries(names.map(n=>[n,(defaults[n]||[]).slice()]));}
function fromWorkbook(rows){const result=create();for(let j=0;j<names.length;j++){const values=clean(rows.slice(5,200).map(r=>r[j]));if(values.length)result[names[j]]=values;}return result;}
function options(t,j,lists,db){const n=maps[t]?.[j];if(!n)return [];const lookup={ID:"MATCH DB",BET_ID:"BET DB",WEB_ID:"WEB DB",BANK_ID:"BANK DB"}[n];return clean([...(lookup?(db[lookup]||[]).map(r=>r[0]):[]),...(lists[n]||[])]);}
return {maps,names,clean,create,fromWorkbook,options};
});