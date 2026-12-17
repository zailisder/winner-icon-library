import test from 'node:test'
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {cpSync,mkdirSync,mkdtempSync,rmSync,writeFileSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
const cli = fileURLToPath(new URL('../tools/icons.cjs', import.meta.url))
const run = (...args) => JSON.parse(execFileSync(process.execPath, [cli, ...args], {encoding:'utf8'}))

test('a Git checkout exposes a compact menu and usable icon paths without building', () => {
  const [common] = run()
  assert.equal(common.label, '通用图标')
  assert.ok(common.count >= 9931)
  assert.equal(common.categories.length, 39)
  assert.equal(common.categories[0].icons, undefined)
  const hits = run('--project','通用','--category','沟通交流','--query','chat')
  assert.equal(hits[0].path,'icons/communication/chat.svg')
  assert.equal(hits[0].name,'chat')
  assert.equal(hits[0].project,'common')
  assert.deepEqual(run('--query','not-a-real-winner-icon-48592'),[])
})

test('image CLI uses the selected library and supports both common group labels', t=>{
  const tmp=mkdtempSync(join(tmpdir(),'winner-images-cli-'));
  t.after(()=>rmSync(tmp,{recursive:true,force:true}));
  mkdirSync(join(tmp,'tools'));
  const script=join(tmp,'tools/icons.cjs');
  cpSync(cli,script);
  cpSync(fileURLToPath(new URL('../winner-icons.js',import.meta.url)),join(tmp,'winner-icons.js'));
  const picture={name:'hero',category:'banner',label:'封面',path:'images/banner/hero.jpg',format:'jpg',width:20,height:10,bytes:60};
  picture.scale=1;
  picture.scales=Object.fromEntries([1,2,4].map(n=>[n,{
    width:picture.width*n,height:picture.height*n,bytes:picture.bytes*n,
    source:n===1?'original':'figma',path:n===1?picture.path:'images/banner/hero@'+n+'x.jpg'
  }]));
  writeFileSync(join(tmp,'catalog.json'),JSON.stringify({
    categories:[],icons:[],imageCategories:[{id:'banner',label:'横幅'}],images:[picture]
  }));
  const query=(...args)=>JSON.parse(execFileSync(process.execPath,[script,...args]));
  for(const alias of ['通用','通用图片','common']){
    const [hit]=query('--kind','image','--project',alias,'--category','横幅','--query','封面');
    assert.equal(hit.path,picture.path);
  }
  const [retina]=query('--kind','image','--project','通用','--query','封面','--scale','2');
  assert.deepEqual([retina.path,retina.width,retina.height,retina.bytes,retina.source],
    ['images/banner/hero@2x.jpg',40,20,120,'figma']);
  for(const n of ['3','02','2x']) {
    assert.throws(()=>execFileSync(process.execPath,[script,'--kind','image','--scale',n],{stdio:'pipe'}));
  }
  const [root]=query('--kind','image');
  assert.equal(root.label,'通用图片');
  assert.equal(root.categories[0].count,1);
  assert.equal(root.categories[0].images,undefined);
  assert.deepEqual(query('--kind','icon'),[]);
});
