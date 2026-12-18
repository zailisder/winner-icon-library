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

test('default rendering preserves the designed stroke with and without grid metadata', async()=>{
  const legacy=await setup().fromHTML(fixture);
  assert.match(await legacy.svg('bell',{size:18}), /stroke-width="1"/);
  assert.match(await legacy.svg('erp--bell',{original:true}), /stroke-width="1"/);

  const manifest={categories:[{id:'general'}],perPack:2,icons:[
    {name:'small',category:'general',renderMode:'stroke',originalSize:[16,16],viewBox:'0 0 16 16'},
    {name:'large',category:'general',renderMode:'stroke',originalSize:[24,24],viewBox:'0 0 24 24'}
  ]};
  const large='<svg viewBox="0 0 24 24" stroke-width="1.5"><path stroke="currentColor"/></svg>';
  const api=await setup().fromHTML(block('catalog',manifest)+block('pack-0',[[line,null],[large,null]]));
  assert.match(await api.svg('small',{size:18}), /stroke-width="1"/);
  assert.match(await api.svg('large',{size:18}), /stroke-width="1.5"/);
  assert.match(await api.svg('large',{strokeWidth:0}), /stroke-width="0"/);
  await assert.rejects(api.svg('small',{strokeWidth:-1}), /线宽/);
});

