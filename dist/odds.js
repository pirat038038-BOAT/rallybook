(()=>{
const source='https://huggingface.co/datasets/minmaxxxer/atp-wta-matches-with-odds';
const format=new Intl.NumberFormat('en-US',{minimumFractionDigits:2,maximumFractionDigits:3});
const valid=n=>typeof n==='number'&&Number.isFinite(n)&&n>1;
const primary=o=>!!o&&((o.source==='minmaxxxer'&&o.kind==='best_closing')||(o.source==='tennisexplorer'&&o.kind==='source_display'))&&valid(o.player)&&valid(o.opponent);
const paired=o=>!!o?.paired&&valid(o.paired.player)&&valid(o.paired.opponent)&&/^https:\/\/www\.tennisexplorer\.com\/match-detail\/\?id=\d+$/.test(o.paired.url||'');
const available=o=>primary(o)||paired(o);
function cells(o,context={}){
 if(!primary(o)&&paired(o))o={...o.paired,source:'tennisexplorer',kind:'source_display',date:context.date};
 if(!available(o)){
  const reason=context.future?'ยังไม่พบราคาที่ประกาศในชุดข้อมูล':'ยังไม่มีคู่ราคาที่จับคู่ยืนยันได้';
  return '<td class="odds missing" colspan="2">ไม่พบราคาที่ตรวจสอบได้<small>'+reason+'</small></td>';
 }
 const date=/^\d{4}-\d{2}-\d{2}$/.test(o.date||'')?o.date:'';
 const isExplorer=o.source==='tennisexplorer',priceSource=isExplorer&&/^https:\/\/www\.tennisexplorer\.com\/match-detail\/\?id=\d+$/.test(o.url||'')?o.url:source;
 const outcome=side=>context.winner===1||context.winner===2?(context.winner===side?' odds-won':' odds-lost'):'';
 const mark=side=>outcome(side)?'<small class="odds-result">'+(context.winner===side?'ชนะ':'แพ้')+'</small>':'';
 const books=Number.isInteger(o.bookmakers)&&o.bookmakers>0?' · '+o.bookmakers+' เจ้า':'';
 return '<td class="odds'+outcome(1)+'"><strong>'+format.format(o.player)+'</strong>'+mark(1)+'<small>'+date+'</small><a href="'+priceSource+'" target="_blank" rel="noopener">'+(isExplorer?'ราคาหน้ารวม ↗':'ราคาปิดสูงสุด ↗')+'</a></td><td class="odds'+outcome(2)+'"><strong>'+format.format(o.opponent)+'</strong>'+mark(2)+'<small>'+(isExplorer?'ราคาตามต้นทาง':'ก่อนแข่ง'+books)+'</small></td>';
}
window.RallybookOdds={cells,available};
})();
