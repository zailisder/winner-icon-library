"""Build the offline gallery from cataloged SVG and image assets."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import xml.etree.ElementTree as ET

if __package__:
    from . import ai_icons
else:
    import ai_icons

ROOT = Path(__file__).resolve().parents[1]
PER_PACK = 96

def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))

def add(archive, path, content):
    entry = ZipInfo(str(path))
    entry.compress_type = ZIP_DEFLATED
    entry.external_attr = 0o100644 << 16
    archive.writestr(entry, content)

def write_pack(stage, manifest, pack):
    index = len(manifest['packs'])
    payload = f'window.iconPacks[{index}]={compact(pack)};\n'
    filename = 'data/' + hashlib.sha256(payload.encode()).hexdigest()[:16] + '.js'
    (stage / filename).write_text(payload, encoding='utf-8')
    manifest['packs'].append(filename)
    return index


def add_images(root, stage, archive, manifest, data, projects):
    categories = manifest['imageCategories']
    images = data.get('images', [])
    if not isinstance(categories, list) or not isinstance(images, list):
        raise ValueError('图片和图片分类须为数组')
    category_ids = set()
    for category in categories:
        key = category['id']
        if (not isinstance(key, str) or not re.fullmatch(r'[\w-]+', key) or key in category_ids
                or not all(isinstance(category.get(k), str) and category[k].strip() for k in ('label', 'english'))):
            raise ValueError('图片分类无效或重复')
        category_ids.add(key)
    if not images:
        return
    if __package__:
        from .images import MAX_IMAGE_BYTES, image_dimensions
    else:
        from images import MAX_IMAGE_BYTES, image_dimensions
    names = set()
    mime_types = {'png':'image/png', 'jpg':'image/jpeg', 'webp':'image/webp', 'gif':'image/gif', 'mp4':'video/mp4'}
    project_ids = projects | {'common'}
    for item in images:
        name, category, fmt = item['name'], item['category'], item['format']
        if (not isinstance(name,str) or not re.fullmatch(r'[\w-]+',name) or name.casefold() in names
                or category not in category_ids or fmt not in mime_types):
            raise ValueError(f'图片名称、分类或格式无效或重复 {name}')
        names.add(name.casefold())
        if item.get('project','common') not in project_ids:
            raise ValueError(f'图片项目未登记 {name}')
        if (not isinstance(item.get('label'),str) or not item['label'].strip()
                or not isinstance(item.get('tags'),list) or not all(isinstance(tag,str) for tag in item['tags'])):
            raise ValueError(f'图片名称或标签无效 {name}')
        relative = Path('images',category,name+'.'+fmt)
        path = root / relative
        symlink = any(p.is_symlink() for p in (path, path.parent, path.parent.parent))
        if item['path'] != relative.as_posix() or symlink or not path.is_file():
            raise ValueError(f'图片路径无效 {relative}')
        if (not all(type(item.get(k)) is int and item[k] > 0 for k in ('bytes','width','height'))
                or item['bytes'] != path.stat().st_size or item['bytes'] > MAX_IMAGE_BYTES):
            raise ValueError(f'图片文件大小或尺寸无效 {relative}')
        raw = path.read_bytes()
        if len(raw) != item['bytes'] or image_dimensions(raw, fmt) != (item['width'],item['height']):
            raise ValueError(f'图片尺寸或格式不符 {relative}')
        add(archive, relative.as_posix(), raw)
        url = 'data:' + mime_types[fmt] + ';base64,' + base64.b64encode(raw).decode('ascii')
        vector_url = None
        vector_fields = ('svgPath','svgBytes','svgWidth','svgHeight')
        if any(key in item for key in vector_fields):
            if fmt != 'png':
                raise ValueError('配套 SVG 需要 PNG 主文件')
            if __package__:
                from .ingest import checked_image_svg
            else:
                from ingest import checked_image_svg
            vector = relative.with_suffix('.svg')
            svg = checked_image_svg(root, vector, item)
            add(archive, vector.as_posix(), svg)
            vector_url = 'data:image/svg+xml;base64,' + base64.b64encode(svg).decode('ascii')
        pair = [url, vector_url]
        if 'scales' in item or 'scale' in item:
            if __package__:
                from .ingest import density_records
            else:
                from ingest import density_records
            variants = {}
            for key,row in density_records(item,relative).items():
                if int(key) == item['scale']:
                    continue
                variant = root/row['path']
                if (variant.is_symlink() or not variant.is_file() or variant.stat().st_size != row['bytes']
                        or row['bytes'] > MAX_IMAGE_BYTES):
                    raise ValueError(f'倍率图片文件无效 {variant}')
                blob = variant.read_bytes()
                if len(blob) != row['bytes'] or image_dimensions(blob,fmt) != (row['width'],row['height']):
                    raise ValueError(f'倍率图片尺寸或格式不符 {variant}')
                add(archive,row['path'],blob)
                variants[key] = 'data:'+mime_types[fmt]+';base64,'+base64.b64encode(blob).decode('ascii')
            pair.append(variants)
        index = write_pack(stage, manifest, [pair])
        fields = ('name','label','category','tags','format','width','height','bytes','path','project','previewOnDark','scale','scales') + vector_fields
        manifest['images'].append({**{k:item[k] for k in fields if k in item}, 'pack':index})


def prepare(root, stage):
    shutil.copytree(root/'web', stage, dirs_exist_ok=True)
    # Share the SDK's SVG renderer with both the gallery and its standalone build.
    sdk, app = root/'winner-icons.js', stage/'app.js'
    if sdk.is_file() and app.is_file():
        app.write_bytes(sdk.read_bytes() + b'\n;\n' + app.read_bytes())
    shutil.copyfile(root/'NOTICE.txt', stage/'NOTICE.txt')
    if (root/'docs/sync.md').is_file():
        shutil.copyfile(root/'docs/sync.md',stage/'sync.md')
    (stage/'data').mkdir()
    data = json.loads((root/'catalog.json').read_text(encoding='utf-8'))
    categories = {c['id'] for c in data['categories']}
    if len(categories) != len(data['categories']):
        raise ValueError('分类编号重复')
    seen = set()
    keywords = {}
    for intent, spec in ai_icons.read_intents(root).items():
        for label in spec['icons']:
            keywords[label] = [intent, *spec['aliases']]
    projects = data.get('projects',[])
    ids = {p['id'] for p in projects}
    if 'common' in ids or len(ids)!=len(projects):
        raise ValueError('项目编号重复')
    manifest = dict(projects=projects, categories=data['categories'], icons=[], perPack=PER_PACK,
                    packs=[], imageCategories=data.get('imageCategories', []), images=[])
    with ZipFile(stage/'winner-icons.zip', 'w') as archive:
        for path in ['NOTICE.txt','catalog.json']:
            add(archive, path, (root/path).read_bytes())
        if (root/'winner-icons.js').is_file():
            add(archive,'winner-icons.js',(root/'winner-icons.js').read_bytes())
        icons = data['icons']
        for start in range(0,len(icons),PER_PACK):
            pack = []
            for item in icons[start:start+PER_PACK]:
                name, category = item['name'],item['category']
                if item.get('project') and item['project'] not in ids:
                    raise ValueError('项目未登记 '+name)
                if (name in seen or category not in categories or
                    not all(re.fullmatch(r'[\w-]+',v) for v in (name,category))):
                    raise ValueError(f'图标名或分类无效或重复 {category}/{name}')
                seen.add(name)
                pair = []
                regular = False
                for folder in ('icons','originals'):
                    if folder == 'originals' and not item.get('hasOriginal'):
                        pair.append(None)
                        continue
                    path = Path(folder,category,name+'.svg')
                    raw = (root/path).read_text(encoding='utf-8')
                    element = ET.fromstring(raw)
                    if element.tag != '{http://www.w3.org/2000/svg}svg':
                        raise ValueError(f'不支持的 SVG 根节点 {path}')
                    if folder == 'icons' and item.get('collection') == 'necle':
                        regular = ai_icons.is_regular(item, *ai_icons.drawing(element))
                    add(archive,path.as_posix(),raw)
                    pair.append(raw.strip())
                pack.append(pair)
                manifest['icons'].append({k:item[k] for k in
                    ('name','label','category','project','collection','tags','variant','renderMode',
                     'originalSize','viewBox','previewOnDark','hasOriginal','colorMode') if item.get(k)})
                if regular:
                    manifest['icons'][-1]['isRegular'] = True
                    if item.get('label') in keywords:
                        manifest['icons'][-1]['aliases'] = keywords[item['label']]
            write_pack(stage, manifest, pack)
        add_images(root, stage, archive, manifest, data, ids)
    plugin = root/'figma-plugin'
    manifest['hasPlugin'] = (plugin/'manifest.json').is_file()
    if manifest['hasPlugin']:
        with ZipFile(stage/'winner-figma.zip','w') as archive:
            for path in sorted(plugin.iterdir()):
                if path.is_file() and path.suffix in {'.html','.js','.json','.md','.css'}:
                    add(archive,path.name,path.read_bytes())
    repository = os.getenv('GITHUB_REPOSITORY','zailisder/winner-icon-library')
    if re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repository):
        manifest['repository'] = 'https://github.com/'+repository
    (stage/'catalog.js').write_text('window.iconCatalog='+compact(manifest)+';\n',encoding='utf-8')
    return len(seen)

def build(root=ROOT, out=ROOT/'dist'):
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent,prefix='.winner-build-') as tmp:
        stage = Path(tmp)
        count = prepare(root,stage)
        out.mkdir(exist_ok=True)
        (out/'data').mkdir(exist_ok=True)
        chunks = set((stage/'data').iterdir())
        active = {c.name for c in chunks}
        for chunk in chunks:
            chunk.replace(out/'data'/chunk.name)
        for file in sorted(stage.iterdir(),key=lambda f:f.name=='catalog.js'):
            if file.is_file():
                file.replace(out/file.name)
        # All chunks are content-addressed. Remove leftovers only after the index is live.
        for old in (out/'data').glob('*.js'):
            if old.name not in active:
                old.unlink()
        if (root/'winner-icons.js').is_file() and (root/'tools/standalone.py').is_file():
            if __package__:
                from .standalone import make_standalone
            else:
                from standalone import make_standalone
            make_standalone(out,stage/'offline.html')
            with ZipFile(stage/'winner-web.zip','w') as archive:
                add(archive,'winner-icons/index.html',(stage/'offline.html').read_bytes())
                for filename in ['winner-icons.js','NOTICE.txt']:
                    add(archive,'winner-icons/'+filename,(root/filename).read_bytes())
                if (root/'examples/use-icons.html').is_file():
                    add(archive,'example.html',(root/'examples/use-icons.html').read_bytes())
            (stage/'winner-web.zip').replace(out/'winner-web.zip')
    return count

if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--standalone',action='store_true',help='同时生成可独立打开的根目录 index.html')
    args=parser.parse_args()
    count = build()
    pictures = len(json.loads((ROOT/'catalog.json').read_text(encoding='utf-8')).get('images', []))
    print(f'已构建 {count:,} 个图标、{pictures:,} 张图片 · dist/index.html')
    if args.standalone:
        with ZipFile(ROOT/'dist/winner-web.zip') as archive:
            data=archive.read('winner-icons/index.html')
        ai_icons.update_files(ROOT, data)
        print('已生成离线单文件 index.html 和 ai/ 取用目录')
