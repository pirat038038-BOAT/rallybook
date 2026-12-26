// Browser-only spreadsheet exports. The first row holds the column headings.
;(() => {
 'use strict'
 // All external strings are CSV-quoted and Excel inline strings, never formulas.
 const clean=s=>String(s??'').replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFE\uFFFF]/g,'')
 const esc=s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('\r','&#13;')
 function csv(rows){
  const cell=v=>{
   if(Number.isFinite(v))return String(v)
   let text=clean(v)
   if(/^[\s\p{Cf}]*[=+\-@＝＋－＠]/u.test(text)||/^[\t\r\n]/.test(text))text="'"+text
   return '"'+text.replaceAll('"','""')+'"'
  }
  return new Blob(['\uFEFF',rows.map(r=>r.map(cell).join(',')).join('\r\n'),'\r\n'],{type:'text/csv;charset=utf-8'})
 }
 // Small ZIP store writer. OOXML files use fixed names, UTF-8 and CRC-32.
 function zip(files){
  const encode=new TextEncoder()
  const crcTable=Uint32Array.from({length:256},(_,v)=>{
   for(let bit=0;bit<8;bit++)v=(v>>>1)^((v&1)?0xedb88320:0)
   return v
  })
  const le16=n=>[n&255,n>>>8&255],le32=n=>[...le16(n),...le16(n>>>16)]
  const entries=[],central=[]
  let offset=0,total=0
  for(const [path,text] of Object.entries(files)){
   const name=encode.encode(path),bytes=encode.encode(text)
   let crc=0xffffffff
   for(const b of bytes)crc=(crc>>>8)^crcTable[(crc^b)&255]
   const common=[20,0,0,8,0,0,0,0,33,0,...le32(~crc),...le32(bytes.length),...le32(bytes.length),...le16(name.length),0,0]
   const header=Uint8Array.from([80,75,3,4,...common,...name])
   const desc=Uint8Array.from([80,75,1,2,20,0,...common,0,0,0,0,0,0,0,0,0,0,...le32(offset),...name])
   entries.push(header,bytes)
   central.push(desc)
   offset+=header.length+bytes.length
   total+=desc.length
  }
  const count=le16(central.length)
  const end=Uint8Array.from([80,75,5,6,0,0,0,0,...count,...count,...le32(total),...le32(offset),0,0])
  return new Blob([...entries,...central,end],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})
 }

 function xlsx(rows){
  const xml='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
  const ss='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
  const office='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
  const mime='application/vnd.openxmlformats-officedocument.spreadsheetml.'
  const rels=links=>xml+'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+links.map(([k,target],i)=>`<Relationship Id="rId${i+1}" Type="${office}/${k}" Target="${target}"/>`).join('')+'</Relationships>'
  const types=[['workbook','sheet.main'],['worksheets/sheet1','worksheet'],['styles','styles']]
  const fonts=['17223C','FFFFFF']
  const fills=['5241B6']
  const styles=xml+`<styleSheet xmlns="${ss}">
    <fonts count="2">${fonts.map((color,i)=>`<font>${i?'<b/>':''}<sz val="11"/><color rgb="FF${color}"/><name val="Tahoma"/></font>`).join('')}</fonts>
    <fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>${fills.map(color=>`<fill><patternFill patternType="solid"><fgColor rgb="FF${color}"/><bgColor indexed="64"/></patternFill></fill>`).join('')}</fills>
    <borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
    <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
    <cellXfs count="2">${fonts.map((_,i)=>`<xf numFmtId="0" fontId="${i}" fillId="${i?i+1:0}" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center"/></xf>`).join('')}</cellXfs>
    <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`
  const letter=i=>(i>=26?letter(Math.floor(i/26)-1):'')+String.fromCharCode(65+i%26)
  const width=rows.reduce((max,row)=>Math.max(max,row.length),0)
  if(width>16384||rows.length>1048576)throw new RangeError('ข้อมูลเกินขนาดแผ่นงาน Excel')
  const columns=Array.from({length:width},(_,i)=>letter(i))
  const bounds='A1:'+columns.at(-1)+rows.length
  const widths=columns.map((_,i)=>Math.min(55,Math.max(12,clean(rows[0][i]).length+6)))
  const sheet=rows.map((row,r)=>{
   const cells=row.map((v,i)=>{
    if(v==null||v==='')return ''
    const ref=`r="${columns[i]}${r+1}" s="${r?0:1}"`
    if(Number.isFinite(v))return `<c ${ref}><v>${v}</v></c>`
    const s=clean(v).slice(0,32767).replace(/[\ud800-\udbff]$/,'')
    widths[i]=Math.min(55,Math.max(widths[i],s.length+4))
    return `<c ${ref} t="inlineStr"><is><t xml:space="preserve">${esc(s.replace(/_x([0-9a-f]{4})_/ig,'_x005F_x$1_'))}</t></is></c>`
   }).join('')
   return `<row r="${r+1}" ht="${r?20:29}" customHeight="1">${cells}</row>`
  }).join('')
  return zip({
   '[Content_Types].xml':xml+`<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>${types.map(([p,k])=>`<Override PartName="/xl/${p}.xml" ContentType="${mime}${k}+xml"/>`).join('')}</Types>`,
   '_rels/.rels':rels([['officeDocument','xl/workbook.xml']]),
   'xl/workbook.xml':xml+`<workbook xmlns="${ss}" xmlns:r="${office}"><sheets><sheet name="Rallybook" sheetId="1" r:id="rId1"/></sheets></workbook>`,
   'xl/_rels/workbook.xml.rels':rels([['worksheet','worksheets/sheet1.xml'],['styles','styles.xml']]),
   'xl/styles.xml':styles,
   'xl/worksheets/sheet1.xml':xml+`<worksheet xmlns="${ss}"><dimension ref="${bounds}"/><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>${widths.map((w,i)=>`<col min="${i+1}" max="${i+1}" width="${w}" customWidth="1"/>`).join('')}</cols><sheetData>${sheet}</sheetData><autoFilter ref="${bounds}"/></worksheet>`
  })
 }

 window.saveRows=function saveRows(filename,rows,format){
  if(format!=='xlsx'&&format!=='csv')throw new TypeError('เลือกรูปแบบ xlsx หรือ csv')
  if(!Array.isArray(rows)||!rows.every(Array.isArray)||!rows[0]?.length)throw new TypeError('ต้องระบุหัวตาราง')
  const base=clean(filename).replace(/[\u0000-\u001f<>:"/\\|?*]/g,'_')
    .replace(/\.(?:xlsx|csv)$/i,'').trim().replace(/[. ]+$/,'')||'Rallybook'
  const file=format==='xlsx'?xlsx(rows):csv(rows)
  const a=document.createElement('a')
  const url=URL.createObjectURL(file)
  try {
   a.download=base+'.'+format
   a.href=url
   document.body.append(a)
   a.click()
  } finally {
   a.remove()
   setTimeout(()=>URL.revokeObjectURL(url),30000)
  }
 }
})()
