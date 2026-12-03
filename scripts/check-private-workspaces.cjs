const assert=require('node:assert/strict'),M=require('../dist/private-workspaces.js');
const good={schema:'rallybook.workspace.v1',authentication:'required',financeScope:'project-income-expense',routes:{...M.routes}};
assert.equal(M.verifiedHealth(good),true);
for(const d of [null,{}, {...good,authentication:'none'}, {...good,financeScope:'personal'}, {...good,routes:{...M.routes,finance:'https://other.invalid'}},{...good,routes:{...M.routes,timeline:'/api/data'}}])assert.equal(M.verifiedHealth(d),false);
assert.deepEqual(M.routes,{finance:'/workspace/finance',timeline:'/workspace/timeline',research:'/workspace/research'});
console.log('PASS: exact same-origin route contract; reject unverified or unexpected destinations');

assert.equal(M.personalFinanceRoute({...good,personalFinance:'/workspace/personal-finance'}),'/workspace/personal-finance');
for(const health of [good,{...good,personalFinance:'https://external.invalid'},{...good,authentication:'none',personalFinance:'/workspace/personal-finance'},null])assert.equal(M.personalFinanceRoute(health),null);
console.log('PASS: optional personal finance route is enabled only with valid health and exact same-site path');
