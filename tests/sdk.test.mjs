import test from 'node:test';
import assert from 'node:assert/strict';
import {gzipSync} from 'node:zlib';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';

const code = await readFile(new URL('../winner-icons.js', import.meta.url), 'utf8');
const block = (key, data) => '<script type="application/octet-stream" id="winner-'+key+
  '" data-mime="application/json">'+gzipSync(JSON.stringify(data)).toString('base64')+'</script>';
const line = '<svg viewBox="0 0 16 16" width="16" height="16"><path stroke="currentColor" stroke-width="1"/></svg>';
const fixed = line.replace('currentColor', '#FE9800');
const fixture = '<img src="https://outside.invalid/pixel"><script>throw Error("never run")</script>'+
  block('catalog', {projects:[{id:'erp',label:'采购'}],categories:[{id:'general',label:'基础'}],perPack:1,
    icons:[{name:'bell',label:'通知',category:'general',tags:['消息'],renderMode:'stroke'},
           {name:'erp--bell',label:'采购通知',category:'general',project:'erp',renderMode:'stroke'}]})+
  block('pack-0',[[line,null]])+block('pack-1',[[line,fixed]]);

function setup(overrides={}) {
  const browser={location:new URL('https://example.test/design/index.html'),Response,Blob,
    DecompressionStream,Uint8Array,URL,atob,structuredClone,...overrides};
  browser.window=browser;
  vm.runInNewContext(code,browser);
  return browser.WinnerIcons;
}

test('project composition returns independent metadata and accepts local files', async()=>{
  const api=await setup().openFile(new Blob([fixture]));
  assert.equal(api.projects()[0].label,'通用');
  assert.equal(api.projects()[1].id,'erp');
  api.categories()[0].label='changed';
  assert.equal(api.categories()[0].label,'基础');
  assert.equal(api.list()[0].project,'common');
  api.list()[0].tags[0]='changed';
  assert.equal(api.list({query:'消息'}).length,1);
  assert.equal(api.list({projects:['common','erp'],category:'general'}).length,2);
  assert.equal(api.list({projects:['erp'],query:'采购 通知'})[0].name,'erp--bell');
  assert.equal(api.list({projects:[]}).length,0);
});

test('renders by canonical name and honors original, size, color and stroke', async()=>{
  const api=await setup().fromHTML(fixture);
  const svg=await api.svg('erp--bell',{size:48,color:'#0095A9',strokeWidth:3});
  assert.match(svg,/width="48" height="48"/);
  assert.match(svg,/stroke="#0095A9" stroke-width="3"/);
  assert.match(await api.svg('erp--bell',{original:true}),/stroke="#FE9800"/);
  await assert.rejects(api.svg('missing'));
  await assert.rejects(api.svg('bell',{color:'"><script>'}));
  await assert.rejects(api.svg('bell',{size:-1}));
});

test('mount uses image data and preserves application DOM on failure', async()=>{
  const api=await setup().fromHTML(fixture);
  const host={ownerDocument:{createElement(tagName){return {tagName};}},replaceChildren(img){this.img=img;}};
  const img=await api.mount(host,'bell');
  assert.equal(img.tagName,'img');
  assert.equal(img.alt,'通知');
  assert.match(img.src,/^data:image\/svg\+xml/);
  await assert.rejects(api.mount(host,'absent'));
  assert.equal(host.img,img);
});

test('fetch is confined to same origin, including redirects',async()=>{
  let calls=0;
  const sdk=setup({fetch:async (url,options)=>{
    calls++;
    assert.equal(new URL(url).href,'https://example.test/design/art.html');
    assert.equal(options.mode,'same-origin');
    return new Response(fixture);
  }});
  await assert.rejects(sdk.open('https://different.test/'));
  await assert.rejects(sdk.open('file:///tmp/a.html'));
  assert.equal(calls,0);
  assert.equal((await sdk.open('./art.html')).list().length,2);
  const redirect=setup({fetch:async()=>({ok:true,url:'https://different.test/art',text:async()=>fixture})});
  await assert.rejects(redirect.open('./index.html'));
});

test('reports malformed or unsupported data without evaluating scripts',async()=>{
  await assert.rejects(setup().fromHTML(fixture.replace('application/octet-stream','text/javascript')));
  await assert.rejects(setup({DecompressionStream:undefined}).fromHTML(fixture),/gzip|解压/i);
  await assert.rejects(setup().fromHTML('<script>window.iconCatalog={}</script>'));
});
