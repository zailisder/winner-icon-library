/* Browser SDK for the self-contained Winner Icons gallery. */
(() => {
  'use strict';

  const copy = value => JSON.parse(JSON.stringify(value));

  async function unzip(payload) {
    if (typeof DecompressionStream !== 'function') {
      throw Error('此浏览器无法解压 gzip 图标数据，请使用新版浏览器。');
    }
    const raw = atob(payload);
    const data = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) data[i] = raw.charCodeAt(i);
    const stream = new Blob([data]).stream().pipeThrough(new DecompressionStream('gzip'));
    return new Response(stream).json();
  }

  // Keep the source inert in both Node and the gallery. A single slider is
  // meaningful only for line art with one explicit, unitless stroke width.
  const widthAttribute = /\sstroke-width\s*=\s*(["'])([^"']*)\1/gi;
  function adjustableStrokeWidth(source, icon) {
    if (icon.renderMode !== 'stroke' || icon.variant === 'filled') return null;
    if (/<(?:mask|clipPath|style)\b|\sstyle\s*=|\sfill\s*=\s*["'](?!none["'])/i.test(source)) return null;
    const widths = new Set();
    for (const match of source.matchAll(widthAttribute)) {
      const width = Number(match[2]);
      if (!Number.isFinite(width) || width <= 0) return null;
      widths.add(width);
    }
    if (widths.size !== 1) return null;
    // A width on the root also applies to descendants without an override.
    if (!/<svg\b[^>]*\sstroke-width\s*=/i.test(source)) {
      for (const [tag] of source.matchAll(/<[^>]+\sstroke\s*=\s*["'](?!none["'])[^>]*>/gi)) {
        if (!/\sstroke-width\s*=/i.test(tag)) return null;
      }
    }
    return widths.values().next().value;
  }

  function render(source, icon, {size = 24, color = '#1D2129', strokeWidth} = {}) {
    const invalidStroke = strokeWidth !== undefined && (!Number.isFinite(strokeWidth) || strokeWidth < 0);
    if (!Number.isFinite(size) || size <= 0 || invalidStroke) {
      throw TypeError('图标尺寸必须为正数，线宽必须为非负数。');
    }
    if (typeof color !== 'string' || !/^(?:#[\da-f]{3,4}|#[\da-f]{6}|#[\da-f]{8}|currentColor)$/i.test(color)) {
      throw TypeError('color 请使用十六进制颜色或 currentColor。');
    }
    let svg = source.replace(/currentColor/gi, color);
    if (strokeWidth !== undefined && adjustableStrokeWidth(source, icon) !== null) {
      svg = svg.replace(widthAttribute, ' stroke-width="'+strokeWidth+'"');
    }
    return svg.replace(/<svg\b[^>]*>/i, tag => {
      const root = tag.replace(/\s(?:width|height)\s*=\s*(["'])[^'"]*\1/gi, '').replace(/\s*\/?>$/, '');
      return root+' width="'+size+'" height="'+size+'"'+(tag.endsWith('/>') ? '/>' : '>');
    });
  }

  const rasterTypes = new Map([['png','image/png'], ['jpg','image/jpeg'], ['webp','image/webp'], ['gif','image/gif'], ['mp4','video/mp4']]);
  // Most MP4 files begin with ftyp. Honor legal leading boxes without
  // decoding a full video just to check its container signature.
  function hasMp4Type(raw, length) {
    for (let pos=0; pos+8<=length;) {
      const first=Math.floor(pos/3)*4;
      const header=atob(raw.slice(first,first+24)).slice(pos%3);
      if (header.slice(4,8)==='ftyp') return true;
      const u32=at=>((header.charCodeAt(at)*256+header.charCodeAt(at+1))*256+header.charCodeAt(at+2))*256+header.charCodeAt(at+3);
      let size=u32(0);
      if (size===1) {
        if (header.length<16||u32(8)!==0||u32(12)<16) return false;
        size=u32(12);
      }
      if (size<8) return false;
      pos+=size;
    }
    return false;
  }
  // Check the XML root as inert bytes. No SVG markup is inserted or evaluated.
  function hasSvgRoot(raw) {
    let text = atob(raw).replace(/^\xEF\xBB\xBF/, '').trim();
    if (/^<\?xml[\t\r\n ]/.test(text)) {
      const end = text.indexOf('?>');
      if (end < 0) return false;
      text = text.slice(end+2).trimStart();
    }
    while (text.startsWith('<!--')) {
      const end = text.indexOf('-->');
      if (end < 0) return false;
      text = text.slice(end+3).trimStart();
    }
    while (text.endsWith('-->')) {
      const start = text.lastIndexOf('<!--');
      if (start < 0) return false;
      text = text.slice(0,start).trimEnd();
    }
    const root = /^<svg(?=[\s/>])(?:[^<>"']|"[^"]*"|'[^']*')*>/.exec(text);
    if (!root) return false;
    if (root[0].endsWith('/>')) return root[0].length === text.length;
    return /<\/svg\s*>$/.test(text);
  }

  const safeName = value => typeof value === 'string' && /^[\p{L}\p{N}_-]+$/u.test(value);
  const positive = value => Number.isSafeInteger(value) && value > 0;

  const scales = [1, 2, 4];
  const scaleSources = new Set(['original','figma','svg','downsampled','upscaled']);
  const staticFormats = new Set(['png','jpg','webp']);

  function hasScaleKeys(rows, expected) {
    return rows !== null && typeof rows === 'object' && !Array.isArray(rows) &&
      Object.keys(rows).length === expected.length && expected.every(n => Object.hasOwn(rows,n));
  }
  function validateScaleMetadata(image) {
    if (!Object.hasOwn(image,'scale') && !Object.hasOwn(image,'scales')) return;
    if (!staticFormats.has(image.format) || !scales.includes(image.scale) || !hasScaleKeys(image.scales,scales)) {
      throw Error('静态图片的倍率清单有误。');
    }
    for (const n of scales) {
      const row = image.scales[n], original = n === image.scale;
      const file = original ? image.path : 'images/'+image.category+'/'+image.name+'@'+n+'x.'+image.format;
      if (!row || row.path !== file || ![row.width,row.height,row.bytes].every(positive) ||
          !scaleSources.has(row.source) || original !== (row.source === 'original')) {
        throw Error('图片倍率文件或来源有误。');
      }
      if (original && (row.width !== image.width || row.height !== image.height || row.bytes !== image.bytes)) {
        throw Error('图片的原件倍率与主文件不一致。');
      }
      // Compare in scaled pixel units to allow Figma's outward pixel rounding.
      if (['width','height'].some(k => Math.abs(image[k]*n - row[k]*image.scale) >= Math.max(n,image.scale))) {
        throw Error('图片倍率尺寸与原件画布不符。');
      }
    }
  }

  function collection(projectRows, categoryRows, items, kind) {
    if (!Array.isArray(categoryRows) || !Array.isArray(items)) throw Error('素材清单格式有误。');
    const pictures = kind === 'image';
    const projects = [{id:'common',label:pictures ? '通用图片' : '通用图标'}, ...projectRows];
    const projectLabels = new Map(projects.map(p => [p.id, p.label]));
    const categories = new Map(categoryRows.map(c => [c.id, c]));
    const byName = new Map();
    const entries = items.map((meta, index) => {
      const icon = {...meta, project:meta.project ?? 'common'};
      const category = categories.get(icon.category);
      if (!category || !projectLabels.has(icon.project) || !safeName(icon.name) ||
          !safeName(icon.category) || byName.has(icon.name)) {
        throw Error('素材名称、分类或项目有误。');
      }
      if (pictures) {
        const path = 'images/'+icon.category+'/'+icon.name+'.'+icon.format;
        if (!rasterTypes.has(icon.format) || icon.path !== path ||
            ![icon.width,icon.height,icon.bytes].every(positive)) throw Error('图片文件信息有误。');
        validateScaleMetadata(icon);
        if (['svgPath','svgBytes','svgWidth','svgHeight'].some(k => Object.hasOwn(icon,k))) {
          if (icon.format !== 'png' || icon.svgPath !== path.slice(0,-4)+'.svg' ||
              !positive(icon.svgBytes) || ![icon.svgWidth,icon.svgHeight].every(n => Number.isFinite(n) && n > 0)) {
            throw Error('图片的 SVG 文件信息有误。');
          }
        }
      } else {
        icon.path = 'icons/'+icon.category+'/'+icon.name+'.svg';
        if (icon.hasOriginal) icon.originalPath = 'originals/'+icon.category+'/'+icon.name+'.svg';
      }
      const text = [icon.name, icon.label, ...(icon.tags || []), category.label, category.english, icon.format,
                    pictures && icon.svgPath ? 'svg' : '',
                    icon.format === 'mp4' ? '视频 video' : icon.format === 'gif' ? '动图 动画' : '',
                    projectLabels.get(icon.project)].join(' ').toLowerCase();
      const entry = {icon, index, text};
      byName.set(icon.name, entry);
      return entry;
    });

    function list({projects:ids, category, query = '', scale} = {}) {
      if (scale !== undefined && (!pictures || !scales.includes(scale))) throw TypeError('静态图片的 scale 必须为 1、2 或 4。');
      if (ids !== undefined && !Array.isArray(ids)) throw TypeError('projects 需要项目编号数组。');
      const selected = ids === undefined ? null : new Set(ids);
      const words = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
      return copy(entries.filter(({icon, text}) =>
        (!selected || selected.has(icon.project)) && (!category || category === icon.category) &&
        (scale === undefined || icon.scales) && words.every(word => text.includes(word)))
        .map(({icon}) => scale === undefined ? icon : {...icon,...icon.scales[scale],scale}));
    }

    function navigation(options) {
      const groups = new Map(projects.map(project => [project.id, new Map()]));
      for (const icon of list(options)) {
        const group = groups.get(icon.project);
        if (!group.has(icon.category)) group.set(icon.category, []);
        group.get(icon.category).push(icon);
      }
      const tree = [];
      for (const project of projects) {
        const group = groups.get(project.id);
        if (!group.size) continue;
        const branch = {...copy(project), count:0, categories:[]};
        for (const category of categories.values()) {
          const icons = group.get(category.id);
          if (!icons) continue;
          branch.categories.push({...copy(category), count:icons.length, [pictures ? 'images' : 'icons']:icons});
          branch.count += icons.length;
        }
        tree.push(branch);
      }
      return tree;
    }
    return {byName, projects, categories:categoryRows, list, navigation};
  }

  function makeIndex(catalog) {
    const projects = catalog.projects || [];
    const icons = collection(projects, catalog.categories, catalog.icons, 'icon');
    const images = collection(projects, catalog.imageCategories ?? [], catalog.images ?? [], 'image');
    function select({kind='icon'} = {}) {
      if (kind === 'image') return images;
      if (kind === 'icon') return icons;
      throw TypeError('kind 必须为 icon 或 image。');
    }
    return {icons, images, api:{
      projects:options => options ? copy(select(options).projects) : [{id:'common',label:'通用'}, ...copy(projects)],
      categories:options => copy(select(options).categories),
      list:options => select(options).list(options),
      navigation:options => select(options).navigation(options)
    }};
  }

  function fromCatalog(catalog) {
    return Object.freeze(makeIndex(copy(catalog)).api);
  }

  async function fromHTML(html) {
    if (typeof html !== 'string') throw TypeError('fromHTML 需要 HTML 字符串。');
    // Read only the inert data blocks emitted by the packer. No document or
    // script elements are created from the input, even for local files.
    const blocks = new Map();
    const encoded = /<script type="application\/octet-stream" id="winner-(catalog|pack-\d+)" data-mime="application\/json">([\w+/=]+)<\/script>/g;
    for (const match of html.matchAll(encoded)) {
      if (blocks.has(match[1])) throw Error('离线 HTML 存在重复的数据块。');
      blocks.set(match[1], match[2]);
    }
    if (!blocks.has('catalog')) throw Error('请选择 Winner Icons 生成的单文件 HTML。');
    const catalog = await unzip(blocks.get('catalog'));
    blocks.delete('catalog');
    if (!Number.isSafeInteger(catalog.perPack) || catalog.perPack < 1) {
      throw Error('离线图标清单分页格式有误。');
    }
    const {icons, images, api} = makeIndex(catalog);
    for (const {icon} of images.byName.values()) {
      if (!Number.isSafeInteger(icon.pack) || icon.pack < Math.ceil(catalog.icons.length/catalog.perPack)) {
        throw Error('离线图片包编号有误。');
      }
    }
    const packs = new Map();
    function loadPack(n) {
      if (!packs.has(n)) {
        const key = 'pack-' + n;
        if (!blocks.has(key)) throw Error('离线 HTML 缺少图标包：' + n);
        packs.set(n, unzip(blocks.get(key)));
        blocks.delete(key);
      }
      return packs.get(n);
    }
    async function svg(name, options = {}) {
      const entry = icons.byName.get(name);
      if (!entry) throw Error('找不到图标：' + name);
      const n = Math.floor(entry.index / catalog.perPack);
      const pack = await loadPack(n);
      const pair = pack[entry.index % catalog.perPack];
      if (!Array.isArray(pair) || typeof pair[0] !== 'string') throw Error('图标包数据有误。');
      return render((options.original && pair[1]) || pair[0], entry.icon, options);
    }

    async function image(name, {format,scale} = {}) {
      const found = images.byName.get(name);
      if (!found) throw Error('找不到图片：' + name);
      const meta = found.icon;
      if (format === undefined) format = meta.format;
      const vector = format === 'svg' && !!meta.svgPath;
      if (!vector && format !== meta.format) throw Error('该图片没有所选格式。');
      if (scale !== undefined && (vector || !scales.includes(scale) || !meta.scales)) {
        throw Error('该图片没有所选倍率，SVG 不接受倍率参数。');
      }
      const bytes = vector ? meta.svgBytes : scale === undefined ? meta.bytes : meta.scales[scale].bytes;
      const mime = vector ? 'image/svg+xml' : rasterTypes.get(format);
      const pack = await loadPack(meta.pack);
      const pair = pack?.[0];
      if (!Array.isArray(pair)) throw Error('图片包数据有误。');
      let data = pair[vector ? 1 : 0];
      if (scale !== undefined) {
        if (!hasScaleKeys(pair[2],scales.filter(n => n !== meta.scale))) throw Error('图片倍率包不完整或包含多余的倍率。');
        if (scale !== meta.scale) data = pair[2][scale];
      }
      const prefix = 'data:'+mime+';base64,';
      if (typeof data !== 'string' || !data.startsWith(prefix)) throw Error('图片数据格式不匹配。');
      const raw = data.slice(prefix.length);
      if (raw.length !== 4*Math.ceil(bytes/3) || !/^[A-Za-z0-9+/]+={0,2}$/.test(raw) ||
          raw.length*3/4 - (raw.endsWith('==') ? 2 : raw.endsWith('=') ? 1 : 0) !== bytes) {
        throw Error('图片数据长度或编码有误。');
      }
      const head = atob(raw.slice(0,16));
      const valid = vector ? hasSvgRoot(raw) :
                    format === 'png' ? head.startsWith('\x89PNG\r\n\x1a\n') :
                    format === 'jpg' ? head.startsWith('\xff\xd8\xff') :
                    format === 'gif' ? /^GIF8[79]a/.test(head) :
                    format === 'mp4' ? hasMp4Type(raw,bytes) :
                    head.startsWith('RIFF') && head.slice(8,12) === 'WEBP';
      if (!valid) throw Error('图片文件类型与清单不一致。');
      return data;
    }

    async function mount(element, name, options = {}) {
      const source = await svg(name, options);
      const img = element.ownerDocument.createElement('img');
      img.alt = icons.byName.get(name).icon.label || name;
      img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(source);
      element.replaceChildren(img);
      return img;
    }

    return Object.freeze({...api, svg, mount, image});
  }

  async function open(path) {
    if (typeof window === 'undefined') throw Error('Node 请使用 fromCatalog 或 fromHTML 读取本地文件。');
    const url = new URL(path, window.document?.baseURI || window.location.href);
    if (!['http:', 'https:'].includes(url.protocol) || url.origin !== window.location.origin ||
        url.username || url.password) {
      throw Error('open 仅支持同源 HTTP(S) 地址。本地 HTML 请使用 openFile。');
    }
    const response = await fetch(url.href, {mode:'same-origin', credentials:'same-origin'});
    if (!response.ok || (response.url && new URL(response.url).origin !== url.origin)) {
      throw Error('无法读取同源图标库，HTTP ' + response.status);
    }
    return fromHTML(await response.text());
  }

  async function openFile(file) {
    if (!file || typeof file.text !== 'function') throw TypeError('openFile 需要一个 HTML File 或 Blob。');
    return fromHTML(await file.text());
  }

  const sdk = Object.freeze({open, openFile, fromHTML, fromCatalog, render, adjustableStrokeWidth});
  if (typeof window !== 'undefined') window.WinnerIcons = sdk;
  if (typeof module !== 'undefined' && module.exports) module.exports = sdk;
})();
