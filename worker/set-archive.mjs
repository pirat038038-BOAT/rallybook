// The matching writer is stage_set_archive in scripts/prepare-independent.py.
// Input is a validated, decoded public path. No path from an index or request
// is ever passed through to the storage binding.
const memberPattern = /^\/set-details\/matches\/((?:tt-[0-9]+|wta-([12][0-9]{3})-[A-Za-z0-9_-]+))\.json\.gz$/
const limit = 2 * 1024 * 1024
const digest = async bytes => {
 const hash = await crypto.subtle.digest('SHA-256', bytes)
 return Array.from(new Uint8Array(hash), x => x.toString(16).padStart(2,'0')).join('')
}

function byteRange(value, size) {
 const m = /^bytes=(\d*)-(\d*)$/i.exec(value.trim())
 // Ignore unsupported multipart ranges and malformed Range headers.
 if (!m || !(m[1] || m[2])) return null
 const first = m[1] ? Number(m[1]) : Math.max(0, size - Number(m[2]))
 const last = m[1] && m[2] ? Math.min(size - 1, Number(m[2])) : size - 1
 return first <= last ? [first,last] : []
}

export async function readSetArchive(request, assets, path) {
 const match = memberPattern.exec(path)
 if (!match) return null
 const id = match[1]
 let key = 0
 for (const char of id) key = (31 * key + char.charCodeAt(0)) % 32
 const base = '/_rb-set-v1/' + (match[2] || 'tt') + '-' + key
 const read = (suffix,headers) => assets.fetch(new Request(new URL(base + suffix,request.url),{headers}))
 const index = await read('.json')
 if (index.status === 404) return null  // unpacked season or earlier release
 if (index.status !== 200) throw Error('Unavailable set archive index')
 const manifest = await index.json()
 if (!Object.hasOwn(manifest,id)) return null // standalone and oversized members
 const entry = manifest[id]
 if (!Array.isArray(entry) || entry.length !== 4) throw Error('Invalid set archive entry')
 const [part,offset,size,hash] = entry
 if (![part,offset,size].every(Number.isSafeInteger) || part < 0 || offset < 0 ||
     size <= 0 || offset + size > limit || typeof hash !== 'string' || !/^[a-f0-9]{64}$/.test(hash)) {
  throw Error('Invalid set archive bounds')
 }
 const etag = '"' + hash + '"'
 const headers = new Headers({
  'content-type':'application/gzip','cache-control':'no-cache, must-revalidate',
  'x-content-type-options':'nosniff','accept-ranges':'bytes',etag
 })
 const client = request.headers
 const tags = (client.get('if-none-match') || '').split(',').map(v => v.trim().replace(/^W\//,''))
 if (tags.includes(etag) || tags.includes('*')) return new Response(null,{status:304,headers})
 const range = request.method === 'GET' && (!client.has('if-range') || client.get('if-range') === etag)
   ? byteRange(client.get('range') || '',size) : null
 if (range && !range.length) {
  headers.set('content-range','bytes */' + size)
  return new Response(null,{status:416,headers})
 }
 headers.set('content-length',String(size))
 if (request.method === 'HEAD') return new Response(null,{headers})

 // Never forward the visitor's Range header to the pack. Verify the full
 // member before fulfilling a range relative to that member alone.
 const end = offset + size - 1
 const response = await read('-' + part + '.bin',{Range:'bytes=' + offset + '-' + end})
 if (response.status !== 206 && response.status !== 200) throw Error('Missing set archive')
 if (response.status === 206 && !response.headers.get('content-range')?.startsWith('bytes ' + offset + '-' + end + '/')) {
  throw Error('Wrong set archive range')
 }
 const raw = new Uint8Array(await response.arrayBuffer())
 // Static asset bindings can ignore Range. Packs are bounded to 2 MiB.
 const bytes = response.status === 206 ? raw : raw.subarray(offset,end+1)
 if (raw.length > limit || bytes.length !== size || await digest(bytes) !== hash) {
  throw Error('Set archive integrity check failed')
 }
 if (range) {
  const [first,last] = range
  headers.set('content-range','bytes ' + first + '-' + last + '/' + size)
  headers.set('content-length',String(last-first+1))
  return new Response(bytes.slice(first,last+1),{status:206,headers})
 }
 return new Response(bytes,{headers})
}
