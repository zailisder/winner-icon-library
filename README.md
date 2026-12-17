# Winner Icons · 通用与项目图标库

[下载完整图标库 ZIP](https://github.com/zailisder/winner-icon-library/archive/refs/heads/main.zip) · [按分类浏览 SVG](icons/) · [查看接入示例](examples/use-icons.html) · [使用范围](NOTICE.txt)

**下载后解压，双击根目录的 `index.html` 即可使用。** 支持离线搜索、调整颜色与尺寸、复制代码，以及下载 SVG 和 PNG。无需安装依赖。

「通用」收录 9,931 个图标，分为 39 类。「全部图标」支持跨项目搜索。新项目导入后会出现在左侧菜单中。

仓库及历史记录公开可读。Winner 和 Necle 素材保留各自的授权范围，详见 [素材说明](NOTICE.txt)。团队的[在线预览](https://winner-icons-hub.codexrfv.chatgpt.site/)仍需单独授权。

## 开发者

```sh
git clone https://github.com/zailisder/winner-icon-library.git winner-icons
cd winner-icons
git pull --ff-only
```

已有本地副本的开发者只需在仓库目录运行 `git pull --ff-only`，重新打开 `index.html` 即可看到新项目和图标。

在网站搜索图标，选中后可复制 SVG、HTML 或仓库内的文件路径。SVG 与 PNG 下载使用当前颜色和尺寸，线条图标可调粗细。整包包含原始 SVG 目录、可选原稿、清单和授权说明。仓库内的文件按 `icons/<分类编号>/<英文标识>.svg` 存放。

```html
<img src="./icons/communication/chat.svg" width="24" height="24" alt="对话">
```

要继承文字颜色，可直接内联使用原文件中含 `currentColor` 的 SVG。若在同一页面内联多份含渐变或蒙版的 SVG，请为每个实例的 ID 和引用加唯一前缀。以图片方式引用时，各文件的内部 ID 相互隔离。

### 在业务系统中同时使用通用和项目图标

把仓库根目录的 `index.html` 和 `winner-icons.js` 放进业务系统同源的 `winner-icons/` 静态目录。只需加载一次，后续按需解压图标数据。可将 [引用示例](examples/use-icons.html) 放在该目录的上一级运行。

```html
<span id="chat"></span>
<script src="./winner-icons/winner-icons.js"></script>
<script type="module">
  const lib = await WinnerIcons.open('./winner-icons/index.html')
  const projects = lib.projects().map(p => p.id)
  const icons = lib.list({ projects, category: 'communication' })
  await lib.mount(document.getElementById('chat'), 'chat', { size: 24, color: '#0095A9' })
  console.log(icons)
</script>
```

只需要指定系统时，将 projects 设为 `['common', '项目编号']`。用 `lib.projects()` 获取实际项目编号，用 `lib.categories()` 查看分类。用 `await lib.svg(name)` 读取源代码。图标名可在页面右侧复制。双击打开的本地页面可以用 `WinnerIcons.openFile(file)` 读取用户选择的 HTML。

也可以嵌入完整预览，通过 projects 和 category 参数选择展示范围。省略 projects 会显示所有项目。以下示例只展示通用图标中的沟通交流分类。

```html
<iframe title="图标库" src="./winner-icons/index.html?embed=1&projects=common&category=communication" width="100%" height="720"></iframe>
```

筛选条件只影响显示范围，下载的 HTML 本身包含全库数据。

## 使用 Codex 自动切图

向已安装 [winner-icon-sync](skills/winner-icon-sync/SKILL.md) 的 Codex 发送可读取的 Figma 链接，例如「把这个 Figma 画框里的图标同步到采购助手」。技能会按节点提取 SVG、校验项目归属、构建离线 HTML 并核对 GitHub 和私有站点版本。项目名称可省略，默认沿用设计文件或已有菜单名称。项目标识隔离同名图标，同一节点可增量更新。

## 设计师

推送到此仓库的图标、项目名称和生成的 HTML 均可公开下载。仅将可公开分发的内容放入正在同步的收件目录。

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
node --test tests/*.test.mjs
```

首次迁移脚本为 `tools/extract.py`。已生成的目录无需重复迁移。如需核对原稿，请使用独立空文件夹，运行 `python3 tools/extract.py <离线规范.html> --output <空文件夹>`。原始规范及设计文件访问地址未打包发布。

## 使用范围

初始素材包括 Necle Icons 9,350 个、Winner Figma 497 个、TDesign 82 个和 Winner 原稿 2 个。保留各自的授权范围，详见 [NOTICE.txt](NOTICE.txt)。
