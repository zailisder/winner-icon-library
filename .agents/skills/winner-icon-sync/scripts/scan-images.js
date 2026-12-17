// Paste the complete file as the async body of use_figma.
const ROOT_ID = 'PAGE_OR_FRAME_ID';
const OFFSET = 0;
const LIMIT = 80;

if (!Number.isSafeInteger(OFFSET) || OFFSET < 0) throw new Error('OFFSET 必须为非负整数');
const root = await figma.getNodeByIdAsync(ROOT_ID);
if (!root || root.type === 'DOCUMENT') throw new Error('请指定可访问的页面或素材范围节点');
let page = root;
let rootHidden = false;
while (page && page.type !== 'PAGE') {
  if (page.visible === false || page.opacity === 0 || page.isMask === true) rootHidden = true;
  page = page.parent;
}
if (!page) throw new Error('无法定位节点所在页面');
if (figma.currentPage.id !== page.id) await figma.setCurrentPageAsync(page);

const artworkTypes = new Set(['FRAME', 'GROUP', 'COMPONENT', 'INSTANCE', 'BOOLEAN_OPERATION']);
const artworkNames = /背景|壁纸|底图|插画|插图|配图|手绘|品牌标识|品牌图|品牌标志|徽标|商标|横幅|海报|纹理|装饰图|空状态|缺省图|摄影|照片|\b(?:bg|background|backdrop|wallpaper|illustration|artwork|logo|wordmark|logotype|hero|banner|texture|photo|empty state)s?\b/i;
const categoryNames = /^(?:背景(?:图|贴图)?|插画|插图|品牌标识|横幅广告|纹理装饰|摄影图片|空状态|backgrounds?|illustrations?|logos?|banners?|textures?|photos?)$/i;
const screenNames = /页面|大屏|全屏|界面|整屏|画板|\b(?:screen|desktop|dashboard|artboard|page|iphone|android|ipad)\b/i;
const galleryNames = /图集|合集|图库|素材库|资源库|插画库|素材集|\b(?:gallery|library|collection|assets|sheet)\b/i;

// Stack order follows Figma's children array. Keep subtree ends so exporting
// one complete illustration can skip its internal layers in the output pass.
function layerWords(node) {
  return String(node.name || '').replace(/([a-z0-9])([A-Z])/g,'$1 $2').replace(/[_/-]+/g,' ');
}

// Figma returns a complete Uint8Array. Inspect only the signature, then keep
// only the classification in the cache. A local GIF checksum binds the original to the scan.
const imageSignatures = new Map();
async function imageSignature(hash) {
  if (!hash || typeof figma.getImageByHash !== 'function') return 'unverified';
  if (imageSignatures.has(hash)) return imageSignatures.get(hash);
  let kind = 'unverified';
  try {
    const image = figma.getImageByHash(hash);
    if (image) {
      const b = await image.getBytesAsync();
      const tag = (start, length) => String.fromCharCode(...b.slice(start, start+length));
      if (['GIF87a','GIF89a'].includes(tag(0,6))) kind = 'gif';
      else if ((b[0]===137 && tag(1,7)==='PNG\r\n\x1a\n')
               || (b[0]===255 && b[1]===216 && b[2]===255)
               || (tag(0,4)==='RIFF' && tag(8,4)==='WEBP')) kind = 'not-gif';
    }
  } catch {
    // The caller must resolve this particular layer before delivering a still.
  }
  imageSignatures.set(hash,kind);
  return kind;
}

async function inspectMedia(node, formats) {
  const required = new Set(), evidence = new Set(), originals = new Set();
  let unverified = false, fill = false;
  function requireFormat(format, source) { required.add(format); evidence.add(source); }
  for (const fmt of formats) {
    if (fmt==='GIF' || fmt==='MP4') requireFormat(fmt.toLowerCase(), 'export');
  }
  const suffix = /\.(gif|mp4)$/i.exec(String(node.name || '').trim());
  if (suffix) requireFormat(suffix[1].toLowerCase(), 'filename');
  for (const paint of Array.isArray(node.fills) ? node.fills : []) {
    if (paint.visible === false || paint.opacity === 0) continue;
    if (paint.type === 'VIDEO') {
      fill = true;
      requireFormat('mp4','video-fill');
    } else if (paint.type === 'IMAGE') {
      fill = true;
      const kind = await imageSignature(paint.imageHash);
      if (kind === 'gif') {
        requireFormat('gif','image-signature');
        if (/^[0-9a-f]{40}$/i.test(paint.imageHash)) originals.add(paint.imageHash.toLowerCase());
      }
      if (kind === 'unverified') unverified = true;
    }
  }
  return {fill, unverified, originals:[...originals], required:[...required].sort(), evidence:[...evidence]};
}

const rows = [];
const stack = rootHidden ? [] : [{node:root, parent:-1}];
while (stack.length) {
  const {node, parent} = stack.pop();
  if (node.visible === false || node.opacity === 0 || node.isMask === true) continue;
  const words = layerWords(node);
  const formats = [];
  for (const setting of node.exportSettings || []) {
    const fmt = String(setting.format || '').toUpperCase().replace(/^JPEG$/,'JPG');
    if (['PNG','JPG','WEBP','GIF','MP4'].includes(fmt) && !formats.includes(fmt)) formats.push(fmt);
  }
  const media = await inspectMedia(node, formats);
  const children = node.children || [];
  const i = rows.length;
  rows.push({
    node, parent, end:i+1, formats, media, fill:media.fill,
    semantic:artworkTypes.has(node.type) && artworkNames.test(words),
    screen:screenNames.test(words), gallery:galleryNames.test(words), category:categoryNames.test(words.trim()),
    large:node.width >= 320 && node.height >= 500 && node.width * node.height >= 210000,
    childExports:0, childMatches:0, matchingBranches:0, subtreeNeedsOriginal:media.required.length > 0 || media.unverified
  });
  for (let c = children.length-1; c >= 0; c--) stack.push({node:children[c], parent:i});
}

