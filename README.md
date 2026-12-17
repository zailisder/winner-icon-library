# Winner Icons

[打开私有图标库](https://winner-icons-hub.codexrfv.chatgpt.site/) · [下载 SVG 合集](https://winner-icons-hub.codexrfv.chatgpt.site/winner-icons.zip) · [下载 Figma 插件](https://winner-icons-hub.codexrfv.chatgpt.site/winner-figma.zip)

「全部图标」可以跨项目检索。「通用」保留原有 39 个子分类。新项目导入后会自动生成独立菜单。初始目录从 Winner TDesign 离线规范 v0.2.0 提取了 9,931 个图标。网站和 GitHub 仓库分别管理访问权限，开发者需在相应平台获邀。

## 开发者

```sh
git clone https://github.com/zailisder/winner-icons.git
cd winner-icons
git pull --ff-only
```

拉取后直接双击仓库根目录的 **index.html** 即可离线使用，无需安装依赖或启动服务。更新后重新打开文件即可看到项目菜单和新图标。

在网站搜索图标，选中后可复制 SVG、HTML 或仓库内的文件路径。SVG 与 PNG 下载使用当前颜色和尺寸，线条图标可调粗细。整包包含原始 SVG 目录、可选原稿、清单和授权说明。仓库内的文件按 `icons/<分类编号>/<英文标识>.svg` 存放。

```html
<img src="./icons/communication/chat.svg" width="24" height="24" alt="对话">
```

要继承文字颜色，可直接内联使用原文件中含 `currentColor` 的 SVG。若在同一页面内联多份含渐变或蒙版的 SVG，请为每个实例的 ID 和引用加唯一前缀。以图片方式引用时，各文件的内部 ID 相互隔离。

## 设计师

1. 在 Figma 桌面端选择 **插件 → 开发 → 从清单导入插件**，选择 [figma-plugin/manifest.json](figma-plugin/manifest.json)。
2. 选择设计稿中的图标，运行 **Winner 图标批量导出**。每个选中图层可以单独切图，也可以一次切出容器的所有直接子图层。
3. 设定项目名称、稳定前缀和分类，将生成的 `.winner.json` 保存到本仓库的 `inbox/`。也可以将单独的 SVG 放入 `inbox/arrows/` 等分类文件夹。首次运行同步工具时会创建收件目录。
4. 保持同步工具运行。只有校验通过的图标和目录变更才会自动提交。内置图标受重名保护。重复导出自定义图标时，请沿用相同的标识和分类。

[插件使用说明](figma-plugin/README.md) · [同步设置与冲突处理](docs/sync.md)

## 本地预览与同步

需要 Python 3.9+ 和 Git 2.25+。构建仅使用 Python 标准库。命令在本仓库根目录运行。

```sh
python3 tools/build.py --standalone
python3 -m http.server 4860 --bind 127.0.0.1 --directory dist
```

打开 [本地预览](http://127.0.0.1:4860/)，也可以直接打开生成的 `dist/index.html`。本地监听、GitHub 同步、私有站点发布三种模式按需选择其一。

| 命令 | 范围 |
| --- | --- |
| `python3 tools/sync.py --local --watch` | 导入并重建本地网站 |
| `python3 tools/sync.py --watch` | 拉取和推送 GitHub 主分支，同时重建本地网站 |
| `python3 tools/sync.py --watch --publish` | 在 GitHub 同步成功后，更新并验证私有网站。需要站点服务授权和 curl |

监听器每 3 秒检查项目收件目录，空闲时约每 60 秒检查远端。关闭进程或关机后同步暂停。只有一台受信任的发布机需要启用 `--publish`。服务授权通过隐藏输入交给进程，在当前进程内使用。可以在拥有站点管理权限的 Codex 会话中请求重新启动发布监听。请勿将服务授权放入 Git、前端或聊天消息。

站点通过 Sites 私有访问策略限制查看范围。读写服务见 [hosting/worker.mjs](hosting/worker.mjs)。浏览器只能读取，服务端在完整上传之后切换到新版本。站点必须保持私有。站点发布与仓库写入独立，站点中断时已推送的文件仍可正常拉取。

## 维护与测试

```sh
python3 -m unittest discover -s tests -v
node --test tests/worker.test.mjs
```

首次迁移脚本为 `tools/extract.py`。已生成的目录无需重复迁移。如需核对原稿，请使用独立空文件夹，运行 `python3 tools/extract.py <离线规范.html> --output <空文件夹>`。原始规范及设计文件访问地址未打包发布。

## 使用范围

初始素材包括 Necle Icons 9,350 个、Winner Figma 497 个、TDesign 82 个和 Winner 原稿 2 个。保留各自的授权范围，详见 [NOTICE.txt](NOTICE.txt)。
