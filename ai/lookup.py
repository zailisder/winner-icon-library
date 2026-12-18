"""Read a Winner icon group from the local AI directory or only the required GitHub files."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen

DIRECTORY = Path(__file__).resolve().parent
REPOSITORY = 'zailisder/winner-icon-library'


@lru_cache(maxsize=None)
def read_asset(path, remote):
    if not re.fullmatch(r'ai/(?:(?:categories|projects)/[\w-]+|index|regular)\.json|icons/[\w-]+/[\w-]+\.svg', path):
        raise ValueError('无效的图标库路径 ' + path)
    if not remote:
        if path.startswith('ai/'):
            data = (DIRECTORY / path[3:]).read_bytes()
        else:
            data = (DIRECTORY.parent / path).read_bytes()
    else:
        api = f'https://api.github.com/repos/{REPOSITORY}/contents/{path}?ref=main'
        raw = f'https://raw.githubusercontent.com/{REPOSITORY}/main/{path}'
        for url in (api, raw):
            try:
                request = Request(url, headers={'Accept': 'application/vnd.github.raw+json'})
                with urlopen(request, timeout=10) as response:
                    data = response.read()
                break
            except OSError:
                if url == raw:
                    raise
    return json.loads(data) if path.endswith('.json') else data.decode('utf-8').strip()


def normalized(term):
    return re.sub(r'[\s_-]+', '', term.casefold())


def lookup(index, project, args):
    candidates = {}
    common = {}
    for term, spec in index['intents'].items():
        for word in [term, *spec['aliases']]:
            common[normalized(word)] = spec['paths']
    if project:
        for row in read_asset(project['file'], args.remote):
            candidates.setdefault(normalized(row[1]), []).append(row[0])
        # Prefer the original project names. Only use a synonym if unambiguous.
        for term, spec in index['intents'].items():
            words = [normalized(w) for w in [term, *spec['aliases']]]
            hits = [candidates[w] for w in set(words) if w in candidates]
            if len(hits) == 1:
                for word in words:
                    candidates.setdefault(word, hits[0])
    else:
        candidates = common
    matches, missing = [], []
    for query in args.terms:
        paths = candidates.get(normalized(query))
        if not paths:
            missing.append(query)
            continue
        path = paths[0]
        matches.append(dict(query=query, path=path, alternatives=paths[1:]))
    result = dict(matches=matches, missing=missing)
    if project:
        result['project'] = project['label']
        result['review'] = '项目图标保留设计原稿，使用前核对同组尺寸、线宽和样式。'
        if len(matches) > 1:
            paths = [item['path'] for item in matches]
            result['issues'] = check(index, project, args, paths)['issues']
        if missing:
            result['commonAlternatives'] = {term: common[normalized(term)] for term in missing
                                            if normalized(term) in common}
    else:
        result['profile'] = index['profile']
    if args.svg and matches and not result.get('issues'):
        pack = {} if project else read_asset(index['pack'], args.remote)
        for item in matches:
            path = item['path']
            item['svg'] = pack.get(path) or read_asset(path, args.remote)
    return result


def check(index, project, args, paths):
    # Only open shards for the group being checked. An unknown path never becomes a URL.
    categories = {entry['id']: entry['file'] for entry in index['categories']}
    files = set()
    rows = {}
    if project:
        files.add(project['file'])
    else:
        for intent in index['intents'].values():
            for path in intent['paths']:
                rows[path] = [path, None, 'necle', 18, 'outline', 1.5]
        for path in paths:
            parts = path.split('/')
            if path not in rows and len(parts) == 3 and parts[1] in categories:
                files.add(categories[parts[1]])
    for file in files:
        rows.update((row[0], row) for row in read_asset(file, args.remote))
    issues = []
    reference = None
    for path in paths:
        row = rows.get(path)
        if not row:
            issues.append([path, '不在所选项目或通用库内'])
            continue
        family, grid, style, width = row[2:]
        if project:
            if not grid or style == 'review' or (style == 'outline' and not width):
                issues.append([path, '项目原稿需要在页面中核对线宽与样式'])
            if args.size and grid != args.size:
                issues.append([path, '与指定显示尺寸不一致'])
            if reference is None:
                reference = row[2:]
            elif row[2:] != reference:
                issues.append([path, '同组规格不一致'])
        else:
            size = args.size or index['profile']['size']
            if (family, grid, style, width) != ('necle', size, 'outline', 1.5):
                issues.append([path, f'请使用 Necle {size} px 线框版，主线宽 1.5'])
    return dict(checked=len(paths), issues=issues)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('terms', nargs='+', help='多个业务用途，或 --check 后的仓库路径')
    parser.add_argument('--remote', action='store_true', help='从 GitHub 按需取文件')
    parser.add_argument('--project', help='项目名称或 ID，默认通用库')
    parser.add_argument('--size', type=int, help='校验时的显示尺寸，通用默认 18')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='检查同组路径的视觉规格')
    mode.add_argument('--svg', action='store_true', help='直接返回首选 SVG 源码')
    args = parser.parse_args()
    if args.size is not None and (not args.check or args.size < 1):
        parser.error('--size 仅供 --check 使用，必须为正整数')
    index = read_asset('ai/index.json', args.remote)
    project = None
    if args.project not in (None, 'common', '通用', '通用图标'):
        found = [p for p in index['projects'] if args.project in (p['id'], p['label'])]
        if len(found) != 1:
            parser.error('找不到唯一项目，请使用索引中的项目 ID')
        project = found[0]
    result = check(index, project, args, args.terms) if args.check else lookup(index, project, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result.get('missing') or result.get('issues') else 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        sys.exit('取图失败，请核对文件或 GitHub 连接。' + str(exc))
