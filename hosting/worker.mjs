// The Sites private access policy authenticates every request before dispatch.
// Only the service can write. Signed-in browsers, including viewers, are read-only.
const types = {
  'index.html':'text/html; charset=utf-8', 'logo.svg':'image/svg+xml',
  'style.css':'text/css; charset=utf-8', 'app.js':'text/javascript; charset=utf-8',
  'catalog.js':'text/javascript; charset=utf-8', 'NOTICE.txt':'text/plain; charset=utf-8',
  'winner-web.zip':'application/zip', 'winner-figma.zip':'application/zip', 'winner-icons.zip':'application/zip'
}
function mime(path) {
  return /^data\/[0-9a-f]{16}\.js$/.test(path) ? types['app.js'] :
    Object.hasOwn(types,path) ? types[path] : null
}
const error = status => new Response(null,{status})
async function publish(request,bucket) {
  if (request.headers.has('oai-authenticated-user-id') ||
      request.headers.has('oai-authenticated-user-email') ||
      request.headers.has('origin')) return error(403)
  if (request.headers.get('content-type')!=='application/octet-stream') return error(415)
  if (Number(request.headers.get('content-length'))>42000000) return error(413)
  const bytes=new Uint8Array(await request.arrayBuffer())
  const pos=bytes.indexOf(10)
  if (pos<2 || pos>100000 || bytes.byteLength>42000000) return error(400)
  let files
  try{ files=JSON.parse(new TextDecoder().decode(bytes.subarray(0,pos))) }
  catch { return error(400) }
  if (!files || !files['index.html'] || !files['catalog.js'] || !files['winner-icons.zip']) return error(400)
  for (const [key,range] of Object.entries(files)) {
    if (!mime(key) || !Array.isArray(range)) return error(400)
    const [start,size,compressed]=range
    if(!Number.isSafeInteger(start)||start<0||!Number.isSafeInteger(size)||size<1||
      start+size>bytes.length-pos-1|| (compressed && compressed!==1)) return error(400)
  }
  const version=crypto.randomUUID()
  const previous=await bucket.get('current')
  const old=previous?await previous.json():null
  await bucket.put(version,bytes.subarray(pos+1))
  await bucket.put('current',JSON.stringify({version,files,previous:old?.version}))
  if(old?.previous) await bucket.delete(old.previous)
  return Response.json({version,files:Object.keys(files).length})
}
export default {
  async fetch(request,env) {
    const path=new URL(request.url).pathname.slice(1)||'index.html'
    const bucket=env.BUCKET
    if(path==='_publish' && request.method==='PUT') return publish(request,bucket)
    if(request.method!=='GET'&&request.method!=='HEAD') return error(405)
    if(!mime(path)&&path!=='_version')return error(404)
    const pointer=await bucket.get('current')
    if(!pointer)return new Response('图标库正在初始化，请稍后刷新。',{status:503})
    const {version,files}=await pointer.json()
    if(path==='_version')return Response.json({version},{headers:{'Cache-Control':'no-store'}})
    if(!Object.hasOwn(files,path))return error(404)
    const [offset,length,compressed]=files[path]
    const headers={'Content-Type':mime(path),'Cache-Control':'private, no-cache',
      'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
      'Content-Security-Policy':"default-src 'self'; img-src 'self' data: blob:; media-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'",
      'ETag':'"'+version+'"'}
    if(path.endsWith('.zip'))headers['Content-Disposition']='attachment; filename="'+path+'"'
    if(request.headers.get('If-None-Match')===headers.ETag)return new Response(null,{status:304,headers})
    if(request.method==='HEAD')return new Response(null,{headers})
    const object=await bucket.get(version,{range:{offset,length}})
    if(!object)return error(503)
    const body=compressed?object.body.pipeThrough(new DecompressionStream('gzip')):object.body
    return new Response(body,{headers})
  }
}
