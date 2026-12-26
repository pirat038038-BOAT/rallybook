'use strict';
// Evaluate the actual V6.5 browser scripts without a DOM or third-party packages.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const context = vm.createContext({});
const load = name => vm.runInContext(fs.readFileSync(path.resolve(__dirname, name), 'utf8'), context, {filename:name});
for (const mod of ['portfolio','history','plans','currency']) load('../../dist/capital-multi-' + mod + '.js');
const f = vm.runInContext('({mpCompute,mpValidate,mpAdd,mpCents,mpDate,mpHistory,mppSummary,mpCsv,mpCsvText,fxValidate,fxCompute,fxParse,fxDate,fxConvert,fxRateParse,fxValuation})', context);
const now = '2026-04-12';
const tx = (id,date,type,amount,fee=0,to='',account='AC-A') => ({id,date,type,amount,fee,account,to,note:''});
const account = (id, initial, type='bank') => ({id:'AC-'+id,name:id,start:'2026-01-01',initial,type});
function sample() {
  return {version:1,nextId:5, accounts:[account('A',100000),account('B',5000),account('X',1000,'virtual')],
    transactions:[tx(1,'2026-01-31','in',2500),tx(2,'2026-02-01','out',1350,105),
      tx(3,'2026-02-02','transfer',10100,100,'AC-B'),tx(4,'2026-02-03','in',123,0,'','AC-X')]};
}
function foreign() {
  const a = (currency,initial,id=currency) => ({id:'FX-'+id,currency,kind:'real',initial,name:id,start:'2026-01-01'});
  return {version:1,nextId:3,accounts:[a('THB',100000),a('USD',12345),a('USD',0,'U2'),a('JPY',5)],
    tx:[{...tx(1,now,'transfer',35000,11,'FX-USD','FX-THB'),received:1000},
        {...tx(2,now,'transfer',200,7,'FX-U2','FX-USD'),received:200}],
    rates:[{date:now,currency:'USD',rate:34500000,source:'synthetic'}]};
}

test('THB: starting balances, external flows, transfer principal once, fee once, virtual kept separate', () => {
  const s = f.mpValidate(sample(),now);
  const {accounts,flows:{real,virtual}} = f.mpCompute(s,now);
  assert.deepEqual(Array.from(accounts,a=>a.balance),[90845,15100,1123]);
  assert.deepEqual({...real},{initial:105000,in:2500,out:1350,fee:205,transfer:10100,balance:105945});
  assert.equal(virtual.in,123);
  assert.equal(f.mpCompute(s,'2026-02-01').flows.real.balance,106045);
  assert.equal(f.mpCompute(s,'2025-12-31').accounts.length,0);
  assert.equal(f.mpCents('0.29'),29);
  assert.equal(f.mpCents('1000000000.00'),100000000000);
  assert.ok(Number.isNaN(f.mpCents('0.001')));
});

test('History and plans: inclusive dates, Monday weeks, gaps only on closed paired months', () => {
  const s=sample();
  for (const period of ['daily','weekly','monthly','yearly']) {
    const h=f.mpHistory(s,'real','2026-01-01',now,period,now);
    assert.equal(h.closing,105945);
    assert.equal(h.total.internal,10100);
    assert.equal(h.total.fee,205);
    assert.equal(h.total.transferOut+h.total.transferIn,0);
    if (period==='weekly') assert.equal(h.rows.find(r=>r.internal).key,'2026-02-02');
  }
  const h=f.mpHistory(s,'AC-B','2026-02-02',now,'monthly',now);
  assert.equal(h.total.transferIn,10100);
  assert.equal(h.total.fee,0);
  const plan={account:'AC-A',in:null,out:1200,fee:150,transferIn:null,transferOut:10000,target:90000,note:'',updated:'2026-01-17'};
  s.monthlyPlans=['2026-02','2026-04'].map(month=>({...plan,month}));
  const x=f.mppSummary(f.mpValidate(s,now),'AC-A','2026-02','2026-04',now);
  assert.equal(x.rows[0].gap.target,845);
  assert.equal(x.rows[0].gap.fee,55);
  assert.equal(x.rows[0].gap.transferOut,100);
  assert.equal(x.totals.out.gap,150);
  assert.equal(x.totals.out.count,1);
  assert.equal(x.rows[2].gap.out,null);
});

