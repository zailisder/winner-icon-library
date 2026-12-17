import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

const source = new URL('../.agents/skills/winner-icon-sync/scripts/scan-images.js', import.meta.url);
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
let serial = 0;

function layer(type, name, props = {}, children = []) {
  const node = {id:'mock-' + ++serial, type, name, visible:true, ...props, children};
  for (const child of children) child.parent = node;
  return node;
}
const imagePaint = [{type:'IMAGE', visible:true, imageHash:'mock-hash'}];
const png = [{format:'PNG'}];

async function scan(root, offset=0, current=null, api={}) {
  let page = root;
  while (page && page.type !== 'PAGE') page = page.parent;
  if (!page) page = layer('PAGE','Fixture page',{},[root]);
  const changes = [];
  const figma = {
    currentPage:current || page,
    getImageByHash:() => ({getBytesAsync:async () => Uint8Array.of(137,80,78,71,13,10,26,10)}),
    ...api,
    getNodeByIdAsync:async id => id === root.id ? root : null,
    setCurrentPageAsync:async next => { changes.push(next.id); figma.currentPage = next; },
  };
  const script = (await readFile(source,'utf8'))
    .replace("const ROOT_ID = 'PAGE_OR_FRAME_ID';", 'const ROOT_ID = '+JSON.stringify(root.id)+';')
    .replace('const OFFSET = 0;', 'const OFFSET = '+offset+';');
  return {result:await new AsyncFunction('figma',script)(figma), changes};
}

test('page scan preserves exported artwork as one candidate', async () => {
  const mask = layer('RECTANGLE','mask',{isMask:true,fills:imagePaint});
  const bitmap = layer('RECTANGLE','texture',{fills:imagePaint});
  const nested = layer('GROUP','Part',{exportSettings:png});
  const art = layer('GROUP','Example asset',{exportSettings:png},[mask,bitmap,nested]);
  const page = layer('PAGE','Fixture page',{},[art]);
  const {result} = await scan(page);
  assert.equal(result.scanVersion,2);
  assert.equal(result.rootId,page.id);
  assert.deepEqual(result.candidates.map(c=>[c.id,c.reason]),[[art.id,'export']]);
  assert.equal(result.total,1);
});

test('a large screen carrying an export preset does not hide its exported children', async () => {
  const a = layer('INSTANCE','Item A',{exportSettings:[{format:'JPG'}]});
  const b = layer('FRAME','Item B',{exportSettings:[{format:'WEBP'}]});
  const screen = layer('FRAME','Desktop 1',{width:1440,height:960,exportSettings:png},[a,b]);
  const other = layer('PAGE','Other fixture page');
  const {result,changes} = await scan(screen,0,other);
  assert.equal(changes.length,1);
  assert.deepEqual(result.candidates.map(c=>c.id),[a.id,b.id]);
});

test('detects isolated visible image fills and semantic artwork containers', async () => {
  const fill = layer('RECTANGLE','Tile',{fills:imagePaint});
  const art = layer('GROUP','品牌标识 / 示例',{},[layer('VECTOR','Vector')]);
  const illustrations = layer('SECTION','Illustrations',{},[layer('FRAME','手绘插画',{},[layer('VECTOR','Path')])]);
  const hidden = layer('GROUP','Hidden',{visible:false},[layer('RECTANGLE','photo',{fills:imagePaint})]);
  const page = layer('PAGE','Fixture page',{},[fill,art,illustrations,hidden,
    layer('RECTANGLE','mask',{isMask:true,fills:imagePaint}),
    layer('RECTANGLE','Transparent',{fills:[{type:'IMAGE',opacity:0}]}),
    layer('RECTANGLE','Hidden fill',{fills:[{type:'IMAGE',visible:false}]}),
    layer('TEXT','Logo'), layer('FRAME','Layout',{fills:Symbol('mixed')})]);
  const {result,changes} = await scan(page);
  assert.deepEqual(changes,[]);
  assert.deepEqual(result.candidates.map(c=>[c.id,c.reason]),[
    [fill.id,'fill'],[art.id,'semantic'],[illustrations.children[0].id,'semantic']]);
});

test('semantic gallery groups expose marked children and pages do not truncate the inventory',async () => {
  const children = Array.from({length:91},(_,i)=>layer('RECTANGLE','Item '+i,{exportSettings:png}));
  const gallery = layer('FRAME','背景图集',{width:1200,height:800},children);
  const first=(await scan(gallery)).result;
  assert.equal(first.total,91);
  assert.ok(first.nextOffset > 0);
  const second=(await scan(gallery,first.nextOffset)).result;
  assert.equal(second.total,91);
  assert.equal(second.nextOffset,null);
  assert.deepEqual([...first.candidates,...second.candidates].map(c=>c.id),children.map(c=>c.id));
});

