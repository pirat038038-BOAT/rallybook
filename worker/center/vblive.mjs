// Official Italian Lega Volley and LVF public scoreboards. No user-supplied host is fetched.
const men = /^(?:VBM|V[BX](?:0001|0003|0005|0355|0357))$/;
const women = /^(?:VBW|V[BX](?:0002|0004|0356|0358))$/;
const text = s => s.replace(/<[^>]*>|&nbsp;/gi, '').trim();

function box(html) {
  // Both federations use HighCol for set wins and a six-column row per set.
  const head = html.slice(0, 22000);
  const sets = [...head.matchAll(/<td\b[^>]*(?:class|id)=["']HighCol["'][^>]*>([\s\S]*?)<\/td>/gi)]
    .slice(0,2).map(m => /^[0-3]$/.test(text(m[1]))?Number(text(m[1])):NaN);
  const points = [];
  for (const tr of head.matchAll(/<tr\b[^>]*>([\s\S]*?)<\/tr>/gi)) {
    const cols = [...tr[1].matchAll(/<td\b[^>]*>([\s\S]*?)<\/td>/gi)];
    if (cols.length !== 6 || +text(cols[0][1]) !== points.length + 1) continue;
    const pair = text(cols[5][1]);
    if (/^\d{1,2}-\d{1,2}$/.test(pair) && pair !== '0-0') points.push(pair.split('-').map(Number));
    if (points.length === 5) break;
  }
  return {sets,points};
}

function update(row, score) {
  if (!score || score.sets.length !== 2) return;
  const {sets,points} = score;
  if (!sets.every(n => Number.isInteger(n) && n>=0 && n<=3) || Math.min(...sets)===3) return;
  const done = Math.max(...sets) === 3, count = sets[0]+sets[1];
  while (points.length && !points.at(-1).some(Boolean)) points.pop();
  if (!count && !points.length) return; // scheduled 0-0
  if (points.length > count + (done ? 0 : 1)) return;
  if (row.live && (row.live[0]>sets[0] || row.live[1]>sets[1])) return;
  const wins=[0,0];
  for (let i=0; i<Math.min(count,points.length); i++) {
    const [a,b]=points[i];
    if (Math.max(a,b)<(i===4 ? 15 : 25) || Math.abs(a-b)<2) return;
    wins[a>b ? 0 : 1]++;
  }
  if (wins.some((n,i)=>n>sets[i])) return;
  const periods = points.length>=count ? points : [];
  const out = {id:row.id,ft:done ? sets : null,live:done ? null : sets,periods};
  if (!done && points.length>count) out.clock = 'เซต '+(count+1)+' · '+points[count].join('–');
  return out;
}

export async function vbLive(rows, day, request) {
  const jobs = new Map(), out = [];
  for (const row of rows) {
    if (row.ft || row.id==null || !(men.test(row.code)||women.test(row.code))) continue;
    const start = Date.parse(row.utc);
    const date = Number.isFinite(start) ? new Date(start+7*3600000).toISOString().slice(0,10) : row.date;
    if (date!==day || start>Date.now()+60000) continue;
    const id=String(row.sourceId||'');
    if (!/^\d{1,9}$/.test(id)) continue;
    const url = women.test(row.code)
      ? 'https://ww5.legavolleyfemminile.it/TabellinoGara_i.asp?IdGara='+id
      : 'https://ww2.legavolley.it/TabellinoGara_i.asp?IdGara='+id+'&HT=1';
    if (!jobs.has(url)) jobs.set(url,[]);
    jobs.get(url).push({row,id});
  }
  // Large rounds can exceed the call budget. Rotate the starting point every
  // two minutes so later games get checked as well, even if earlier ones stall.
  const all=[...jobs],offset=all.length>12?Math.floor(Date.now()/120000)*12%all.length:0;
  const queue=all.slice(offset).concat(all.slice(0,offset)).slice(0,12);
  async function next() {
    while (queue.length) {
      const [url,batch]=queue.shift();
      try {
        const html=await request(url,900000,'text/html');
        if (!html)continue;
        let accepted=false;
        for (const {row} of batch) {
          const value=update(row,box(html));
          if (value) {
            if(!accepted){request.accept?.();accepted=true}
            out.push(value);
          }
        }
      } catch { /* Keep the previous score on a transient upstream failure. */ }
    }
  }
  await Promise.all(Array.from({length:Math.min(4,queue.length)},next));
  return out;
}
