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