test('a link to an invisible subtree does not export hidden children',async () => {
  const art = layer('FRAME','Artwork',{exportSettings:png});
  const hidden = layer('FRAME','Hidden',{visible:false},[art]);
  layer('PAGE','Fixture page',{},[hidden]);
  assert.equal((await scan(art)).result.total,0);
});

test('screen texture and foreground artwork are separate assets without a screen screenshot',async () => {
  const foreground = layer('GROUP','Hero illustration',{},[layer('VECTOR','Shape')]);
  const screen = layer('FRAME','Frame 1',{width:1280,height:800,fills:imagePaint},[foreground]);
  const {result}=await scan(screen);
  assert.deepEqual(result.candidates.map(c=>[c.id,c.reason,!!c.fillOnly]),[
    [screen.id,'fill',true],[foreground.id,'semantic',false]]);
});

test('an unmarked gallery with a category label exposes separate filled siblings',async () => {
  const a=layer('RECTANGLE','A',{fills:imagePaint});
  const b=layer('RECTANGLE','B',{fills:imagePaint});
  const gallery=layer('FRAME','Illustrations',{},[a,b]);
  assert.deepEqual((await scan(gallery)).result.candidates.map(c=>c.id),[a.id,b.id]);
});

test('a marked standalone section is one asset',async () => {
  const section=layer('SECTION','Single artwork',{exportSettings:png},[layer('RECTANGLE','Paint',{fills:imagePaint})]);
  assert.deepEqual((await scan(section)).result.candidates.map(c=>[c.id,c.reason]),[[section.id,'export']]);
});

test('flags 68 of 73 mock raster export candidates without removing any',async () => {
  const marked = {width:64,height:32,exportSettings:png};
  const icons = Array.from({length:68},(_,i)=>layer('FRAME','Symbol '+i,marked,[
    layer('VECTOR','Path'),layer('RECTANGLE','Hidden fill',{visible:false,fills:imagePaint})
  ]));
  const others = [
    layer('VECTOR','Large',{...marked,width:64.01}),
    layer('VECTOR','Unknown',{...marked,height:NaN}),
    layer('FRAME','Small bitmap',marked,[layer('GROUP','Nested',{},[layer('RECTANGLE','Paint',{fills:imagePaint})])]),
    layer('VECTOR','Brand Logo',marked),
    layer('INSTANCE','Item',marked,[layer('VECTOR','背景装饰')])
  ];
  const all = icons.concat(others);
  const {result}=await scan(layer('PAGE','Fixture',{},all));
  assert.equal(result.total,73);
  assert.deepEqual(result.candidates.map(c=>c.id),all.map(n=>n.id));
  assert.deepEqual(result.candidates.filter(c=>c.iconSizedVector === true).map(c=>c.id),icons.map(n=>n.id));
});

test('unknown paints, zero dimensions, bitmap masks and non-export candidates remain unflagged',async () => {
  const marked={width:20,height:20,exportSettings:png};
  const art=layer('FRAME','Brand',{},[layer('VECTOR','Mark',marked)]);
  const nodes=[
    art,layer('VECTOR','Zero',{...marked,width:0}),layer('VECTOR','Mixed',{...marked,fills:Symbol('mixed')}),
    layer('FRAME','Masked',marked,[layer('GROUP','Mask',{isMask:true},[layer('RECTANGLE','Tile',{fills:imagePaint})])]),
    layer('RECTANGLE','Tile',{width:20,height:20,fills:imagePaint}),layer('GROUP','插画',{width:20,height:20})
  ];
  const {result}=await scan(layer('PAGE','Fixture',{},nodes));
  assert.equal(result.total,6);
  assert.ok(result.candidates.every(c=>!c.iconSizedVector));
});

test('photo and image glyphs require an explicit icon group and vector-only contents',async () => {
  const marked = size => ({width:size,height:size,exportSettings:png});
  const camera = layer('FRAME','icon/photo-摄像机相机',marked(16),[layer('VECTOR','Path')]);
  const image = layer('VECTOR','12px_image 2',marked(12));
  const protectedAssets = [
    layer('VECTOR','image logo',marked(12)),layer('VECTOR','photo 插画',marked(16)),
    layer('RECTANGLE','image', {...marked(12), fills:imagePaint}),
    layer('FRAME','photo',marked(16),[layer('RECTANGLE','Pixels',{fills:imagePaint})])
  ];
  const group = layer('GROUP','图标',{},[camera,image,...protectedAssets]);
  const outside = layer('VECTOR','icon/photo-摄像机相机',marked(16));
  const {result} = await scan(layer('PAGE','Fixture',{},[group,outside]));
  assert.equal(result.total,7);
  assert.deepEqual(result.candidates.filter(c=>c.iconSizedVector === true).map(c=>c.id),[camera.id,image.id]);
});

