const assert=require("node:assert/strict"),C=require("../dist/betting-studio-core.js");
const db=C.empty();assert.equal(Object.keys(db).length,13);
const cases=[
["1X2","A",0,1.85,200,"FULL","","",1,1,2,1,170,-200],
["AH","A",-.25,1.95,150,"FULL",0,1,1,1,2,1,142.5,-75],
["OU","OVER",2.25,1.9,250,"FULL",0,1,1,1,2,1,225,-125],
["DC","1X",0,1.4,100,"FULL","","",1,1,2,1,40,40],
["AH","A",-.5,1.9,100,"REMAINING",0,1,1,1,2,1,90,90],
["AH","A",-1.5,1.87,120,"FULL","","",28,23,25,23,104.4,104.4],
["OU","OVER",44.5,1.8,180,"FULL",10,8,23,22,22,24,144,144],
["1X2","A",0,1.75,130,"FULL",0,0,6,4,6,4,97.5,97.5],
["AH","B",1.5,1.88,90,"FULL",1,1,6,3,null,null,null,-90],
["OU","UNDER",48.5,1.92,110,"FULL","","",25,22,25,22,101.2,101.2],
["1X2","X",0,3.2,75,"FULL","","",1,2,1,1,165,-75],
["1X2","A",0,1.62,95,"FULL","","","","",null,null,null,null],
["1X2","B",0,2,80,"FULL","","",1,1,2,1,-80,-80],
["AH","A",-1,1.9,100,"FULL","","",1,1,2,1,0,-100],
["OU","UNDER",2.25,1.9,160,"FULL","","",1,1,2,1,-160,72]];
const eq=(actual,expected)=>expected===null?assert.equal(actual,null):assert.ok(Math.abs(actual-expected)<1e-8);
for(const [i,[m,p,l,o,s,rule,la,lb,a,b,fa,fb,real,sim]] of cases.entries()){const r=Array(46).fill("");Object.assign(r,{1:"M"+i,12:"FT",13:m,14:p,15:String(l),18:String(o),19:String(s),20:"THB",21:rule,22:"ACTIVE",9:String(la),10:String(lb),25:String(a),26:String(b)});db["SCORE DB"].push(["","M"+i,"FT",String(fa??""),String(fb??""),fa===null?"LIVE":"FINAL","","","",fa===null?"PENDING":"OK",""]);const result=C.ledger(db,r);eq(result.actual,real);eq(result.sim,sim);}
const mh=C.schemas["MATCH DB"].headers,r=Array(mh.length).fill("");Object.assign(r,{0:"M1",3:"football",10:"A",11:"B"});assert.deepEqual(C.preview("MATCH DB",[mh,r,r],C.empty()).map(x=>x.status),["READY","DUPLICATE"]);
assert.deepEqual(C.parseCSV(C.csv([["a","x,y","ข้อความ\nสอง"]])),[["a","x,y","ข้อความ\nสอง"]]);
const h=C.schemas["ATM DB"].headers,card=Array(h.length).fill("");card[0]="C1";card[1]="B1";assert.equal(C.preview("ATM DB",[h,card],C.empty())[0].status,"ERROR");
console.log("PASS: 15 Rev37 reference cases, CSV round trip, schema count, deduplication and parent ID validation");