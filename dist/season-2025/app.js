const el=id=>document.getElementById(id);
const sides=[el('a'),el('b')];
for(const s of sides)players.forEach((p,i)=>s.add(new Option(p[0]+' · '+p[1],i)));
sides[1].value='1';
function render(){
 const [a,b]=sides.map(s=>players[+s.value]);
 sides.forEach((s,i)=>Array.from(s.options).forEach(o=>o.disabled=o.value===sides[1-i].value));
 const rate=p=>(100*p[4]/(p[4]+p[5])).toFixed(1)+'%';
 const rows=[['อันดับ WTA','#'+a[2],'#'+b[2]],['คะแนนสะสม',a[3],b[3]],['แมตช์ที่ชนะ',a[4],b[4]],['แมตช์ที่แพ้',a[5],b[5]],['อัตราชนะ',rate(a),rate(b)],['แชมป์เดี่ยว',a[6],b[6]]];
 el('stats').innerHTML=rows.map(([k,x,y])=>'<div class="row"><strong>'+x.toLocaleString()+'</strong><small>'+k+'</small><strong>'+y.toLocaleString()+'</strong></div>').join('');
}
const fold=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
function search(){
 let matches=players.map((p,i)=>({p,i})).filter(({p})=>fold(p[0]+' '+p[1]).includes(fold(el('q').value)));
 el('count').textContent=matches.length?'พบ '+matches.length+' คน':'ไม่พบผู้เล่น ลองค้นด้วยนามสกุลหรือรหัสประเทศ';
 el('list').replaceChildren();
 for(const {p,i} of matches){const entry=document.createElement('div');entry.className='entry';let label=document.createElement('span');label.textContent='#'+p[2]+' · '+p[0]+' ('+p[1]+')';entry.append(label);
 sides.forEach((s,k)=>{let btn=document.createElement('button');btn.textContent='เลือก '+('AB'[k]);btn.onclick=()=>{if(sides[1-k].value===String(i))sides[1-k].value=s.value;s.value=String(i);render();s.scrollIntoView({block:'center'});s.focus({preventScroll:true})};entry.append(btn)});el('list').append(entry)}
}
sides.forEach(s=>s.onchange=render);el('q').oninput=search;render();search();
