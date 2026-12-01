const fs=require('fs'),vm=require('vm'),assert=require('assert');
// Evaluate the actual legacy result cell expression, not a duplicated renderer.
for(const file of ['dist/app.js','dist/men.js']){
 const source=fs.readFileSync(file,'utf8');
 new vm.Script(source,{filename:file});
 const cells=[...source.matchAll(/'<td class="[^\n]*?\(win\?'win':'loss'\)[^\n]*?\(win\?'ชนะ':'แพ้'\)\+'<\/td>/g)];
 assert.equal(cells.length,1,file);
 const start=cells[0][0].lastIndexOf("'<td class=\"'+(win?");
 assert(start>=0,file);
 const expression=cells[0][0].slice(start)+"'";
 for(const win of [true,false,1,0]){
  assert.equal(vm.runInNewContext(expression,{win}),win?'<td class="win" style="color:#0057C2">ชนะ</td>':'<td class="loss" style="color:#C62828">แพ้</td>');
 }
}
console.log('ATP and WTA legacy match result labels: blue wins and red losses passed');
