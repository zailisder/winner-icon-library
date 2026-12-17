import assert from 'node:assert/strict'
import {test} from 'node:test'
import worker from '../hosting/worker.mjs'
const entries=new Map()
const env={BUCKET:{
 put:async(k,data)=>entries.set(k,await new Response(data).arrayBuffer()),
 get:async(k,opt)=>{const data=entries.get(k);if(!data)return null;const {offset,length}=opt?.range||{};return new Response(length?data.slice(offset,offset+length):data)}
}}
const send=(path,body,headers={})=>worker.fetch(new Request('https://example.org/'+path,body?{method:'PUT',body,headers}:{}),env)
test('viewer cannot write and invalid packages leave the previous version active',async()=>{
 const body='gallery'
 const index={'index.html':[0,7],'catalog.js':[7,1],'winner-icons.zip':[8,1],'winner-web.zip':[8,1]}
 const blob=JSON.stringify(index)+'\n'+body+'xy'
 assert.equal((await send('_publish',blob,{'oai-authenticated-user-id':'viewer'})).status,403)
 assert.equal((await send('_publish',blob,{'content-type':'application/octet-stream'})).status,200)
 assert.equal((await send('_publish','{}\na',{'content-type':'application/octet-stream'})).status,400)
 assert.equal(await (await send('')).text(),'gallery')
 assert.equal((await send('private.txt')).status,404)
 assert.equal((await send('winner-web.zip')).headers.get('Content-Type'),'application/zip')
 assert.equal((await send('winner-icons.zip')).headers.get('Content-Type'),'application/zip')
})

test('private gallery permits local video playback without allowing remote media',async()=>{
  const csp=(await send('')).headers.get('Content-Security-Policy')
  assert.match(csp,/media-src 'self' data: blob:;/)
})
