'use strict';
const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const el = (tag, cls, value) => {
  const item = document.createElement(tag);
  if (cls) item.className = cls;
  if (value != null) item.textContent = value;
  return item;
};
const paths = {
  menu:'M3 5h18M3 12h18M3 19h18', close:'M5 5l14 14M5 19L19 5',
  down:'m6 9 6 6 6-6', layers:'m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
  copy:'M9 9h11v12H9zM15 6V3H4v12h2', download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  moon:'M20.6 14A9 9 0 0 1 10 3.3 9 9 0 1 0 20.6 14Z',
  sun:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0',
  search:'M18 10.5A7.5 7.5 0 1 1 3 10.5a7.5 7.5 0 1 1 15 0ZM16 16l5 5',
  reset:'M3 12a9 9 0 1 0 2.5-6L3 9m0-6v6h6', expand:'M4 9V4h5M15 4h5v5M9 20H4v-5m16 0v5h-5',
  all:'M3.5 3.5h6.3v6.3H3.5zM14.2 3.5h6.3v6.3h-6.3zM3.5 14.2h6.3v6.3H3.5zM14.2 14.2h6.3v6.3h-6.3z',
  communication:'M4 4h16a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H9l-6 4V5a1 1 0 0 1 1-1ZM7 10h.1m4.9 0h.1m4.9 0h.1',
  arrows:'M4 7h16l-4-4m4 14H4l4 4', general:'M4 7h16M4 17h16M8 4v6m8 4v6',
  navigation:'M3 5h18M3 12h18M3 19h18',files:'M3 5h7l2 3h9v11H3z',
  media:'M3 4h18v13H3zM8 21h8m-4-4v4M10 8l4 2.5-4 2.5z',
  users:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21a8 7 0 0 1 16 0',
  maps:'M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Zm-5 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  brands:'M12 2l4 5-4 5-4-5zM7 10l4 5-4 5-4-5zM17 10l4 5-4 5-4-5z',
  cursors:'M4 3l16 7-7 3-3 7zM13 13l7 7',
  accessibility:'M14 4a2 2 0 1 1-4 0 2 2 0 1 1 4 0ZM3 8l9 2 9-2m-9 2v4l-5 7m5-7 5 7',
  'animals-nature':'M4 20C4 7 15 9 20 3c1 10-1 17-12 15m-5 3 12-10',
  'ar-vr':'M5 6h14l3 4v6a3 3 0 0 1-5 2l-4-4h-2l-4 4a3 3 0 0 1-5-2v-6zM6 11h2m8 0h2',
  'bookmarks-favorites':'M6 3h12v18l-6-4-6 4z',
  'business-finance':'M3 6h18v14H3zM8 6V3h8v3M3 12h18m-10-1v3h2v-3z',
  charts:'M3 3v18h18M8 16v-5m5 5V5m5 11V8', 'design-development':'M8 6l-6 6 6 6m8-12 6 6-6 6M14 3l-4 18',
  editing:'M4 16 17 3l4 4L8 20H4zM14 6l4 4',emoji:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM8 10h.2m7.6 0h.2M8 14q4 5 8 0',
  'fashion-beauty':'M8 3 2 7l3 5 2-1v10h10V11l2 1 3-5-6-4q-4 6-8 0Z',
  'filtering-sorting':'M3 4h18l-7 9v7l-4 1v-8Z',food:'M4 3v6q3 4 6 0V3M7 3v18m12 0V3q-6 4-4 11h4',
  gaming:'M7 6h10q4 0 5 12-2 4-6-2H8q-4 6-6 2Q3 6 7 6ZM6 11h4m-2-2v4m7-2h.1m2.9-2h.1',
  hands:'M6 12V6a2 2 0 0 1 4 0v5-7a2 2 0 0 1 4 0v7-5a2 2 0 0 1 4 0v6-3a2 2 0 0 1 4 0v6q-1 7-8 7H9L2 13q0-4 4-1Z',
  'healthcare-medical':'M9 3h6v6h6v6h-6v6H9v-6H3V9h6z',holidays:'M3 8h18v5H3zM5 13v8h14v-8m-7-5V21m0-13q-9-2-5-5 3-1 5 5 2-6 5-5 4 3-5 5Z',
  'home-buildings':'M2 11 12 3l10 8-3-2v12H5V9m5 12v-7h4v7', 'photography-video':'M3 7h5l2-3h4l2 3h5v13H3ZM16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
  'school-education':'M2 8l10-5 10 5-10 5zM5 10v7l7 4 7-4v-7',security:'M4 5l8-3 8 3v6q0 7-8 11-8-4-8-11zM8 11l3 3 5-5',
  shopping:'M3 3h3l3 13h10l3-9H7m2 13h1m8 0h1','sound-music':'M9 18V5l11-2v13m-11 2a3 3 0 1 1-6 0 3 3 0 0 1 6 0Zm11-2a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z',
  sport:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM5 6q8 5 14 12M6 18Q9 9 18 6',
  'technology-devices':'M6 3h12v18H6zM11 18h2',time:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0Zm-9-5v5l4 2',
  transportation:'M3 11 6 5h12l3 6v7H3zM3 11h18M6 15h1m10 0h1M5 18v2m14-2v2',
  'ui-layout':'M3 4h18v16H3zM3 9h18m-12 0v11',weather:'M7 19a5 5 0 1 1 0-10 6 6 0 1 1 12 2 4 4 0 0 1-1 8z',
  'signs-symbols':'M4 4h16v10H4zM12 14v8M8 9h8m-2-2 2 2-2 2'
};
function glyph(name) {
  if (name === 'figma') return '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="#F24E1E" d="M12 1H8a4 4 0 1 0 0 8h4Z"/><path fill="#FF7262" d="M12 1h4a4 4 0 1 1 0 8h-4Z"/><path fill="#A259FF" d="M12 9H8a4 4 0 1 0 0 8h4Z"/><circle fill="#1ABCFE" cx="16" cy="13" r="4"/><path fill="#0ACF83" d="M12 17H8a3.5 3.5 0 1 0 4 3.5Z"/></svg>';
  return '<svg viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+(paths[name]||paths.all)+'"/></svg>';
}
$$('[data-icon]').forEach(node=>node.innerHTML=glyph(node.dataset.icon));
const catalog=window.iconCatalog, packs=window.iconPacks=[], promises=new Map();
const categories=[{id:'all',label:'全部图标'},...catalog.categories];
const sources={all:'全部来源',winner:'Winner Figma',necle:'Necle Icons',tdesign:'TDesign',original:'Winner 原稿',custom:'设计稿导入'};
const initial={size:24,color:'#1D2129',stroke:2,original:false};
const state={...initial,project:'*',category:'all',style:'all',source:'all',query:'',page:1,format:'svg',bg:'light'};
const params=new URLSearchParams(location.search);
const projectScope=params.has('projects')?new Set(params.get('projects').split(',').map(id=>id.trim())):null;
const scopedCategory=params.get('category');
const inScope=icon=>(!projectScope||projectScope.has(icon.project||'common'))&&
  (!scopedCategory||scopedCategory==='all'||scopedCategory===icon.category);
