// Run: node scripts/test-account-database.cjs
// Pure logic tests only; browser and security integration tests are separate.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const html = fs.readFileSync(path.join(__dirname, '../dist/account-database.html'), 'utf8');
const code = html.split('<script>')[1].split('</script>')[0];
new Function(code);
const core = code.slice(code.indexOf('const $='), code.indexOf('async function change('))
  .replace(/const permitted=.*?;\n/, 'const permitted=true;\n');
const run = new Function('assert', core + `
const d=fresh();validate(d);assert.ok(d.order);
const col={id:'custom_example',label:'Open date',type:'date',required:true};d.custom.bank.push(col);
moveColumn(d,'bank','provider',-1);assert.equal(orderedColumns('bank',d)[0][0],'provider');
assert.equal(orderedColumns('crypto',d)[0][0],'name');
assert.equal(validateCustomValue(col,'2024-02-29',true),'2024-02-29');
assert.throws(()=>validateCustomValue(col,'2026-02-29'));
assert.throws(()=>validateCustomValue(col,'',true));
assert.equal(validateCustomValue(col,'',false),'');
assert.throws(()=>validateCustomValue({type:'number',label:'n'},'1e3'));
assert.equal(validateCustomValue({type:'number',label:'n'},'-12.345'),'-12.345');
assert.throws(()=>validateCustomValue({type:'choice',choices:['A'],label:'c'},'B'));
assert.throws(()=>validateCustomValue({type:'email',label:'e'},'abc'));
assert.throws(()=>checkLabel('bank',d,'  ชื่อบัญชี  '));
assert.throws(()=>checkLabel('bank',d,'Password'));
assert.throws(()=>validate({...d,order:{bank:['name','name']}}));
d.accounts=[{id:'a',kind:'bank',name:'A',unit:'THB',opening:'10000'},{id:'b',kind:'bookmaker',name:'B',unit:'THB',opening:'0'}];
d.tx=[{id:'t',from:'a',to:'b',type:'transfer',amount:'3000',fee:'100',date:'2026-12-03'}];
validate(d);assert.equal(fmt(totals(d.accounts[0],d).balance,2),'69.00');assert.equal(fmt(totals(d.accounts[1],d).balance,2),'30.00');
`);
run(assert);
console.log('Account Database V1.1: pure logic tests passed');

const csvCore = core + code.slice(code.indexOf('// CSV utilities'),code.indexOf('function clearCsv()'));
new Function('assert', csvCore + "\nconst d=fresh();validate(d);let n=0;const gen=()=>String(++n);\nconst csv=parseCsv('\\uFEFFname,provider,unit,opening\\r\\n\"Test, A\",\"Bank \"\"A\"\"\",THB,100.00\\r\\n\"Multi\\nline\",Bank,THB,0\\r\\n');\nassert.equal(csv.headers[0],'name');assert.equal(csv.rows[0][1],'Bank \"A\"');assert.equal(csv.rows[1][0],'Multi\\nline');\nassert.throws(()=>parseCsv('a,b\\n\"oops,x'));assert.throws(()=>parseCsv('A,a\\n1,2'));\nassert.ok(csvText([['=1+1','@sum','-10.00']]).includes('\"\\'=1+1\",\"\\'@sum\",\"-10.00\"'));\nconst map={name:0,provider:1,unit:2,opening:3};\nlet p=importPlan(d,parseCsv('name,provider,unit,opening\\nA,Demo,THB,100\\nA,Demo,THB,200\\nB,Demo,THB,-10\\nC,Demo,THB,5,extra\\n'),'accounts','bank',map,gen);\nassert.equal(p.entries.length,1);assert.deepEqual(p.report.map(x=>x.status),['ready','duplicate','invalid','invalid']);assert.equal(d.accounts.length,0);\nd.accounts.push(...p.entries,{id:'target',name:'B',kind:'bookmaker',unit:'THB',opening:'0'},{id:'coin',name:'C',kind:'crypto',unit:'BTC',opening:'0'});\nassert.equal(importPlan(d,parseCsv('name,provider,unit,opening\\nA,Demo,THB,100'),'accounts','bank',map,gen).entries.length,0);\nconst a=d.accounts[0].id;\nconst t=importPlan(d,parseCsv('from,to,type,amount,fee,date,reference\\n'+a+',target,transfer,10,1,2026-12-03,X\\n'+a+',target,transfer,10,1,2026-12-03,X\\n'+a+',coin,transfer,10,1,2026-12-03,Y\\n'+a+',,deposit,0,0,2026-12-03,Z\\n'+a+',,deposit,2,0,2026-02-30,W'),'transactions','bank',{from:0,to:1,type:2,amount:3,fee:4,date:5,reference:6},gen);\nassert.equal(t.entries.length,1);assert.deepEqual(t.report.map(x=>x.status),['ready','duplicate','invalid','invalid','invalid']);assert.equal(d.tx.length,0);\nd.tx.push(...t.entries);validate(d);assert.equal(fmt(totals(d.accounts[0],d).balance,2),'89.00');assert.equal(fmt(totals(d.accounts[1],d).balance,2),'10.00');\nassert.throws(()=>importPlan(d,csv,'accounts','bank',{name:0},gen));assert.throws(()=>importPlan(d,csv,'accounts','bank',{name:0,unit:0,opening:3},gen));\nassert.ok(!csvFields('accounts','bank').some(x=>['username','accountNo','vaultRef','email'].includes(x[0])));\nassert.equal(importPlan(d,parseCsv('name,unit,opening\\nWallet,BTC,0.123456789'),'accounts','crypto',{name:0,unit:1,opening:2},gen).report[0].status,'invalid');\nassert.throws(()=>parseCsv('h\\n'+'a\\n'.repeat(5001)));")(assert);
console.log('Account Database V1.2: CSV regression tests passed');

