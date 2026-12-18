"""Produce static, read-only icon indexes. Never modify the source SVGs."""
from collections import defaultdict
import json
import math
import re
import xml.etree.ElementTree as ET


def drawing(svg):
    """Use the actual coordinate grid and painted strokes, not the wrapper's defaults."""
    values = re.split(r'[\s,]+', svg.get('viewBox', '').strip())
    grid = None
    if len(values) == 4:
        try:
            w, h = map(float, values[2:])
            if w == h and w > 0 and math.isfinite(w):
                grid = int(w) if w.is_integer() else w
        except ValueError:
            pass
    widths = set()
    pending = [(svg, 'none', '1')]
    while pending:
        node, inherited_stroke, inherited_width = pending.pop()
        if ('style' in node.attrib or 'vector-effect' in node.attrib or
                not re.fullmatch(r'(?:translate\([^()]+\)\s*)*', node.get('transform', ''))):
            return grid, None
        tag = node.tag.rsplit('}', 1)[-1]
        if tag in ('defs', 'clipPath', 'mask'):
            continue
        stroke = node.get('stroke', inherited_stroke)
        width = node.get('stroke-width', inherited_width)
        pending.extend((child, stroke, width) for child in node)
        if tag in ('path','circle','rect','ellipse','line','polyline','polygon') and stroke not in ('none','transparent'):
            try:
                widths.add(float(width))
            except ValueError:
                return grid, None
    if len(widths) == 1:
        width = widths.pop()
        if width > 0 and math.isfinite(width):
            return grid, width
    return grid, None


def is_regular(item, grid, width):
    return (not item.get('project') and item.get('collection') == 'necle'
            and item.get('variant') == 'outline' and item.get('originalSize') == [18, 18]
            and grid == 18 and width == 1.5)


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n').encode()


def read_intents(root):
    source = root / 'tools/icon-intents.json'
    return json.loads(source.read_text(encoding='utf-8')) if source.is_file() else {}


def generate(root):
    catalog = json.loads((root / 'catalog.json').read_text(encoding='utf-8'))
    intents = read_intents(root)
    categories, projects = defaultdict(list), defaultdict(list)
    regular = {}
    for item in catalog['icons']:
        category, name = item['category'], item['name']
        path = f'icons/{category}/{name}.svg'
        svg = ET.parse(root / path).getroot()
        grid, weight = drawing(svg)
        family = item.get('collection', 'custom')
        variant = item.get('variant') or 'review'
        if weight and svg.get('fill') == 'none' and all(n.get('fill', 'none') == 'none' for n in svg.iter()):
            variant = 'outline'
        label = item.get('label') or name
        row = [path, label, family, grid, variant, weight]
        if item.get('project'):
            projects[item['project']].append(row)
        else:
            categories[category].append(row)
            if is_regular(item, grid, weight):
                regular[label] = path

    files = {}

    def sections(groups, rows, directory):
        entries = []
        for group in groups:
            key = group['id']
            if key not in rows:
                continue
            if not re.fullmatch(r'[\w-]+', key):
                raise ValueError('索引分组编号无效')
            file = f'ai/{directory}/{key}.json'
            files[file] = b'[\n' + b',\n'.join(encoded(row).rstrip() for row in rows[key]) + b'\n]\n'
            entries.append(dict(id=key, label=group.get('label', key), count=len(rows[key]), file=file))
        return entries

    quick = {}
    pack = {}
    for term, intent in intents.items():
        labels = [label for label in intent['icons'] if label in regular]
        paths = [regular[label] for label in labels]
        if paths:
            quick[term] = dict(aliases=list(dict.fromkeys(intent['aliases'] + labels)), paths=paths)
            pack[paths[0]] = (root / paths[0]).read_text(encoding='utf-8').strip()
    index = dict(version=1, profile=dict(family='necle', size=18, style='outline', stroke=1.5),
                 pack='ai/regular.json', intents=quick,
                 columns=['path', 'label', 'family', 'grid', 'style', 'stroke'],
                 categories=sections(catalog['categories'], categories, 'categories'),
                 projects=sections(catalog.get('projects', []), projects, 'projects'))
    # Keep individual SVGs and intents addressable even in line-oriented readers.
    files['ai/regular.json'] = (json.dumps(pack, ensure_ascii=False, indent=1) + '\n').encode()
    files['ai/index.json'] = (json.dumps(index, ensure_ascii=False, indent=1) + '\n').encode()
    return files


def update_files(root, html):
    """Commit the generated indexes and standalone page together, including removed groups."""
    if __package__:
        from .ingest import save_batch
    else:
        from ingest import save_batch

    files = generate(root)
    changes = {}
    ai = root / 'ai'
    for folder in (ai, ai / 'categories', ai / 'projects'):
        if folder.is_symlink():
            raise ValueError('AI 索引目录不能是符号链接')
    previous = ai / 'index.json'
    if previous.is_file() and not previous.is_symlink():
        prior = json.loads(previous.read_text(encoding='utf-8'))
        for group in prior['categories'] + prior['projects']:
            name = group['file']
            if name not in files and re.fullmatch(r'ai/(?:categories|projects)/[\w-]+\.json', name):
                if (root / name).is_file():
                    changes[root / name] = None
    for name, content in files.items():
        target = root / name
        if target.is_symlink() or not target.is_file() or target.read_bytes() != content:
            changes[target] = content
    changes[root / 'index.html'] = html
    if any(path.is_symlink() for path in changes):
        raise ValueError('生成目标不能是符号链接')
    save_batch(root, changes)