if(params.get('embed')==='1')document.documentElement.classList.add('embed');
const icons=catalog.icons;
const fmt=n=>n.toLocaleString('en-US');
const perPage=96;
let results=[], selected=null, raw='', renderId=0, timer;
const projects=[{id:'common',label:'通用'},...(catalog.projects||[])].filter(p=>!projectScope||projectScope.has(p.id));
const projectMap=new Map(projects.map(p=>[p.id,p]));
const groups=new Map(projects.map(p=>[p.id,new Set()]));
const categoryMap=new Map(categories.map(c=>[c.id,c]));
icons.forEach((icon,index)=>{
  const c=categoryMap.get(icon.category);
  icon.index=index;
  icon.project=icon.project||'common';
  if(!inScope(icon))return;
  groups.get(icon.project).add(icon.category);
  icon.text=[icon.name,icon.label,projectMap.get(icon.project).label,...(icon.tags||[]),c.label,c.english,icon.name.includes('chat')?'聊天 消息 对话':''].join(' ').toLowerCase();
});
for(const [id,name] of Object.entries(sources)){
  if(id==='all'||icons.some(i=>inScope(i)&&i.collection===id)) $('#source').add(new Option(name,id));
}
function switchProject(project,category='all'){
  state.project=project; state.category=category;
  state.query=$('#query').value='';
  state.source=$('#source').value='all';state.style='all';
  closePanels();filter();
}
function toggleGroup(section,expanded){
  section.querySelector('.subnav').hidden=!expanded;
  section.querySelector('.toggle').setAttribute('aria-expanded',String(expanded));
}
$('#all-projects').onclick=()=>switchProject('*');
for(const project of projects){
  const common=project.id==='common';
  const section=el('section','project');section.dataset.project=project.id;
  const row=el('div','project-row'), select=el('button','folder');
  const icon=el('i'); icon.innerHTML=glyph(common?'layers':'files');
  select.title=project.label;
  select.append(icon,el('span','project-name',project.label),el('small'));
  const toggle=el('button','toggle');toggle.innerHTML=glyph('down');
  toggle.setAttribute('aria-label','展开或收起'+project.label);
  const list=el('div','subnav');list.id=common?'categories':'categories-'+project.id;
  toggle.setAttribute('aria-controls',list.id);
  row.append(select,toggle);section.append(row,list);
  toggle.onclick=()=>toggleGroup(section,list.hidden);
  select.onclick=()=>{
    for(const block of $$('.project')) toggleGroup(block,block===section);
    switchProject(project.id);
  };
  for(const c of categories){
    if(c.id==='all'||!groups.get(project.id).has(c.id))continue;
    const button=el('button');
    button.dataset.id=c.id;
    const label=el('span','category-label',c.label);
    label.append(el('span','english',c.english||'All icons'));
    button.append(label,el('small'));
    button.onclick=()=>{state.project=project.id;state.category=c.id;closePanels();filter();};
    list.append(button);
  }
  $('#projects').append(section);
  toggleGroup(section,projects.length===1);
}
function pressed(selector, key, value){
  $$(selector).forEach(b=>b.setAttribute('aria-pressed',String(b.dataset[key]===String(value))));
}
function inform(message){
  clearTimeout(timer);$('#toast').textContent=message;$('#toast').hidden=false;
  timer=setTimeout(()=>$('#toast').hidden=true,2200);
}
function packFor(icon){
  const n=Math.floor(icon.index/catalog.perPack);
  if(window.winnerOfflinePack)return window.winnerOfflinePack(n).then(pack=>pack[icon.index%catalog.perPack]);
  if (!promises.has(n)) {
    promises.set(n,new Promise((resolve,reject)=>{
      const script=el('script');
      script.src=catalog.packs[n];
      script.onload=()=>{script.remove();resolve(packs[n]);};
      script.onerror=()=>{script.remove();promises.delete(n);reject(Error('图标载入失败，请刷新页面重试'));};
      document.head.append(script);
    }));
  }
  return promises.get(n).then(pack=>pack[icon.index%catalog.perPack]);
}
const asImage=svg=>'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg);
function paint(svg,color,icon,size,weight){
  let text=svg.replace(/currentColor/gi,color);
  if(icon.renderMode==='stroke') text=text.replace(/\bstroke-width\s*=\s*(['"])[^'"]*\1/gi,'stroke-width="'+weight+'"');
  return text.replace(/<svg\b[^>]*>/i,tag=>{
    const attr=tag.replace(/\s(?:width|height)\s*=\s*(['"])[^'"]*\1/gi,'').replace(/\s*\/?>$/,'');
    return attr+' width="'+size+'" height="'+size+'"'+(tag.endsWith('/>')?'/>':'>');
  });
}
function tileArt(tile,icon,pair){
  const image=el('img');image.alt='';
  const dark=icon.previewOnDark||document.documentElement.classList.contains('dark');
  const color=dark?'#F4F6F9':initial.color;
  image.src=asImage(paint(pair[0],color,icon,30,2));
  tile.firstElementChild.replaceChildren(image);
}
function filter(startPage=1){
  const words=state.query.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const matching=icons.filter(i=>inScope(i)&&
    (state.source==='all'||i.collection===state.source)&&
    (state.style==='all'||i.variant===state.style||(!i.variant&&state.style==='outline'&&i.renderMode==='stroke'))&&
    words.every(w=>i.text.includes(w)));
  const totals=new Map(projects.map(p=>[p.id,{all:0}]));
  for(const icon of matching){
    const group=totals.get(icon.project);group.all++;
    group[icon.category]=(group[icon.category]||0)+1;
  }
  results=matching.filter(i=>(state.project==='*'||state.project===i.project)&&
    (state.category==='all'||i.category===state.category));
  state.page=startPage;
  $('#count').textContent=fmt(results.length);
  const currentProject=projectMap.get(state.project);
  const scopedTitle=categoryMap.get(scopedCategory)?.label||(projectScope&&projects.length===1?projects[0].label:'全部图标');
  $('#title').textContent=state.category==='all'?(currentProject?.label||scopedTitle):categoryMap.get(state.category).label;
  $('#all-projects small').textContent=fmt(matching.length);
  $('#all-projects').classList.toggle('active',state.project==='*');
  for(const block of $$('.project')){
    const project=block.dataset.project;
    const group=totals.get(project);
    block.querySelector('.folder small').textContent=fmt(group.all);
    block.classList.toggle('active',state.project===project);
    block.querySelector('.folder').classList.toggle('chosen',state.project===project&&state.category==='all');
    for(const b of block.querySelectorAll('.subnav button')){
      b.querySelector('small').textContent=fmt(group[b.dataset.id]||0);
      if(project===state.project&&b.dataset.id===state.category)b.setAttribute('aria-current','page');
      else b.removeAttribute('aria-current');
    }
  }
  pressed('#styles button','style',state.style);
  draw();
}
function draw(){
  const id=++renderId;
  const max=Math.max(1,Math.ceil(results.length/perPage));
  state.page=Math.min(max,Math.max(1,Math.trunc(state.page)||1));
  const slice=results.slice((state.page-1)*perPage,state.page*perPage);
  $('#max').textContent=max;$('#page').max=max;$('#page').value=state.page;
  $('#prev').disabled=state.page===1;$('#next').disabled=state.page===max;
  $('#pages').hidden=max===1;$('#empty').hidden=!!slice.length;
  $('#tiles').replaceChildren();
  for(const icon of slice){
    const b=el('button','tile');b.dataset.name=icon.name;b.title=icon.label+' · '+icon.name;
    b.append(el('span','art'+(icon.previewOnDark?' dark-tile':'')),el('span','caption',icon.label));
    b.onclick=()=>choose(icon,true);
    $('#tiles').append(b);
    packFor(icon).then(pair=>{if(id===renderId)tileArt(b,icon,pair);}).catch(e=>inform(e.message));
  }
  choose(slice.includes(selected)?selected:slice[0]);
  $('main').scrollTop=0;
}
function choose(icon,open=false){
  const changed=icon!==selected;
  selected=icon;raw='';
  $('#details').hidden=!icon;$('#no-selection').hidden=!!icon;
  if(location.hash||open){
    const hash=icon?'#'+encodeURIComponent(icon.name):'';
    if(location.hash!==hash)history.replaceState(null,'',location.pathname+location.search+hash);
  }
  if(!icon)return;
  pressed('.tile','name',icon.name);
  if(changed){
    state.original=false;state.bg=icon.previewOnDark?'dark':'light';
    if(icon.previewOnDark)state.color='#FFFFFF';
    else if(state.color==='#FFFFFF')state.color=initial.color;
  }
  $('#icon-name').textContent=icon.name;
  $('#meta').textContent=[icon.label,icon.project==='common'?'':projectMap.get(icon.project).label,sources[icon.collection]||icon.collection,({outline:'线性',filled:'面性'})[icon.variant]].filter(Boolean).join('  ·  ');
  $('#original-option').hidden=!icon.hasOriginal;
  $('#weight').hidden=icon.renderMode!=='stroke';
  $('#enlarge img').removeAttribute('src');$('#code pre').textContent='';
  $('#svg').disabled=$('#png').disabled=$('#copy-code').disabled=true;
  if(open){
    $('#inspector').scrollTop=0;
    if(matchMedia('(max-width:1040px)').matches)openPanel('inspector');
  }
  packFor(icon).then(pair=>{
    if(selected!==icon)return;
    raw=pair;
    $('#svg').disabled=$('#png').disabled=$('#copy-code').disabled=false;
    update();
  }).catch(e=>inform(e.message));
}
function currentSvg(){
  return paint((state.original&&raw[1])||raw[0],state.color,selected,state.size,state.stroke);
}
function code(){
  const svg=currentSvg();
  if(state.format==='html')return '<img src="'+asImage(svg)+'" width="'+state.size+'" height="'+state.size+'" alt="'+selected.label.replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;')+'">';
  if(state.format==='js'){
    const options={size:state.size,color:state.color};
    if(selected.renderMode==='stroke')options.strokeWidth=state.stroke;
    if(state.original)options.original=true;
    return '<span id="winner-icon"></span>\n<script src="./winner-icons/winner-icons.js"></script>\n<script type="module">\nconst lib = await WinnerIcons.open("./winner-icons/index.html");\nawait lib.mount(document.getElementById("winner-icon"), '+JSON.stringify(selected.name)+', '+JSON.stringify(options)+');\n</script>';
  }
  if(state.format==='path')return (state.original?'originals/':'icons/')+selected.category+'/'+selected.name+'.svg';
  return svg;
}
function update(){
  if(!raw)return;
  const src=(state.original&&raw[1])||raw[0];
  const fixed=!/currentColor/i.test(src);
  $('#colors').hidden=fixed;$('.fixed-color').hidden=!fixed;
  $('#original').checked=state.original;
  $('#weight-val').value=Number(state.stroke).toFixed(1);
  $('#stroke').value=state.stroke;
  $('#stroke').style.setProperty('--progress',(state.stroke-.5)/3.5*100+'%');
  $('#size').value=state.size;$('#hex').value=state.color;$('#picker').value=state.color;
  pressed('#sizes button','size',state.size);
  pressed('#palette button','color',state.color);
  pressed('#formats button','format',state.format);
  pressed('.backdrops button','bg',state.bg);
  $('#preview').classList.toggle('night',state.bg==='dark');
  $('#large').classList.toggle('night',state.bg==='dark');
  const previewSide=Math.min(120,state.size*2);
  const sample=$('#enlarge img');
  sample.style.width=sample.style.height=previewSide+'px';
  sample.src=asImage(paint(src,state.color,selected,previewSide,state.stroke));
  $('#enlarge').title='预览 '+previewSide+' px · 导出 '+state.size+' px';
  $('#code pre').textContent=code();
}
function changeColor(color){
  state.color=color.toUpperCase();
  if(state.color==='#FFFFFF')state.bg='dark';
  else if(state.color===initial.color)state.bg='light';
  update();
}
for(const size of [16,24,32,48,64,96]){
  const b=el('button','',size); b.dataset.size=size;
  b.onclick=()=>{state.size=size;update();};$('#sizes').append(b);
}
for(const color of [initial.color,'#86909C','#FFFFFF','#0095A9','#3478F6','#8557E6','#F29B38','#E6535C']){
  const b=el('button',color==='#FFFFFF'?'white':'');b.dataset.color=color;
  b.style.setProperty('--swatch',color);b.setAttribute('aria-label',color);b.title=color;
  b.onclick=()=>changeColor(color);$('#palette').append(b);
}
$('#hex').onchange=e=>{
  let v=e.target.value.trim().replace(/^#/,'');
  if(/^[a-f\d]{3}$/i.test(v))v=v.split('').map(c=>c+c).join('');
  if(/^[a-f\d]{6}$/i.test(v))changeColor('#'+v);
  else {inform('请输入有效的十六进制颜色');update();}
};
$('#picker').oninput=e=>changeColor(e.target.value);
$('#size').onchange=e=>{state.size=Math.max(8,Math.min(256,Math.round(+e.target.value)||24)); update();};
$('#stroke').oninput=e=>{state.stroke=Number(e.target.value);update();};
$('#original').onchange=e=>{state.original=e.target.checked;update();};
$('#reset').onclick=()=>{Object.assign(state,initial);state.bg=selected.previewOnDark?'dark':'light';update();};
$$('[data-bg]').forEach(b=>b.onclick=()=>{state.bg=b.dataset.bg;update();});
$$('[data-format]').forEach(b=>b.onclick=()=>{state.format=b.dataset.format;update();});
$('#enlarge').onclick=$('#zoom').onclick=()=>{if(raw){$('#large img').src=$('#enlarge img').src;$('#large').showModal();}};
$('#query').oninput=e=>{state.query=e.target.value;filter();};
$('#source').onchange=e=>{state.source=e.target.value;state.style='all';filter();};
$$('[data-style]').forEach(b=>b.onclick=()=>{state.style=b.dataset.style;filter();});
$('#clear-all').onclick=()=>{
  state.project='*';
  $('#source').value=state.source=state.category=state.style='all';
  $('#query').value=state.query='';filter();
};
$('#prev').onclick=()=>{state.page--;draw();};
$('#next').onclick=()=>{state.page++;draw();};
$('#page').onchange=e=>{state.page=Number(e.target.value);draw();};
function openPanel(id){closePanels();$('#'+id).classList.add('open');$('#shade').hidden=false;}
function closePanels(){$$('#sidebar,#inspector').forEach(el=>el.classList.remove('open'));$('#shade').hidden=true;}
$('#menu').onclick=()=>openPanel('sidebar');
$('#shade').onclick=$('#dismiss').onclick=closePanels;
window.addEventListener('resize',()=>{if(innerWidth>1040||innerWidth>820&&$('#sidebar').classList.contains('open'))closePanels();});
function showGuide(importing){
  $('#use-guide').hidden=importing;$('#import-guide').hidden=!importing;$('#help').showModal();
}
$('#guide').onclick=()=>showGuide(false);
$('#import').onclick=()=>showGuide(true);
$('#plugin-file').hidden=!catalog.hasPlugin;
$('#copy-repository').hidden=$('#copy-setup').hidden=!catalog.repository;
if(catalog.repository){
  $('#repo').hidden=false;
  const gitUrl=catalog.repository+'.git';
  $('#repo pre').textContent='git clone '+gitUrl;
  $('#copy-repository').onclick=()=>copy(gitUrl);
  $('#copy-setup').onclick=()=>copy('请拉取 '+gitUrl+' 并阅读 AGENTS.md。在这个图标库对话中，我后续只发 Figma 链接时，请按仓库技能自动切图、分类并重建项目导航。仅将允许公开的图标同步到 GitHub，若无写权限则生成本地预览和交接包。');
}
document.addEventListener('keydown',e=>{
  if($('dialog[open]'))return;
  if(e.key==='Escape')closePanels();
  if(e.key==='Enter'&&['size','hex','page'].includes(e.target.id))e.target.blur();
  if(e.key==='/'&&!e.metaKey&&!e.ctrlKey&&!/INPUT|SELECT/.test(e.target.tagName)){
    e.preventDefault();closePanels();$('#query').focus();$('#query').select();
  }
});
async function copy(value){
  try{await navigator.clipboard.writeText(value);}
  catch{
    const area=el('textarea');area.value=value;document.body.append(area);area.select();
    const ok=document.execCommand('copy');area.remove();
    if(!ok){inform('请在开发引用中选中代码复制');return;}
  }
  inform('已复制到剪贴板');
}
$('#copy-name').onclick=()=>copy(selected.name);
$('#copy-code').onclick=()=>copy(code());
function download(blob,name){
  const a=el('a');a.href=URL.createObjectURL(blob);a.download=name;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
$('#svg').onclick=()=>download(new Blob([currentSvg()],{type:'image/svg+xml;charset=utf-8'}),selected.name+'.svg');
$('#png').onclick=async()=>{
  const name=selected.name, size=state.size, image=new Image();
  image.src=asImage(currentSvg());
  try{
    await image.decode();
    const canvas=el('canvas');canvas.width=canvas.height=size;
    canvas.getContext('2d').drawImage(image,0,0,size,size);
    canvas.toBlob(blob=>blob?download(blob,name+'.png'):inform('PNG 导出失败'),'image/png');
  } catch {inform('PNG 导出失败，请下载 SVG');}
};
function theme(dark){
  document.documentElement.classList.toggle('dark',dark);
  $('#theme').innerHTML=glyph(dark?'sun':'moon');
  $('#theme').setAttribute('aria-label',dark?'切换浅色模式':'切换深色模式');
}
$('#theme').onclick=()=>{
  const dark=!document.documentElement.classList.contains('dark');
  theme(dark);draw();try{localStorage.setItem('winner-theme',dark?'dark':'light');}catch{}
};
try{theme(localStorage.getItem('winner-theme')==='dark');}catch{}
function fromHash(){
  let name=location.hash.slice(1);
  try{name=decodeURIComponent(name);}catch{}
  state.project='*';
  $('#source').value=state.source=state.category=state.style='all';
  $('#query').value=state.query='';
  const scope=icons.filter(inScope);
  const match=scope.find(i=>i.name===name)||scope.find(i=>i.name==='chat')||scope[0];
  selected=null;
  filter(Math.floor(scope.indexOf(match)/perPage)+1);
  if(match&&selected!==match)choose(match);
  if(name&&match)history.replaceState(null,'','#'+encodeURIComponent(match.name));
}
fromHash();
window.addEventListener('hashchange',fromHash);
if(window.winnerOfflinePack)$('#download-web')?.remove();
const exampleGroups=['common',...(catalog.projects||[]).slice(0,1).map(p=>p.id)];
$('#sdk-example').textContent='<script src="./winner-icons/winner-icons.js"></script>\n<script type="module">\nconst lib = await WinnerIcons.open("./winner-icons/index.html");\nconst menu = lib.navigation({ projects: '+JSON.stringify(exampleGroups)+' });\n</script>';
$('#embed-example').textContent='<iframe title="图标库" src="./winner-icons/index.html?embed=1&projects='+exampleGroups.join(',')+'" width="100%" height="720"></iframe>';