test('THB: reject zero, fractional satang, unsafe values, invalid dates, duplicate IDs, overdrafts and mixed ledgers', () => {
  for (const change of [{amount:0},{amount:-1},{amount:1.2},{amount:100000000001},{amount:Infinity},{fee:1},
      {date:'2026-02-29'},{date:'2027-01-01'},{id:2},{type:'out',amount:100001},
      {type:'transfer',to:'AC-X'},{type:'transfer',to:'AC-A'}]) {
    const s=sample();
    Object.assign(s.transactions[0],change);
    assert.throws(()=>f.mpValidate(s,now));
  }
  const s=sample();
  assert.throws(()=>f.mpAdd(s,tx(5,'2026-01-01','out',95000),now));
  assert.equal(s.transactions.length,4);
});

test('FX: exchange and same-currency transfer stay outside income/expense, reference rates required on valuation date', () => {
  const s=f.fxValidate(foreign(),now);
  const x=f.fxCompute(s,now);
  const usd=x.buckets.find(b=>b.currency==='USD');
  assert.equal(usd.balance,13338);
  assert.equal(usd.exchangeIn,1000);
  assert.equal(usd.internal,200);
  assert.equal(usd.fee,7);
  assert.equal(x.buckets.find(b=>b.currency==='THB').balance,64989);
  assert.ok(x.buckets.every(b=>b.in===0&&b.out===0));
  assert.equal(f.fxValuation(s,now,now).totals.real.total,null);
  s.rates.push({date:now,currency:'JPY',rate:f.fxRateParse('0.225'),source:'synthetic'});
  assert.equal(f.fxValuation(f.fxValidate(s,now),now,now).totals.real.total,525263n);
  assert.equal(f.fxConvert(5,'JPY',225000),113n);
  assert.equal(f.fxConvert(10000000000,'JPY',1000000000000),1000000000000000000n);
  assert.equal(f.fxParse('0.29','USD'),29);
  assert.ok(Number.isNaN(f.fxParse('1.0','JPY')));
  assert.ok(Number.isNaN(f.fxParse('1','XYZ')));
  assert.ok(Number.isNaN(f.fxRateParse('1.0000001')));
  s.tx[1].received=201;
  assert.throws(()=>f.fxValidate(s,now));
});

test('Malformed JSON cannot pass an array as a currency or account type', () => {
  const s=foreign();
  s.accounts[0].currency=['THB'];
  assert.throws(()=>f.fxValidate(s,now));
  const t=sample();
  t.accounts[0].type=['bank'];
  assert.throws(()=>f.mpValidate(t,now));
});

test('Accounting dates must not have a year zero', () => {
  assert.equal(f.mpDate('0000-01-01'),false);
  assert.equal(f.fxDate('0000-01-01'),false);
});

const csv = load('../csv.js');
const exported = state => f.mpCsvText(f.mpCsv(state));
const headers = f.mpCsv(sample())[0].join(',');
const addLine = '5,2026-02-03,transfer,AC-A,AC-B,12.34,0.03,real,note';
const body = (...lines) => [headers,...lines].join('\r\n')+'\r\n';

test('CSV: exact V6.5 export including UTF-8 BOM, quotes, Thai, commas and embedded line breaks', () => {
  const s=sample();
  s.transactions[0].note='แผน "A",\r\nบรรทัดถัดไป';
  const blank={version:1,nextId:1,accounts:s.accounts,transactions:[]};
  const text=exported(s), result=csv.preview(blank,text,now);
  assert.equal(exported(result.next),text);
  assert.equal(result.next.nextId,5);
  assert.equal(result.next.transactions[0].note,s.transactions[0].note);
  assert.equal(blank.transactions.length,0);
  const safety=csv.preview(s,body(addLine.replace('note','=1+1')),now);
  assert.match(exported(safety.next),/"'=1\+1"/);
  assert.equal(safety.next.transactions.at(-1).amount,1234);
  assert.equal(safety.next.transactions.at(-1).fee,3);
  assert.equal(safety.next.transactions.at(-1).id,5);
});

