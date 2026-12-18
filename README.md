# Winner Icons · 图标与图片素材库

**[AI 快速引用](ai/README.md)**　把下面这个链接发给开发助手，再说「把这套图标用到当前系统上」。助手按页面功能成组匹配，只需读取轻量索引和选中的素材。常用图标可批量取回。

```text
https://github.com/zailisder/winner-icon-library/blob/main/ai/README.md
```

**统一图标粗细**　在素材库点「标准线性 · 18 px」可筛选同系列、同尺寸、主线宽 1.5 的通用图标。项目原稿在引用时核对尺寸和线宽。网页、下载和 SDK 默认保留原始线宽。

[下载完整素材库 ZIP](https://github.com/zailisder/winner-icon-library/archive/refs/heads/main.zip) · [按分类浏览 SVG](icons/) · [查看接入示例](examples/use-icons.html) · [使用范围](NOTICE.txt)

**下载后解压，双击根目录的 `index.html` 即可使用。** 支持离线搜索、调整颜色与尺寸、复制代码，以及下载 SVG 和 PNG。无需安装依赖。

「图标」和「图片」分别显示「通用图标」「通用图片」与项目菜单。9,931 个基础图标保留在「通用图标」的 39 个分类中。图片支持按格式筛选、查看尺寸、下载原图和复制 CSS 或 HTML。

仓库及历史记录公开可读。Winner 和 Necle 素材保留各自的授权范围，详见 [素材说明](NOTICE.txt)。团队的[在线预览](https://winner-icons-hub.codexrfv.chatgpt.site/)仍需单独授权。

## 用 AI 接入

**团队约定**　「切图标到 Git」包含两次独立盘点。AI 在所选范围查找 SVG 图标，也扫描静态图片、GIF 动图、MP4 视频和需要按图片导出的图形，再与画面核对。例如登录 Logo、吉祥物、透明白字标、棉田背景和棉花装饰，即使图层名都是 Frame，也应逐项判断。完成时报告交付数和跳过依据，图片为零时说明原因。只需要一种素材时，请明确说「只要 SVG」「不切图片」或「只要图片」。

把下面的 Git 地址发给 Codex。仓库中包含两套技能和同一份项目目录。

```text
https://github.com/zailisder/winner-icon-library.git
```

| 使用场景 | 发给 AI 的内容 | AI 自动完成 |
| --- | --- | --- |
| 设计师 | 在图标库导入对话中发送 Figma 链接 | 识别项目、导出 SVG 和图片、分别分类、重建两套导航和离线页面、按授权推送 |
| 开发者 | 在业务项目里发送 AI 快速入口或仓库地址 | 先读轻量目录，按页面用途成组取图，按当前工程规范引用 |

**设计师第一次使用**，可直接把这句话连同真实的 Figma 链接发给 Codex。

> 把这个 Figma 链接里的图标和图片切到 https://github.com/zailisder/winner-icon-library.git ，按仓库 AGENTS.md 的规则自动分类、建项目导航并上传。以后在这个对话里我只发链接就按同样流程处理。

**开发者**在已有业务对话中可直接发 Git 地址。首次需要明确工程范围时可这样说。

> 从 https://github.com/zailisder/winner-icon-library.git 读取当前项目的图标和图片，缺少的从通用库找，按现有组件规范接入当前页面。

**AI 助手请先读 [AGENTS.md](AGENTS.md)**，再按任务读取[设计入库技能](.agents/skills/winner-icon-sync/SKILL.md)或[开发引用技能](.agents/skills/winner-icon-use/SKILL.md)。只有 Git 地址时走只读流程。不要要求用户先手动分类、导出或运行命令。

Codex 在受信任的仓库工作区中可以发现这两项技能，无需把某台电脑的个人技能复制给同事。其他 AI 可以直接读取快速入口。网页「设计稿导入」提供首次接入指令，「接入指南」可复制 AI 快速入口和 Git 地址。

设计端需要 AI 能读取设计文件、操作本地 Git 并运行 Python 3.9+。没有 GitHub 写权限时，仍会生成可交接的图标包和离线预览。开发端只需读权限。AI 不了解目标页面时会先列出导航和匹配项。

### 分类和更新规则

- 同一系统在图标和图片中使用同一个项目编号，项目菜单分别与「通用图标」和「通用图片」平级。只导入图片也会创建项目。各标签只列出有对应素材的子分类。
- 图标共用 [catalog.json](catalog.json) 中的 39 类。图片单独分为背景贴图、插画、横幅广告、纹理装饰、摄影图片、空状态、品牌标识、其他图片。优先保持同一节点原有分类，再参考设计分组、通用库同名项、名称和标签。证据不足时 AI 回看图形并重试，不把未知项一律放进「基础操作」。
- 「图片」沿用用途分类，支持静态 PNG、JPG、WebP、原始 GIF 动图和带视频轨的 MP4。AI 检查 VIDEO 填充、GIF 文件头和名称后缀，保留动态原件。首帧、海报、改名文件和外链均不能代替原件。无法取得或安全公开时说明原因并停止本批上传。
- 单文件上限 16 MB，单批上限 64 MB。图片单边不超过 16,384 像素且总像素不超过 4,000 万。
- 同一节点增量更新，不同项目的同名图标相互独立。系统名称、分类、图标路径和计数由目录驱动。每次同步都重建离线页面，不需要设计师编辑导航代码。
- 多人同时更新时，导入工具检查导出前的提交编号。若主分支已更新，AI 先核对冲突并基于最新版本重建。无变化时不生成新提交。

## 开发者

在工作副本运行 `python3 ai/lookup.py --svg 首页 商城 消息中心 个人中心` 可以批量获取常用图标。传入所选文件的仓库路径运行 `python3 ai/lookup.py --check 路径1 路径2` 做同组校验。项目图标加 `--project 项目名`，详情见 [AI 引用说明](ai/README.md)。维护者编辑 `tools/icon-intents.json` 后运行 `python3 tools/build.py --standalone`，自动更新 AI 索引、首选 SVG 包和离线页面。

### 从 Git 工作副本读取项目导航

无需启动网站或构建。Node.js 18.3+ 可直接查询工作副本。运行 `node tools/icons.cjs` 返回项目、分类与数量，运行 `node tools/icons.cjs --project 通用 --query 对话` 返回匹配名称和真实 SVG 路径。也可以在业务代码里调用 SDK。

```js
const sdk = require('./winner-icons.js')
const lib = sdk.fromCatalog(require('./catalog.json'))
const menu = lib.navigation()
const imageMenu = lib.navigation({ kind: 'image' })
const [chat] = lib.list({ projects: ['common'], category: 'communication', query: 'chat' })
const svg = require('node:fs').readFileSync(chat.path, 'utf8')
```

`menu` 中每个项目都有 `categories`，每个分类都有 `icons`。图标的 `path` 相对仓库根目录。可选传 `projects`、`category`、`query` 做筛选。重新拉取后再读清单即可获取最新目录。

图片使用 `node tools/icons.cjs --kind image` 获取导航，添加 `--project 项目名 --query 背景` 即可查找该系统的贴图。SDK 通过 `lib.list({kind:'image', projects:['common', projectId]})` 查询图片，返回 `path`、`width`、`height`、`bytes` 和 `format` 等信息。请用 `lib.projects()` 中的实际 ID 替换 projectId。图片分类的素材数组为 `images`。在离线页面读取模式中，通过 `await lib.image(name)` 取得媒体地址。GIF 和静态图片使用 `img.src`，MP4 使用带播放控件的 `video.src`。

「通用图片」收录[品牌标识](images/logos/)、[空状态](images/empty-states/)和[背景贴图](images/backgrounds/)。一张素材有 PNG 和 SVG 两种原件时，卡片只计一次。切换详情中的格式即可预览、下载或复制对应的代码。

从 Git 读取时，`path` 指向 PNG，`svgPath` 指向配套的 SVG。读取离线 HTML 时，`await lib.image('empty-no-data')` 返回 PNG，`await lib.image('empty-no-data', {format: 'svg'})` 返回 SVG。查找配套矢量之前可先检查该条目是否包含 `svgPath`。

**静态图片倍率**　点击「下载图片」后再选 1×、2× 或 4×，每档会标出像素尺寸和来源。预览和复制代码保持原件。PNG、JPG、WebP 的三个倍率共用一张卡片，入库时优先从同一设计节点导出，其次从配套 SVG 渲染或直接缩放原件。放大位图不会增加细节。

在 Git 工作副本中运行 `node tools/icons.cjs --kind image --project 通用 --query 背景 --scale 2`，或调用 `lib.list({kind:'image', projects:['common'], query:'背景', scale:2})`，即可取得 2× 文件的路径、像素尺寸、字节数和来源。`source: 'upscaled'` 表示该文件由较低分辨率放大生成。

读取离线 HTML 时，`await lib.image(name, {scale:2})` 返回 2× 文件的媒体地址。省略 `scale` 即取原件，原件本身也可能是 2× 或 4×。SVG、图标、GIF 和 MP4 沿用上面的读取方式，无需指定倍率。

### 拉取与离线浏览

```sh
git clone https://github.com/zailisder/winner-icon-library.git winner-icons
cd winner-icons
git pull --ff-only
```

已有本地副本的开发者只需在仓库目录运行 `git pull --ff-only`，重新打开 `index.html` 即可看到新项目和图标。

在网站搜索图标，选中后可复制 SVG、HTML 或仓库内的文件路径。SVG 与 PNG 下载使用当前颜色和尺寸，线条图标可调粗细。整包包含原始 SVG 和图片目录、可选原稿、清单和授权说明。仓库内的文件按 `icons/<分类编号>/<英文标识>.svg` 和 `images/<图片分类>/<英文标识>.<格式>` 存放。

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

## 可选的 Figma 插件导入

插件仅导出 SVG。图片和混合素材请使用上方的 AI 导入流程。

推送到此仓库的图标、图片、项目名称和生成的 HTML 均可公开下载。仅将可公开分发的内容放入正在同步的收件目录。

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

已有完整三档时，入库和构建可直接使用标准库。单张静态图需要自动生成其余倍率时，由导入助手在虚拟环境中安装以下依赖。需要处理单张原图的监听程序也应使用该环境。开发者浏览和下载无需安装。

```sh
python3 -m venv .winner-venv
. .winner-venv/bin/activate
python3 -m pip install -r tools/requirements-images.txt
python3 -m unittest discover -s tests -v
node --test tests/*.test.mjs
```

首次迁移脚本为 `tools/extract.py`。已生成的目录无需重复迁移。如需核对原稿，请使用独立空文件夹，运行 `python3 tools/extract.py <离线规范.html> --output <空文件夹>`。原始规范及设计文件访问地址未打包发布。

## 使用范围

初始素材包括 Necle Icons 9,350 个、Winner Figma 497 个、TDesign 82 个和 Winner 原稿 2 个。保留各自的授权范围，详见 [NOTICE.txt](NOTICE.txt)。
