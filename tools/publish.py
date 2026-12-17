"""Publish one verified build to the private Winner site with service access."""
import getpass
import gzip
import json
from pathlib import Path
import re
import subprocess
import tempfile

SITE = 'https://winner-icons-hub.codexrfv.chatgpt.site'
ROOT = Path(__file__).resolve().parents[1]

def package(dist):
    files = ['index.html','app.js','style.css','logo.svg','NOTICE.txt','catalog.js','winner-icons.zip']
    if (dist/'winner-web.zip').is_file():
        files.append('winner-web.zip')
    if (dist/'winner-figma.zip').is_file():
        files.append('winner-figma.zip')
    files += ['data/'+p.name for p in sorted((dist/'data').glob('*.js'))
              if re.fullmatch(r'[a-f0-9]{16}\.js',p.name)]
    manifest, payload = {}, bytearray()
    for path in files:
        if (dist/path).is_symlink():
            raise ValueError('拒绝发布符号链接')
        value = (dist/path).read_bytes()
        compress = not path.endswith('.zip')
        if compress:
            value = gzip.compress(value,mtime=0)
        manifest[path] = [len(payload),len(value),int(compress)]
        payload.extend(value)
    return json.dumps(manifest,separators=(',',':')).encode()+b'\n'+payload

def request(token, path, source=None):
    if not token or any(c in token for c in '"\r\n\\'):
        raise ValueError('无效的站点服务授权')
    args = ['curl','-q','--silent','--show-error','--max-time','180',
            '--fail','--config','-','--proto','=https']
    if source is not None:
        args += ['-H','Content-Type: application/octet-stream','--upload-file',str(source)]
    # Supply authorization through stdin, with redirects disabled.
    auth = 'header = "OAI-Sites-Authorization: Bearer '+token+'"\n'
    out = subprocess.run(args+[SITE+'/'+path],input=auth.encode(),stdout=subprocess.PIPE,check=True)
    return out.stdout

def same_page(delivered, expected):
    if delivered == expected:
        return True
    # Cloudflare can append its challenge script immediately before </body>.
    prefix, marker, tail = expected.rpartition(b'</body>')
    if not marker or not delivered.startswith(prefix) or not delivered.endswith(marker+tail):
        return False
    injected = delivered[len(prefix):-len(marker+tail)]
    return (injected.startswith(b'<script>(function()') and injected.endswith(b'</script>')
            and injected.count(b'<script>') == 1
            and b'/cdn-cgi/challenge-platform/' in injected)


def verify(token,root=ROOT):
    if not same_page(request(token,'index.html'),(root/'dist/index.html').read_bytes()):
        raise RuntimeError('线上首页与构建文件不一致')
    for file in ['catalog.js','app.js','style.css']:
        if request(token,file) != (root/'dist'/file).read_bytes():
            raise RuntimeError('上线内容核对失败 '+file)


def publish(token,root=ROOT):
    with tempfile.TemporaryDirectory() as d:
        artifact = Path(d)/'site.bundle'
        artifact.write_bytes(package(root/'dist'))
        result = json.loads(request(token,'_publish',artifact))
    if json.loads(request(token,'_version'))['version'] != result['version']:
        raise RuntimeError('站点版本不一致')
    verify(token,root)
    print('已验证在线版本',result['version'],flush=True)
    return result['version']

if __name__ == '__main__':
    publish(getpass.getpass('Sites 服务授权（隐藏输入） '))