test('CSV: reject malformed headers, duplicate IDs, UTF controls, bad dates, precision, ledger, overdrafts without partial edits', () => {
  const state=sample(), before=JSON.stringify(state);
  for(const raw of ['',headers,headers+'\n',body(addLine).replace('amount_THB','amount_USD'),
    body(addLine).replace('ledger','id'),body(addLine,addLine),body(addLine+'\0'),
    body(addLine).replace('note','n"ote'),body(addLine.replace('note','"unterminated')),
    body(addLine.replace('note','"x"garbage')),body(addLine+',extra')]) {
    assert.throws(()=>csv.preview(state,raw,now));
  }
  for(const patch of [
    {0:'4'}, {0:'05'}, {0:'1e2'}, {0:'1000000000'}, {1:'2026-02-29'}, {1:'2026-12-31'},
    {1:'2025-12-31'}, {2:'deposit'}, {3:'AC-MISSING'}, {4:'AC-A'}, {4:'AC-X'},
    {5:'0'}, {5:'-1'}, {5:'1.234'}, {5:' 2'}, {5:'1e2'}, {5:'1000000000.01'},
    {6:'NaN'}, {7:'virtual'}, {7:'THB'}, {5:'1000000'}, {8:'x'.repeat(301)}]) {
    const fields=Object.assign(addLine.split(','),patch);
    assert.throws(()=>csv.preview(state,body(addLine.replace(/^5/,'6'),fields.join(',')),now));
  }
  assert.equal(JSON.stringify(state),before);
});

test('CSV: preflight all rows in date/ID order, mark affected statements, preserve unrelated data', () => {
  const s=sample();
  s.statements = ['AC-A','AC-B'].map(account=>({account,date:'2026-02-03',observed:500,expected:500,
    evidence:'fixture',review:false,checked:'2026-02-04'}));
  const result=csv.preview(s,body('10,2026-02-01,out,AC-B,,80,0,real,',
                                 '9,2026-02-01,in,AC-B,,80,0,real,'),now);
  assert.equal(result.next.nextId,11);
  assert.equal(result.next.statements[0].review,false);
  assert.equal(result.next.statements[1].review,true);
  assert.equal(s.statements[1].review,false);
  assert.throws(()=>csv.preview(s,body('8,2026-02-01,out,AC-B,,80,0,real,',
                                      '9,2026-02-01,in,AC-B,,80,0,real,'),now));
});

test('CSV: cancel is read-only, stale preview rejected, backup precedes apply, failed write restores prior edits',async()=>{
  const original = sample(), p=csv.preview(original,body(addLine),now);
  assert.equal(original.transactions.length,4);
  let s=original, events=[];
  const io={read:()=>s,set:value=>{s=value;},backup:text=>{assert.equal(text,p.before);events.push('backup');},
    save:async()=>{events.push(s.transactions.length);return s===original;}};
  s=sample();s.transactions[0].note='edited';
  await assert.rejects(csv.apply(p,io));
  assert.equal(events.length,0);
  s=original;
  await assert.rejects(csv.apply(p,io));
  assert.equal(s,original);
  assert.deepEqual(events,['backup',4,5]);
  await assert.rejects(csv.apply(p,{...io,backup:()=>{throw Error('failed backup');}}));
  assert.equal(s,original);
  await csv.apply(p,{...io,save:async()=>true});
  assert.equal(s,p.next);
});

test('Five time windows separate opening balances, deposits, withdrawals, transfers and fees',()=>{
  const rows=csv.periods(sample(),'real','2026-02-03',now);
  assert.deepEqual(Array.from(rows,r=>r.from),['2026-02-03','2026-02-02','2026-02-01','2026-01-01','2026-01-01']);
  assert.deepEqual(Array.from(rows,r=>r.net),[0,-100,-1555,945,945]);
  assert.ok(rows.every(r=>r.closing===105945));
  assert.equal(rows[1].internal,10100);
  assert.equal(csv.periods(sample(),'real',now,now)[3].from,'2026-04-01');
  assert.equal(csv.periods(sample(),'virtual',now,now)[4].net,123);
});
