"""Build a project-scoped .winner.json from local Figma SVG exports and an inventory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit, unquote
from unicodedata import normalize


def digest(value, width):
    return hashlib.sha256(value.encode()).hexdigest()[:width]


def prepare(data, folder, catalog):
    link = urlsplit(data["link"])
    match = re.match(r"^/(?:design|file)/([a-zA-Z0-9]+)(?:/branch/([a-zA-Z0-9]+))?(?:/|$)",link.path)
    if link.scheme!="https" or link.hostname not in {"figma.com","www.figma.com"} or not match:
        raise ValueError("需要可读的 Figma 设计文件或节点链接")
    key=match.group(2) or match.group(1)
    title=normalize("NFC",data["project"].strip())
    if not title or title=="通用" or len(title)>100:
        raise ValueError("请提供清晰的项目名称，通用为保留菜单")
    known=catalog.get("projects",[])
    existing=next((p for p in known if p["label"].casefold()==title.casefold()),None)
    project_id=data.get("projectId") or (existing or {}).get("id") or "figma-"+digest(key,14)
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",project_id) or len(project_id)>40 or project_id=="common":
        raise ValueError("项目标识无效")
    if existing and existing["id"]!=project_id:
        raise ValueError("请复用已存在的同名项目标识")
    prior=next((p for p in known if p["id"]==project_id),None)
    if prior and prior["label"]!=title and not data.get("rename"):
        raise ValueError("该文件已关联其他菜单，请沿用已有项目名称或为不同项目指定独立 projectId")
    old={i["name"]:i for i in catalog["icons"]}
    cats={c["id"] for c in catalog["categories"]}
    seen=set()
    items=[]
    for node in data["nodes"]:
        node_id=unquote(str(node["id"])).replace("-",":")
        if not re.fullmatch(r"I?\d+:\d+(?:;I?\d+:\d+)*",node_id) or node_id in seen:
            raise ValueError("节点编号重复或无效 "+node_id)
        seen.add(node_id)
        local="fig-"+digest(key+"/"+node_id,18)
        file=folder/node["file"]
        if (file.is_symlink() or file.suffix.lower()!=".svg" or not file.is_file() or
                not file.resolve().is_relative_to(folder.resolve()) or file.stat().st_size>8_000_000):
            raise ValueError("需使用本批次目录内的有效 SVG 文件")
        label=node["label"].strip()
        prev=old.get(project_id+"--"+local)
        category=prev["category"] if prev else node.get("category","general")
        if category not in cats or not label:
            raise ValueError("图标缺少名称或分类无效")
        tags=node.get("tags",[])
        if not isinstance(tags,list) or not all(isinstance(t,str) for t in tags):
            raise ValueError("搜索标签应为字符串数组")
        items.append(dict(name=local,label=label,category=category,tags=list(dict.fromkeys(["Figma"]+tags)),
                          svg=file.read_text(encoding="utf-8-sig")))
    if not items:
        raise ValueError("未找到可导出的图标，已取消导入")
    return {"version":1,"project":{"id":project_id,"label":title},"icons":items}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory",type=Path)
    parser.add_argument("--repo",type=Path,default=Path.cwd())
    parser.add_argument("--out",type=Path,required=True,help="目录，默认只生成并校验，未通过校验时不落盘")
    opts=parser.parse_args()
    repo=opts.repo.resolve()
    source=opts.inventory.resolve()
    data=json.loads(source.read_text(encoding="utf-8"))
    catalog=json.loads((repo/"catalog.json").read_text(encoding="utf-8"))
    package=prepare(data,source.parent,catalog)
    payload=(json.dumps(package,ensure_ascii=False,separators=(",",":"))+"\n").encode()
    if len(payload)>64_000_000:
        raise ValueError("请将批次分组到每包 64 MB 以内")
    target=opts.out.resolve()
    target.mkdir(parents=True,exist_ok=True)
    filename=package["project"]["id"]+"-"+hashlib.sha256(payload).hexdigest()[:16]+".winner.json"
    with tempfile.TemporaryDirectory(dir=target,prefix=".winner-check-") as tmp:
        path=Path(tmp)/filename
        path.write_bytes(payload)
        subprocess.run([sys.executable,str(repo/"tools/ingest.py"),str(path),"--dry-run"],cwd=repo,check=True)
        os.replace(path,target/filename)
    print(json.dumps(dict(project=package["project"],count=len(package["icons"]),file=str(target/filename)),ensure_ascii=False))

if __name__=="__main__":
    try:
        main()
    except (ValueError, OSError, TypeError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit("准备失败："+str(error))
