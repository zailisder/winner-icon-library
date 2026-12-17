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

  function render(source, icon, {size = 24, color = '#1D2129', strokeWidth = 2}) {
    if (!Number.isFinite(size) || size <= 0 || !Number.isFinite(strokeWidth) || strokeWidth < 0) {
      throw TypeError('图标尺寸必须为正数，线宽必须为非负数。');
    }
    if (typeof color !== 'string' || !/^(?:#[\da-f]{3,4}|#[\da-f]{6}|#[\da-f]{8}|currentColor)$/i.test(color)) {
      throw TypeError('color 请使用十六进制颜色或 currentColor。');
    }
    let svg = source.replace(/currentColor/gi, color);
    if (icon.renderMode === 'stroke') {
      svg = svg.replace(/\bstroke-width\s*=\s*(["'])[^'"]*\1/gi, 'stroke-width="'+strokeWidth+'"');
    }
    return svg.replace(/<svg\b[^>]*>/i, tag => {
      const root = tag.replace(/\s(?:width|height)\s*=\s*(["'])[^'"]*\1/gi, '').replace(/\s*\/?>$/, '');
      return root+' width="'+size+'" height="'+size+'"'+(tag.endsWith('/>') ? '/>' : '>');
    });
  }

  function makeIndex(catalog) {
    if (!catalog || !Array.isArray(catalog.categories) || !Array.isArray(catalog.icons)) {
      throw Error('图标清单格式有误。');
    }
    const projects = [{id:'common', label:'通用'}, ...(catalog.projects || [])];
    const projectLabels = new Map(projects.map(p => [p.id, p.label]));
    const categories = new Map(catalog.categories.map(c => [c.id, c]));
    const byName = new Map();
    const entries = catalog.icons.map((meta, index) => {
      const icon = {...meta, project:meta.project || 'common'};
      const category = categories.get(icon.category);
      if (!category || !projectLabels.has(icon.project) || typeof icon.name !== 'string' ||
          !/^[\p{L}\p{N}_-]+$/u.test(icon.name) || !/^[\p{L}\p{N}_-]+$/u.test(icon.category) || byName.has(icon.name)) {
        throw Error('离线图标元数据有误。');
      }
      icon.path = 'icons/'+icon.category+'/'+icon.name+'.svg';
      if (icon.hasOriginal) icon.originalPath = 'originals/'+icon.category+'/'+icon.name+'.svg';
      const text = [icon.name, icon.label, ...(icon.tags || []), category.label, category.english,
                    projectLabels.get(icon.project)].join(' ').toLowerCase();
      const entry = {icon, index, text};
      byName.set(icon.name, entry);
      return entry;
    });

    function list({projects:ids, category, query = ''} = {}) {
      if (ids !== undefined && !Array.isArray(ids)) throw TypeError('projects 需要项目编号数组。');
      const selected = ids === undefined ? null : new Set(ids);
      const words = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
      return copy(entries.filter(({icon, text}) =>
        (!selected || selected.has(icon.project)) && (!category || category === icon.category) &&
        words.every(word => text.includes(word))).map(({icon}) => icon));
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
          branch.categories.push({...copy(category), count:icons.length, icons});
          branch.count += icons.length;
        }
        tree.push(branch);
      }
      return tree;
    }
    return {byName, api:{projects:() => copy(projects), categories:() => copy(catalog.categories),
                         list, navigation}};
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
    const {byName, api} = makeIndex(catalog);
    const packs = new Map();
    async function svg(name, options = {}) {
      const entry = byName.get(name);
      if (!entry) throw Error('找不到图标：' + name);
      const n = Math.floor(entry.index / catalog.perPack);
      if (!packs.has(n)) {
        const key = 'pack-' + n;
        if (!blocks.has(key)) throw Error('离线 HTML 缺少图标包：' + n);
        packs.set(n, unzip(blocks.get(key)));
        blocks.delete(key);
      }
      const pack = await packs.get(n);
      const pair = pack[entry.index % catalog.perPack];
      if (!Array.isArray(pair) || typeof pair[0] !== 'string') throw Error('图标包数据有误。');
      return render((options.original && pair[1]) || pair[0], entry.icon, options);
    }

    async function mount(element, name, options = {}) {
      const source = await svg(name, options);
      const img = element.ownerDocument.createElement('img');
      img.alt = byName.get(name).icon.label || name;
      img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(source);
      element.replaceChildren(img);
      return img;
    }

    return Object.freeze({...api, svg, mount});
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

  const sdk = Object.freeze({open, openFile, fromHTML, fromCatalog});
  if (typeof window !== 'undefined') window.WinnerIcons = sdk;
  if (typeof module !== 'undefined' && module.exports) module.exports = sdk;
})();
