figma.showUI(__html__, { width: 360, height: 540, themeColors: true });

function targets(children) {
  const result = [];
  const seen = new Set();
  for (const selected of figma.currentPage.selection) {
    const nodes = children ? selected.children || [] : [selected];
    for (const node of nodes) {
      if (typeof node.exportAsync === 'function' && node.visible !== false && !seen.has(node.id)) {
        seen.add(node.id);
        result.push(node);
      }
    }
  }
  return result;
}

function selectionSummary() {
  figma.ui.postMessage({
    type: 'selection',
    selected: targets(false).length,
    children: targets(true).length
  });
}

function documentPrefix() {
  let hash = 2166136261;
  for (const character of figma.root.name) {
    hash = Math.imul(hash ^ character.codePointAt(0), 16777619);
  }
  return 'figma-' + (hash >>> 0).toString(36);
}

figma.on('selectionchange', selectionSummary);
let exporting = false;
figma.ui.onmessage = async message => {
  if (message.type === 'ready') {
    figma.ui.postMessage({type: 'prefix', value: documentPrefix(), projectLabel: figma.root.name});
    selectionSummary();
  }
  if (message.type !== 'export' || exporting) return;
  exporting = true;
  try {
    const prefix = message.prefix.trim();
    const projectLabel = (message.projectLabel || '').trim();
    if (projectLabel) {
      if (prefix === 'common' || prefix.length > 40 || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(prefix)) {
        throw new Error('项目标识须为 1–40 位小写字母或数字，中间可用单个连字符分隔。common 为保留标识。');
      }
      if (projectLabel === '通用') throw new Error('如需导入通用图标，请清空项目名称。');
    } else if (!/^[a-z][a-z0-9-]{0,39}$/.test(prefix)) {
      throw new Error('文件前缀须以小写字母开头，最多 40 位，可用数字和连字符。');
    }
    const nodes = targets(message.children);
    if (!nodes.length) throw new Error('请在画布中选择要导出的图层。');
    const names = new Set();
    const icons = [];
    for (const node of nodes) {
      const pair = node.name.match(/^([a-z0-9][a-z0-9_-]{0,119})\s*[|｜]\s*(.+)$/);
      const id = node.id.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
      const name = pair ? pair[1] : prefix + '-' + id;
      const label = (pair ? pair[2] : node.name).trim() || name;
      if (name.length > 120) throw new Error('图层编号过长，请将图层命名为「英文标识 | 中文名」。');
      if (names.has(name)) throw new Error('重复标识「' + name + '」，请修改图层名称。');
      names.add(name);
      const svg = await node.exportAsync({format:'SVG_STRING', svgOutlineText:true, svgIdAttribute:false});
      icons.push({name, label, category:message.category, tags:['Figma'], svg});
      figma.ui.postMessage({type:'progress', done:icons.length, total:nodes.length});
    }
    const bundle = {version:1, icons};
    if (projectLabel) bundle.project = {id:prefix, label:projectLabel};
    figma.ui.postMessage({type:'package', package:bundle});
  } catch (error) {
    figma.ui.postMessage({type:'error', message:String(error.message || error)});
  } finally {
    exporting = false;
  }
};