for (let i = rows.length-1; i > 0; i--) {
  const item = rows[i], parent = rows[item.parent];
  parent.end = Math.max(parent.end, item.end);
  if (item.subtreeNeedsOriginal) parent.subtreeNeedsOriginal = true;
  parent.childExports += item.childExports + Number(item.formats.length > 0);
  const matches = item.childMatches + Number(item.fill || item.semantic || item.formats.length > 0);
  parent.childMatches += matches;
  if (matches) parent.matchingBranches++;
}

const vectorTypes = new Set([...artworkTypes,'VECTOR','ELLIPSE','LINE','RECTANGLE','POLYGON','STAR','TEXT']);
const iconGroupName = /^(?:图标(?:组|库|集)?|icons?|icon (?:set|library))$/i;
function artworkContext(node, inIconGroup=false) {
  // Within a dedicated icon group, these English words also name camera/gallery glyphs.
  const name = layerWords(node);
  const words = inIconGroup ? name.replace(/\b(?:photos?|images?)\b/gi,' ') : name;
  return artworkNames.test(words) || /品牌|贴图|图片|相片|\b(?:brand|branding|image|bitmap|raster)\b/i.test(words);
}

// A size hint is never proof of SVG delivery. Reconciliation must match this
// candidate's node identity to a current-batch or existing project SVG.
function iconSizedVector(node) {
  if (!(Number.isFinite(node.width) && node.width > 0 && node.width <= 64
     && Number.isFinite(node.height) && node.height > 0 && node.height <= 64)) return false;
  let inIconGroup = false;
  for (let scope = node.parent; scope && scope.type !== 'DOCUMENT'; scope = scope.parent) {
    if (artworkContext(scope)) return false;
    if (iconGroupName.test(layerWords(scope).trim())) inIconGroup = true;
  }
  const pending = [node];
  while (pending.length) {
    const part = pending.pop();
    if (part.visible === false || part.opacity === 0) continue;
    if (!vectorTypes.has(part.type) || artworkContext(part, inIconGroup)) return false;
    for (const paints of [part.fills, part.strokes]) {
      if (paints === undefined) continue;
      if (!Array.isArray(paints) || paints.some(p =>
        (p.type === 'IMAGE' || p.type === 'VIDEO') && p.visible !== false && p.opacity !== 0)) return false;
    }
    // A mask is not a separate candidate, but its paints affect this export.
    for (const child of part.children || []) pending.push(child);
  }
  return true;
}

let total = 0, unverifiedSourceCount = 0, formatConflictCount = 0;
const candidates = [];
function add(item, reason, fillOnly=false) {
  const index = total++;
  const {required,evidence,unverified} = item.media;
  if (unverified) unverifiedSourceCount++;
  if (required.length > 1) formatConflictCount++;
  if (index < OFFSET || candidates.length >= LIMIT) return;
  const {node} = item;
  const record = {id:node.id, name:node.name, reason, type:node.type};
  if (item.parent >= 0) record.group = rows[item.parent].node.name;
  if (Number.isFinite(node.width) && Number.isFinite(node.height)) {
    record.width = node.width;
    record.height = node.height;
  }
  if (item.media.originals.length) record.gifChecksums = item.media.originals;
  if (required.length === 1) record.requiredFormat = required[0];
  if (required.length > 1) {
    record.formatConflict = true;
    record.requiredFormats = required;
  }
  if (evidence.length) record.formatEvidence = evidence;
  if (unverified) record.sourceFormatUnverified = true;
  if (reason === 'export') {
    record.formats = item.formats;
    if (!item.subtreeNeedsOriginal && iconSizedVector(node)) record.iconSizedVector = true;
  }
  if (fillOnly) record.fillOnly = true;
  candidates.push(record);
}

// Preserve the static-container grouping, while keeping nested animations
// and unreadable originals individually available for exact-format review.
let coveredUntil = 0;
for (let i = 0; i < rows.length; i++) {
  const item = rows[i], type = item.node.type;
  const needsOwnRecord = item.media.required.length > 0 || item.media.unverified;
  if (i < coveredUntil && !needsOwnRecord) continue;
  const reason = item.formats.length ? 'export' : item.fill ? 'fill'
    : (item.semantic || needsOwnRecord) ? 'semantic' : null;
  // A screen export preset often exists for hand-off screenshots. Keep its
  // independently marked assets. Image paint on the screen is a fill-only asset.
  const marked = item.formats.length > 0;
  const organizingNode = type === 'SECTION' || type === 'COMPONENT_SET';
  const gallery = type === 'PAGE' || (organizingNode && (!marked || item.childExports > 0))
    || (item.gallery && item.childMatches > 0) || (!marked && item.category && item.matchingBranches > 1);
  const screen = !item.semantic && item.end > i+1
    && (item.screen || (item.large && (marked ? item.childExports : item.childMatches) > 0));
  if (gallery || screen || (!item.formats.length && item.childExports > 0)) {
    if (needsOwnRecord && type !== 'PAGE') add(item,reason,item.fill && reason === 'fill');
    else if (item.fill && type !== 'PAGE') add(item,'fill',true);
    continue;
  }
  if (reason) {
    add(item, reason);
    coveredUntil = Math.max(coveredUntil, item.end);
  }
}
return {
  scanVersion:2, rootId:root.id, scanned:rows.length, total, offset:OFFSET, candidates, unverifiedSourceCount, formatConflictCount,
  nextOffset:OFFSET+candidates.length < total ? OFFSET+candidates.length : null
};