test('a stroke override leaves implicit widths, mixed artwork and multiple weights intact', async()=>{
  const artwork=[
    '<path stroke="currentColor"/>',
    '<path fill="red"/><path stroke="currentColor" stroke-width="1.2"/>',
    '<path stroke="black" stroke-width="1.25"/><path stroke="black" stroke-width="0.75"/>',
    '<path fill="currentColor" stroke-width="2"/>'
  ];
  const icons=artwork.map((_,index)=>({
    name:'art'+index,category:'general',renderMode:index===3?'fill':'stroke'
  }));
  const catalog={categories:[{id:'general'}],perPack:4,icons};
  const pack=artwork.map(paths=>['<svg viewBox="0 0 16 16" fill="none">'+paths+'</svg>',null]);
  const api=await setup().fromHTML(block('catalog',catalog)+block('pack-0',pack));
  for(const [index,icon] of icons.entries()) {
    const svg=await api.svg(icon.name,{strokeWidth:3,color:'currentColor'});
    assert.equal(svg.slice(svg.indexOf('>')+1,svg.indexOf('</svg>')),artwork[index]);
  }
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

test('navigation follows catalog order, includes only hits, and links to checked-out files', async()=>{
  const data={projects:[{id:'unused',label:'空项目'},{id:'erp',label:'采购'}],
    categories:[{id:'general',label:'基础'},{id:'arrows',label:'箭头'},{id:'empty',label:'空'}],
    perPack:96,icons:[
      {name:'erp--next',project:'erp',category:'arrows',label:'下一步'},
      {name:'left',category:'arrows',label:'左',tags:['指向']},
      {name:'mail',category:'general',label:'邮件',hasOriginal:true},
      {name:'right',category:'arrows',label:'右',tags:['指向']}]};
  const api=await setup().fromHTML(block('catalog',data));
  const tree=api.navigation();
  // The VM returns arrays from its own realm.
  assert.deepEqual(Array.from(tree,p=>p.id),['common','erp']);
  assert.equal(tree[0].count,3);
  assert.deepEqual(Array.from(tree[0].categories,c=>c.id),['general','arrows']);
  assert.equal(tree[0].categories[1].count,2);
  assert.deepEqual(Array.from(tree[0].categories[1].icons,i=>i.name),['left','right']);
  const item=tree[1].categories[0].icons[0];
  assert.equal(item.path,'icons/arrows/erp--next.svg');
  assert.equal(tree[0].categories[0].icons[0].originalPath,'originals/general/mail.svg');
  const hits=api.navigation({projects:['common'],category:'arrows',query:'指向'});
  assert.equal(hits.length,1);
  assert.equal(hits[0].categories.length,1);
  assert.equal(hits[0].count,2);
  hits[0].categories[0].icons[0].tags.length=0;
  assert.equal(api.list({query:'指向'}).length,2);
  assert.equal(api.navigation({query:'absent'}).length,0);
});

test('Node can load a checked-out gallery without a browser or HTTP', async()=>{
  const {default:sdk}=await import('../winner-icons.js');
  const lib=await sdk.fromHTML(fixture);
  assert.equal(lib.navigation()[0].categories[0].icons[0].name,'bell');
  assert.match(await lib.svg('erp--bell'),/<svg/);
});

test('fromCatalog indexes the raw Git catalog synchronously without an icon pack', ()=>{
  const catalog={categories:[{id:'communication',label:'沟通交流'}],
    icons:[{name:'chat',label:'对话',category:'communication',tags:['消息']}]};
  const lib=setup().fromCatalog(catalog);
  catalog.icons[0].tags[0]='changed';
  assert.equal(lib.navigation({projects:['common'],query:'消息'})[0].count,1);
  const [match]=lib.list({query:'对话'});
  assert.equal(match.path,'icons/communication/chat.svg');
  assert.throws(()=>setup().fromCatalog({...catalog,icons:[{name:'../out',category:'communication'}]}));
});

const thumb='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jOwsAAAAASUVORK5CYII=';
const imageData='data:image/png;base64,'+thumb;
const photo={name:'bell',category:'photos',label:'通知配图',format:'png',bytes:Buffer.from(thumb,'base64').length,
  width:1,height:1,path:'images/photos/bell.png',tags:['封面']};
const mixed={projects:[{id:'erp',label:'采购'}],categories:[{id:'general',label:'基础'}],perPack:1,
  imageCategories:[{id:'photos',label:'配图',english:'Photography'}],
  icons:[{name:'bell',label:'通知',category:'general',renderMode:'stroke'}],
  images:[{...photo,pack:1},{...photo,name:'erp--bell',path:'images/photos/erp--bell.png',project:'erp',pack:2}]};
const mixedHTML=block('catalog',mixed)+block('pack-0',[[line,null]])+
  block('pack-1',[[imageData,null]])+block('pack-2',[[imageData,null]]);

test('images have independent projects, categories, navigation, search and offline bytes',async()=>{
  const api=await setup().fromHTML(mixedHTML);
  assert.equal(api.navigation()[0].label,'通用图标');
  assert.equal(api.projects({kind:'image'})[0].label,'通用图片');
  assert.equal(api.categories({kind:'image'})[0].id,'photos');
  const [common]=api.navigation({kind:'image',projects:['common'],category:'photos',query:'通用 封面'});
  assert.equal(common.label,'通用图片');
  assert.equal(common.categories[0].images[0].path,'images/photos/bell.png');
  assert.equal(api.list({kind:'image',projects:['erp'],query:'采购'}).length,1);
  assert.equal(api.list({kind:'image',query:'Photography'}).length,2);
  assert.equal(api.list({query:'配图'}).length,0);
  assert.match(await api.svg('bell'),/<svg/);
  assert.equal(await api.image('bell'),imageData);
  await assert.rejects(api.image('unknown'));
  assert.throws(()=>api.list({kind:'unknown'}));
  assert.equal(setup().fromCatalog({categories:[],icons:[]}).navigation({kind:'image'}).length,0);
});

test('images reject mismatched paths, file types, dimensions, pack references and MIME',async()=>{
  for(const invalid of [{path:'../images/photos/bell.png'},{format:'svg'},{width:0},{bytes:-2},
                         {path:'images/photos/other.png'},{project:'missing'}]){
    assert.throws(()=>setup().fromCatalog({...mixed,images:[{...photo,...invalid}]}));
  }
  for(const bad of ['javascript:alert(1)','data:image/svg+xml;base64,'+thumb,
                    'data:image/png;base64,'+Buffer.alloc(photo.bytes).toString('base64')]){
    const api=await setup().fromHTML(block('catalog',mixed)+block('pack-1',[[bad,null]]));
    await assert.rejects(api.image('bell'));
  }
  await assert.rejects(setup().fromHTML(block('catalog',{...mixed,images:[{...photo,pack:'1'}]})));
});

test('JPEG and WebP packages preserve their raster MIME types',async()=>{
  for(const [format,mime,header] of [['jpg','jpeg','ffd8ffe00000000000000000'],['webp','webp','524946460400000057454250']]) {
    const bytes=Buffer.from(header,'hex'), data='data:image/'+mime+';base64,'+bytes.toString('base64');
    const file={...photo,format,path:'images/photos/bell.'+format,bytes:bytes.length,pack:1};
    const api=await setup().fromHTML(block('catalog',{...mixed,images:[file]})+block('pack-1',[[data,null]]));
    assert.equal(await api.image('bell'),data);
  }
});

test('GIF and MP4 preserve original MIME, file paths, and format search',async()=>{
  for(const [format,mime,header] of [['gif','image/gif','474946383961010001000000'],['mp4','video/mp4','000000186674797069736f6d'],['mp4','video/mp4','0000000866726565000000186674797069736f6d']]) {
    const bytes=Buffer.from(header,'hex'), url='data:'+mime+';base64,'+bytes.toString('base64');
    const file={...photo,format,path:'images/photos/bell.'+format,bytes:bytes.length,pack:1};
    const api=await setup().fromHTML(block('catalog',{...mixed,images:[file]})+block('pack-1',[[url,null]]));
    assert.equal(api.list({kind:'image',query:format})[0].path,file.path);
    assert.equal(await api.image('bell'),url);
    const bad=await setup().fromHTML(block('catalog',{...mixed,images:[file]})+block('pack-1',[[url.replace(mime,'image/png'),null]]));
    await assert.rejects(bad.image('bell'));
  }
});

const vectorSource = '\uFEFF<?xml version="1.0"?>\n<!-- 图案 -->\n<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 19.5 4.25"><rect width="8" height="4"/></svg>\n';
const vectorBytes = Buffer.from(vectorSource);
const vectorUrl = 'data:image/svg+xml;base64,'+vectorBytes.toString('base64');
const pairedPhoto = {...photo,pack:1,svgPath:'images/photos/bell.svg',svgWidth:19.5,svgHeight:4.25,svgBytes:vectorBytes.length};

test('one PNG can also expose its original SVG and be found by its alternate format', async () => {
  const manifest = {...mixed,images:[pairedPhoto,mixed.images[1]]};
  const api = await setup().fromHTML(block('catalog',manifest)+block('pack-1',[[imageData,vectorUrl]])+block('pack-2',[[imageData,null]]));
  assert.equal(await api.image('bell'),imageData);
  assert.equal(await api.image('bell',{format:'png'}),imageData);
  assert.equal(await api.image('bell',{format:'svg'}),vectorUrl);
  const hits = api.list({kind:'image',query:'通用 SVG'});
  assert.deepEqual(Array.from(hits,r=>[r.name,r.width,r.svgWidth,r.svgHeight]),[['bell',1,19.5,4.25]]);
  assert.equal(api.navigation({kind:'image',query:'svg'})[0].count,1);
  await assert.rejects(api.image('erp--bell',{format:'svg'}));
  await assert.rejects(api.image('bell',{format:'gif'}));
});

test('the SVG attachment requires complete metadata and the matching PNG basename', () => {
  for(const key of ['svgPath','svgWidth','svgHeight','svgBytes']){
    const row = {...pairedPhoto};
    delete row[key];
    assert.throws(()=>setup().fromCatalog({...mixed,images:[row]}));
  }
  for(const fields of [{svgBytes:0},{svgBytes:2.5},{svgWidth:'8'},{svgWidth:Infinity},{svgHeight:-2.5},{svgHeight:0},{width:1.5},{svgPath:'../bell.svg'},
    {svgPath:'images/photos/bell.png'},{svgPath:'images/photos/other.svg'},
    {format:'mp4',path:'images/photos/bell.mp4'}]) {
    assert.throws(()=>setup().fromCatalog({...mixed,images:[{...pairedPhoto,...fields}]}));
  }
});

test('requesting SVG validates the second entry without disrupting the default PNG', async () => {
  const fake = Buffer.from('<html><svg/></html>');
  const truncated = Buffer.from('<svg width="4"');
  const scripts = Buffer.from('<svg-script/>');
  for(const [data,length] of [
    [null,vectorBytes.length],[imageData,photo.bytes],[vectorUrl,vectorBytes.length+1],
    ['data:image/svg+xml;base64,'+fake.toString('base64'),fake.length],
    ['data:image/svg+xml;base64,'+truncated.toString('base64'),truncated.length],
    ['data:image/svg+xml;base64,'+scripts.toString('base64'),scripts.length],
    [vectorUrl.slice(0,-4)+'    ',vectorBytes.length]
  ]){
    const api=await setup().fromHTML(block('catalog',{...mixed,images:[{...pairedPhoto,svgBytes:length}]})+
      block('pack-1',[[imageData,data]]));
    await assert.rejects(api.image('bell',{format:'svg'}));
    assert.equal(await api.image('bell'),imageData);
  }
});

test('original SVG with multiline XML declaration and trailing comments is preserved verbatim',async () => {
  const bytes=Buffer.from('<?xml\n version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg"/>\n<!-- end -->\n');
  const url='data:image/svg+xml;base64,'+bytes.toString('base64');
  const entry={...pairedPhoto,svgBytes:bytes.length};
  const api=await setup().fromHTML(block('catalog',{...mixed,images:[entry]})+block('pack-1',[[imageData,url]]));
  assert.equal(await api.image('bell',{format:'svg'}),url);
});

const scalePngs = {
  "1": "iVBORw0KGgoAAAANSUhEUgAAAAIAAAADCAIAAAA2iEnWAAAAC0lEQVR4nGNgwAIAABUAAapll8QAAAAASUVORK5CYII=",
  "2": "iVBORw0KGgoAAAANSUhEUgAAAAMAAAAFCAIAAAAPE8H1AAAADElEQVR4nGNgIBUAAAAyAAFBPJwWAAAAAElFTkSuQmCC",
  "4": "iVBORw0KGgoAAAANSUhEUgAAAAUAAAAJCAIAAAB1z3HJAAAADElEQVR4nGNgGFwAAACQAAEce216AAAAAElFTkSuQmCC"
};
const pngUrl = n => 'data:image/png;base64,' + scalePngs[n];
const pngBytes = n => Buffer.from(scalePngs[n],'base64').length;
const scaledPhoto = {...pairedPhoto,width:3,height:5,bytes:pngBytes(2),scale:2,scales:{
  1:{path:'images/photos/bell@1x.png',width:2,height:3,bytes:pngBytes(1),source:'downsampled'},
  2:{path:photo.path,width:3,height:5,bytes:pngBytes(2),source:'original'},
  4:{path:'images/photos/bell@4x.png',width:5,height:9,bytes:pngBytes(4),source:'svg'}
}};
const scaleURLs = {'1':pngUrl(1),'4':pngUrl(4)};
const scaledHTML = (urls=scaleURLs) => block('catalog',{...mixed,images:[scaledPhoto,mixed.images[1]]})+
  block('pack-1',[[pngUrl(2),vectorUrl,urls]])+block('pack-2',[[imageData,null]]);

test('selects actual 1x/2x/4x files and retains the 2x original and vector',async () => {
  const api=await setup().fromHTML(scaledHTML());
  assert.equal(await api.image('bell'),pngUrl(2));
  assert.equal(await api.image('bell',{format:'svg'}),vectorUrl);
  for(const scale of [1,2,4]) {
    assert.equal(await api.image('bell',{scale}),pngUrl(scale));
    const [hit]=api.list({kind:'image',projects:['common'],query:'封面',scale});
    assert.deepEqual([hit.scale,hit.path,hit.width,hit.height,hit.bytes,hit.source],
      [scale,...['path','width','height','bytes','source'].map(k=>scaledPhoto.scales[scale][k])]);
    assert.equal(api.navigation({kind:'image',projects:['common'],scale})[0].count,1);
  }
  assert.equal(api.list({kind:'image'}).length,2);
  assert.equal(await api.image('erp--bell'),imageData);
  await assert.rejects(api.image('bell',{scale:1,format:'svg'}));
  for(const scale of [0,3,'2',null]) {
    assert.throws(()=>api.list({kind:'image',scale}));
    await assert.rejects(api.image('bell',{scale}));
  }
  assert.throws(()=>api.list({kind:'icon',scale:1}));
});

test('rejects incomplete, misnamed, inconsistent and incorrectly sized scale metadata',()=>{
  const sdk=setup();
  const rejects=row=>assert.throws(()=>sdk.fromCatalog({...mixed,images:[row]}));
  const replace=(scale,changes)=>({...scaledPhoto,scales:{
    ...scaledPhoto.scales,[scale]:{...scaledPhoto.scales[scale],...changes}
  }});
  for(const row of [
    {...photo,scale:1},{...photo,scales:{}},{...scaledPhoto,scale:'2'},
    {...scaledPhoto,scales:{1:scaledPhoto.scales[1],2:scaledPhoto.scales[2]}},
    {...scaledPhoto,scales:{...scaledPhoto.scales,8:scaledPhoto.scales[4]}},
    {...scaledPhoto,format:'gif',path:'images/photos/bell.gif'},
    replace(2,{path:'images/photos/bell@2x.png'}),replace(2,{width:4}),replace(2,{bytes:12345}),
    replace(1,{path:'../bell@1x.png'}),replace(4,{path:'images/photos/bell@2x.png'}),
    replace(4,{width:4}),replace(1,{height:0}),replace(1,{width:0.5}),replace(1,{bytes:0}),
    replace(4,{source:'unknown'}),replace(4,{source:'original'}),replace(2,{source:'upscaled'})
  ]) rejects(row);
});

test('rejects invalid scale packs and checks variant size and MIME',async()=>{
  for(const urls of [null,{}, {'1':pngUrl(1)}, {...scaleURLs,2:pngUrl(2)},
    {...scaleURLs,1:vectorUrl}, {...scaleURLs,1:pngUrl(1)+'AAAA'}]) {
    const api=await setup().fromHTML(scaledHTML(urls));
    await assert.rejects(api.image('bell',{scale:1}));
  }
});

test('JPEG and WebP scales use the primary format and file naming for every source density',async () => {
  for(const [format,mime,main,header] of [
    ['jpg','image/jpeg',4,'ffd8ffe00000000000000000'],
    ['webp','image/webp',1,'524946460400000057454250']
  ]) {
    const path='images/photos/bell.'+format;
    const rows={},urls={};
    let original;
    for(const n of [1,2,4]) {
      const bytes=Buffer.concat([Buffer.from(header,'hex'),Buffer.alloc(n)]);
      const url='data:'+mime+';base64,'+bytes.toString('base64');
      rows[n]={width:10*n,height:7*n,bytes:bytes.length,
        path:n===main?path:'images/photos/bell@'+n+'x.'+format,source:n===main?'original':'figma'};
      if(n===main) original=url;
      else urls[n]=url;
    }
    const image={...photo,...rows[main],format,scale:main,scales:rows,pack:1};
    const html=block('catalog',{...mixed,images:[image]})+block('pack-1',[[original,null,urls]]);
    const api=await setup().fromHTML(html);
    assert.equal(await api.image('bell'),original);
    for(const n of [1,2,4]) assert.equal(await api.image('bell',{scale:n}),n===main?original:urls[n]);
  }
});

test('an explicit scale excludes legacy original-only images, GIF and MP4',async()=>{
  for(const format of ['png','gif','mp4']){
    const file={...photo,format,pack:1,path:'images/photos/bell.'+format};
    const lib=await setup().fromHTML(block('catalog',{...mixed,images:[file]}));
    assert.equal(lib.list({kind:'image'}).length,1);
    for(const scale of [1,2,4]){
      assert.equal(lib.list({kind:'image',scale}).length,0);
      await assert.rejects(lib.image('bell',{scale}));
    }
  }
});
