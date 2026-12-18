---
name: winner-icon-use
description: Use for developer integration when given the Winner icon library Git URL (github.com/zailisder/winner-icon-library), or when asked to find, render, or reuse Winner SVG icons, project images, animated GIFs, MP4 videos or mobile backgrounds, common and project menus, or categories. 开发接入、只给 Git 地址、查图标、读项目导航、取图片素材。Do not import from Figma or push to the icon repository.
---

# 开发端使用 Winner Icons

以只读方式读取图标库。由你完成拉取、检索、接入和验证。不要要求开发者安装技能、选分类、生成清单或手动下载图标。

1. 识别当前业务项目和目标页面。先按 [AI 快速入口](../../../ai/README.md) 读取 `ai/index.json`，按菜单、路由、组件和动作分组，批量匹配用途。常用首选图标直接从 `ai/regular.json` 一次取回。可用 `python3 ai/lookup.py --svg 首页 商城 消息中心 个人中心`，单独取用脚本时加 `--remote`。用 `--check` 加同组文件路径核对尺寸、风格及线宽，项目原稿加 `--project 项目名`。保留已确认的整组风格，缺图时按组换套。没有授权写入业务项目时只读检索。
2. 需要完整查询或图片时，复用已核对 origin 的本地工作副本，或按需拉取文件。运行 `node tools/icons.cjs` 获得「项目 → 分类 → 数量」，运行 `node tools/icons.cjs --query 对话` 查图标。可传 `--project 项目名 --project common --category 沟通交流 --limit 10`，支持 ID 或中文。默认最多返回 20 个结果。无 Node 时可解析 `catalog.json`，缺少 project 表示 common，路径为 `icons/<category>/<name>.svg`。没有目标页面时返回可用导航、示例路径与预览入口，不随意改页面。

   图片使用 `node tools/icons.cjs --kind image` 查导航，使用 `node tools/icons.cjs --kind image --project 项目名 --query 背景` 检索。读取 images 中的 path 原图路径、width、height、format，分类由 imageCategories 定义。两种素材共用同一项目 ID。
3. 优先匹配当前项目及对应语义、线性或面性风格，再看「通用图标」或「通用图片」。精确匹配 name、label，其次看 tags 并核对实际图形。找不到时如实说明，不编造名称、路径或系统。按任务只取所需资源，保留 NOTICE.txt 中适用的授权信息。
4. 按业务项目既有框架和资源规范接入。个别图标可将返回的 path 所指 SVG 复制至目标静态目录并引用，避免引用临时目录。需要按系统自动读取导航时，使用仓库的 `winner-icons.js` 与清单。Node 可用 `const lib = require('./winner-icons.js').fromCatalog(require('./catalog.json'))`，通过 `lib.navigation()` 获取非空层级，`lib.list({projects:['common'], query:'对话'})` 取得路径。保留与清单相匹配的 SVG 文件，按资源根目录拼接路径。仅需离线 HTML 时用 `await WinnerIcons.open('./winner-icons/index.html')` 读取同源静态文件，调用 `lib.mount(element, name)` 或 `lib.svg(name)`。图片用 `lib.navigation({kind:"image"})` 获取项目分类，每个分类的 images 包含原图路径。用 `lib.list({kind:"image",projects:[项目ID,"common"]})` 获取匹配的图片。GIF 与 MP4 也在「图片」下，按用途归类。使用目录中的原文件，保留动画和视频轨。读取离线 HTML 后，用 `await lib.image(name)` 取得媒体地址，静态图和 GIF 赋给 `img.src`，MP4 赋给带 `controls` 的 `video.src`。验证 GIF 能播放、MP4 能加载视频画面。详细示例见 `examples/use-icons.html`。

   仅静态 PNG、JPG、WebP 提供已登记的 1×、2×、4×。例如用 `node tools/icons.cjs --kind image --project 通用 --query 背景 --scale 2` 或 `lib.list({kind:"image",projects:["common"],query:"背景",scale:2})` 取得目标倍率的路径、像素尺寸、字节数及来源，按返回的 `path` 引用。离线 HTML 用 `await lib.image(name,{scale:2})` 读取同一文件。省略倍率即取原件。`source:"upscaled"` 表示由较低分辨率放大，交付时注明。配套 SVG 用 `lib.image(name,{format:"svg"})`，图标、GIF 与 MP4 使用原有调用方式。

5. 核实每个路径存在，运行目标项目已有的构建或页面检查，确认渲染结果、尺寸、主题和无障碍文本。交付采用的系统、图标名称和实际业务引用位置。下次按同样流程拉取更新。不要启动设计端监听、写入图标库或发布站点。