new Function('assert', core + "\nconst d=fresh(),a={id:'a',kind:'bank',name:'A',unit:'THB',opening:'10000'},b={id:'b',kind:'bookmaker',name:'B',unit:'THB',opening:'5000'},c={id:'c',kind:'crypto',name:'Coin',unit:'BTC',opening:'100000000',price:'20000',quote:'USD',priceDate:'2026-12-03'};d.accounts=[a,b,c];\nconst t=(id,from,type,amount,fee,date,to=null)=>({id,from,type,amount,fee,date,to});\nd.tx=[t('1','a','deposit','1000','0','2026-11-30'),t('2','a','transfer','3000','100','2026-12-01','b'),t('3','b','withdraw','500','0','2026-12-02'),t('4','a','deposit','2000','0','2026-12-03'),t('5','a','payment','400','0','2026-12-04'),t('6','c','buy','50000000','0','2026-12-02')];validate(d);\nconst r=dashboard(d,[a,b],'2026-12-01','2026-12-03','day');\nassert.equal(r.opening,16000n);assert.equal(r.balance,17400n);assert.equal(r.sum.transferIn,3000n);assert.equal(r.sum.transferOut,3000n);assert.equal(r.sum.income,2000n);assert.equal(r.sum.outflow,600n);assert.equal(r.rows[2].cumFees,100n);assert.equal(r.accounts[0].balance,9900n);\nconst s=dashboard(d,[a],'2026-12-01','2026-12-03','week');assert.equal(s.sum.outflow,3100n);assert.equal(s.sum.income,2000n);assert.equal(s.rows[0].label,'2026-11-30');\nassert.equal(dashRanges('2026-11-29','2027-01-02','month').map(x=>x.end).join(','),'2026-11-30,2026-12-31,2027-01-02');assert.equal(dashRanges('2026-12-31','2027-01-01','year').length,2);\nassert.throws(()=>dashboard(d,[a,c],'2026-12-01','2026-12-03','day'));assert.throws(()=>dashRanges('2024-01-01','2026-01-01','day'));assert.ok(dashboard(d,[a],'2026-12-05','2026-12-06','day').rows.every(x=>x.net===0n));\nconst p=cryptoSnapshot(d,[c],'2026-12-03');assert.equal(p.rows[0].qty,150000000n);assert.equal(p.groups.get('USD'),3000000000000n);assert.equal(cryptoSnapshot(d,[{...c,price:''}],'2026-12-03').missing,1);")(assert);
console.log('Account Database V1.3: dashboard regression tests passed');