test('detects GIF87a and GIF89a original paints once per hash and preserves nested motion',async () => {
  const calls=[];
  const known = new Map([['mock-a','GIF87a'],['mock-b','GIF89a']]);
  const api={getImageByHash:hash=>({getBytesAsync:async()=>{
    calls.push(hash);
    return new TextEncoder().encode(known.get(hash)+'mock-pixel-data');
  }})};
  const gif = hash => layer('RECTANGLE','Tile',{fills:[{type:'IMAGE',imageHash:hash}]});
  const a=gif('mock-a'), b=gif('mock-b'), duplicate=gif('mock-a');
  const ordinary=layer('VECTOR','纹理');
  const video=layer('RECTANGLE','Movie',{fills:[{type:'VIDEO',videoHash:'mock-video'}]});
  const exported=layer('FRAME','Composition',{exportSettings:png},[a,ordinary,video]);
  const hidden=layer('RECTANGLE','Hidden',{fills:[{type:'IMAGE',imageHash:'skip',visible:false}]});
  const {result}=await scan(layer('PAGE','Fixture',{},[exported,b,duplicate,hidden]),0,null,api);
  assert.deepEqual(calls,['mock-a','mock-b']);
  assert.deepEqual(result.candidates.map(c=>[c.id,c.requiredFormat]),[
    [exported.id,undefined],[a.id,'gif'],[video.id,'mp4'],[b.id,'gif'],[duplicate.id,'gif']
  ]);
  assert.ok(result.candidates.find(c=>c.id===a.id).formatEvidence.includes('image-signature'));
  assert.equal(result.unverifiedSourceCount,0);
  assert.doesNotMatch(JSON.stringify(result),/mock-(?:a|b|pixel-data|video)"/);
});

test('suffixes and native motion export settings override static preview formats',async () => {
  const suffix=layer('FRAME','Demo.GIF',{width:24,height:24,exportSettings:png});
  const movie=layer('FRAME','Clip.mp4');
  const native=layer('FRAME','Animated',{exportSettings:[{format:'GIF'},{format:'PNG'}]});
  const nativeVideo=layer('FRAME','Video',{exportSettings:[{format:'MP4'}]});
  const other=layer('FRAME','Clip.mp4 screenshot');
  const {result}=await scan(layer('PAGE','Fixture',{},[suffix,movie,native,nativeVideo,other]));
  assert.deepEqual(result.candidates.map(c=>c.requiredFormat),['gif','mp4','gif','mp4']);
  assert.ok(result.candidates.every(c=>!c.iconSizedVector));
});

test('unreadable source images remain visible for review even inside PNG export groups',async () => {
  for (const api of [
    {getImageByHash:undefined},
    {getImageByHash:()=>null},
    {getImageByHash:()=>({getBytesAsync:async()=>{throw new Error('fixture-detail')}})},
    {getImageByHash:()=>({getBytesAsync:async()=>Uint8Array.of(1,2)})}
  ]) {
    const image=layer('RECTANGLE','Tile',{fills:imagePaint});
    const asset=layer('FRAME','Group',{exportSettings:png},[image]);
    const {result}=await scan(asset,0,null,api);
    const flagged=result.candidates.filter(c=>c.sourceFormatUnverified);
    assert.deepEqual(flagged.map(c=>c.id),[image.id]);
    assert.equal(result.unverifiedSourceCount,1);
    assert.doesNotMatch(JSON.stringify(result),/mock-hash|fixture-detail/);
  }
});

test('conflicting format evidence must be reviewed',async()=>{
  const mixed=layer('RECTANGLE','Clip.gif',{fills:[{type:'VIDEO',videoHash:'mock-video'}]});
  const {result}=await scan(mixed);
  assert.equal(result.candidates[0].formatConflict,true);
  assert.deepEqual(result.candidates[0].requiredFormats,['gif','mp4']);
  assert.equal(result.candidates[0].requiredFormat,undefined);
});

test('a tiny PNG wrapper with a named motion child is not eligible for SVG reconciliation',async () => {
  const child=layer('VECTOR','Demo.mp4');
  const parent=layer('FRAME','Control',{exportSettings:png,width:24,height:24},[child]);
  const {result}=await scan(parent);
  assert.deepEqual(result.candidates.map(c=>c.id),[parent.id,child.id]);
  assert.ok(result.candidates.every(c=>!c.iconSizedVector));
});

test('accepts a byte array from a mock source without copying the complete image',async () => {
  const asset=layer('RECTANGLE','Paint',{fills:imagePaint});
  const api={getImageByHash:()=>({getBytesAsync:async()=>[71,73,70,56,57,97,0,0]})};
  assert.equal((await scan(asset,0,null,api)).result.candidates[0].requiredFormat,'gif');
});
