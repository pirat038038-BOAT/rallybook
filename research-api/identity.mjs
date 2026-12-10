// Research-only identity library; independent of the workspace and finance systems.
export const identitySports=['football','tennis','basketball','volleyball','badminton'];
export function normalizeIdentityMapping(raw,sport){
 if(!identitySports.includes(sport)||typeof raw!=='string'||raw.length>1000000)throw Error('INVALID_MAPPING');
 const d=JSON.parse(raw);
 if(!d||d.schema!=='rallybook-identity-mapping-v1'||d.sport!==sport||!Array.isArray(d.entries)||d.entries.length>2000)throw Error('INVALID_MAPPING');
 const entries=[],source=new Set(),canonical=new Set();
 for(const e of d.entries){
  if(!e||![e.provider,e.discipline,e.id].every(x=>typeof x==='string'&&x.length>0&&x.length<=256&&x.trim()===x)||!['men','women','mixed'].includes(e.gender)||e.discipline==='unknown'||typeof e.canonicalId!=='string')throw Error('INVALID_ENTRY');
  const k=JSON.stringify([e.provider,e.gender,e.discipline,e.id]);if(source.has(k))throw Error('DUPLICATE_SOURCE_ID');source.add(k);
  if(e.canonicalId==='')continue;
  if(!/^[a-z0-9][a-z0-9-]{0,63}$/.test(e.canonicalId))throw Error('INVALID_CANONICAL_ID');
  const c=JSON.stringify([e.provider,e.gender,e.discipline,e.canonicalId]);if(canonical.has(c))throw Error('CANONICAL_COLLISION');canonical.add(c);
  entries.push({provider:e.provider,gender:e.gender,discipline:e.discipline,id:e.id,canonicalId:e.canonicalId});
 }
 return JSON.stringify({schema:d.schema,sport,entries});
}
export async function handleIdentityRequest(req,env,sport,{reply,readBody,expectedRevision},history=null){
 if(env.RESEARCH_IDENTITY_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
 if(!identitySports.includes(sport))return reply(404,{error:'NOT_FOUND'});
 if(!env.RESEARCH_DB)return reply(503,{error:'STORAGE_UNAVAILABLE'});
 const db=env.RESEARCH_DB;
 try{
  if(history!==null){
   if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
   if(history==='list'){
    const res=await db.prepare('SELECT revision,updated_at,archived_at FROM research_identity_history WHERE sport=? ORDER BY revision DESC LIMIT 10').bind(sport).all();
    if(!Array.isArray(res?.results))return reply(503,{error:'STORAGE_UNAVAILABLE'});
    return reply(200,{sport,retention:10,history:res.results.map(r=>({revision:r.revision,updatedAt:r.updated_at,archivedAt:r.archived_at}))});
   }
   if(typeof history!=='string'||!/^[1-9]\d{0,14}$/.test(history))return reply(400,{error:'INVALID_REVISION'});
   const row=await db.prepare('SELECT revision,payload,updated_at,archived_at FROM research_identity_history WHERE sport=? AND revision=?').bind(sport,Number(history)).first();
   if(!row)return reply(404,{error:'REVISION_NOT_FOUND'});
   return reply(200,{sport,revision:row.revision,updatedAt:row.updated_at,archivedAt:row.archived_at,mapping:JSON.parse(normalizeIdentityMapping(row.payload,sport))});
  }
  if(req.method==='GET'){
   const row=await db.prepare('SELECT revision,payload,updated_at FROM research_identity_mapping WHERE sport=?').bind(sport).first();
   return row?reply(200,{sport,revision:row.revision,updatedAt:row.updated_at,mapping:JSON.parse(normalizeIdentityMapping(row.payload,sport))}):reply(200,{sport,revision:0,mapping:null});
  }
  if(req.method!=='PUT')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET, PUT'});
  if(!/^application\/json(?:\s*;|$)/i.test(req.headers.get('Content-Type')||''))return reply(415,{error:'JSON_REQUIRED'});
  const expected=expectedRevision(req.headers.get('X-Research-Revision'));if(expected===null)return reply(428,{error:'REVISION_REQUIRED'});
  if(expected>=999999999999999)return reply(409,{error:'REVISION_LIMIT'});
  let payload;
  try{payload=normalizeIdentityMapping(await readBody(req),sport)}catch(e){return reply(e.message==='BODY_TOO_LARGE'?413:400,{error:e.message==='BODY_TOO_LARGE'?'BODY_TOO_LARGE':'INVALID_MAPPING'})}
  if(new TextEncoder().encode(payload).length>1000000)return reply(413,{error:'BODY_TOO_LARGE'});
  const stamp=new Date().toISOString();
  const result=expected===0?
   await db.prepare('INSERT INTO research_identity_mapping (sport,revision,payload,updated_at) VALUES (?,1,?,?) ON CONFLICT(sport) DO NOTHING').bind(sport,payload,stamp).run():
   await db.prepare('UPDATE research_identity_mapping SET revision=revision+1,payload=?,updated_at=? WHERE sport=? AND revision=?').bind(payload,stamp,sport,expected).run();
  if(result?.meta?.changes===0)return reply(409,{error:'REVISION_CONFLICT',action:'reload before retry'});
  if(result?.meta?.changes!==1)return reply(503,{error:'STORAGE_UNAVAILABLE'});
  return reply(expected===0?201:200,{sport,revision:expected+1,updatedAt:stamp});
 }catch{return reply(503,{error:'STORAGE_UNAVAILABLE'})}
}
