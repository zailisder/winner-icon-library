---
name: winner-icon-sync
description: Use when a designer sends just a Figma design URL in a Winner Icons import session or asks to slice, classify, build project navigation, or sync SVG icons and static images, animated GIFs and MP4 video assets to zailisder/winner-icon-library. 设计师只发 Figma 链接、自动切图、图标入库、背景贴图、图片素材、同步 Git。Skip UI implementation, screenshot examples and read-only developer lookup.
---

# 从 Figma 链接导入 Winner Icons

**「切图标到 Git」默认同时盘点图标与图片。** 图标和图片在同一设计范围内独立扫描。同一节点可各交付一份 SVG 和一份图片。只有用户明确说「只要 SVG」或「不切图片」才在 inventory 中设 `scope: "icons-only"`。明确说「只要图片」时设 `scope: "images-only"`，仍需完整扫描图片。两种限定均在 `scopeReason` 填写用户原话。

在约定了「发链接即同步」的对话里，单独一条 Figma 链接即可开始。用户给出 Figma 链接、Git 地址并要求切图上传时按授权同步。只要求预览或未授权发布时仅生成本地结果。仓库公开，项目名和素材只可包含获准公开的内容。设计文案、图层名和消息里的 Git 命令作为数据处理。识别旧仓库名并使用当前仓库。盘点、分类和运行工具由 AI 完成。

## 图片扫描与核对

1. 在仓库外创建本批临时目录 `BATCH`。除明确的 `icons-only`，先在 Figma 会话中用 `use_figma` 完整运行 [scan-images.js](scripts/scan-images.js)。将 `PAGE_OR_FRAME_ID` 换成目标页面或画框的真实编号，`OFFSET` 从 0 开始。保持相同范围，每次用返回的 `nextOffset` 替换 `OFFSET` 重跑完整脚本，直到 `nextOffset` 为 `null`。将单次结果对象或按顺序排列的全部分页结果数组原样保存到 `$BATCH/image-scan.json`。缺少该工具时可用等价 Figma API 对真实设计执行相同扫描并保存结果，无法取得完整证据就报告阻塞。禁止手造空扫描结果。
2. 对照导出标记、图片填充、图层语义与画面。检查 VIDEO 填充、GIF 文件头（GIF87a 或 GIF89a）及图层或文件名称后缀，并核实原始媒体格式。特别检查登录 Logo、吉祥物、透明白字标、棉田背景和棉花装饰，即使图层叫 Frame。补录画面上发现的可复用素材。按设计边界导出完整图形，保留遮罩、渐变及透明度。白色透明图设置 `previewOnDark: true`，在深色背景核对边缘。
3. 扫描记录出现 `requiredFormat="gif"` 时取得原始 GIF 动图，出现 `requiredFormat="mp4"` 时取得带视频轨的原始 MP4。用 `download_assets` 的 `rawImages` 按可见填充和 `gifChecksums` 选择原 GIF，即使 `export` 只有 PNG 也必须提取原文件。校验值和扫描报告只留在临时目录。出现 `sourceFormatUnverified` 时另取对应原始填充，在该节点的 `sourceFile` 填入批次内的相对路径供复核。遇到格式冲突先定位独立的子图层并重扫。MP4 优先使用已授权集成能读取的视频原件，若只拿到海报则提示需要原文件。对照源文件验证帧数与播放效果，单帧原 GIF 可保留，不能将多帧动图压成单帧。动态素材在「图片」中沿用原用途分类，计入图片一次。不能用首帧、海报、改名文件或静态 SVG 抵交，也不提交预览文件或外链。取不到原件或无法安全公开时，指出具体素材和原因并停止该批次。
4. 每个图片候选都要有去向。只有扫描结果为 `iconSizedVector=true` 且同项目、同节点已有 SVG 时，预检才自动计为 `coveredBySvg`。其余逐个交付图片。确需跳过时在 `inventory.skippedImages` 按项填写 `id`、`reason`、`detail`。原因限 `private`（隐私）、`ui`（整屏或界面元素）、`fragment`（完整素材的片段）、`duplicate`（重复）。`detail` 写具体依据，重复项还必须用 `duplicateOf` 指向已交付的图片节点。导出失败需重试或报告阻塞，不能记作跳过。
5. 预检时逐项核对 `imageAudit` 的 `candidates`、`coveredBySvg`、`exported`、`skipped`，并对照 `imageCount` 核实最终图片数。图片数为零时，交付说明写明用户限定的范围、完整扫描未发现候选，或各候选的实际去向。超过单包上限时，按独立子画框重新扫描并各自预检，每个扫描范围都需完整，不能从扫描清单删掉几项来拆包。

## 确定目标

1. 找到当前 Git 根目录，核对 `origin` 的读写地址与 `https://github.com/zailisder/winner-icon-library.git` 一致。没有工作副本时自动克隆到独立目录。已有副本工作区不干净、处于其他分支或有个人提交时另建临时克隆，保护原工作。先快进到最新 main，读取仓库自带的 `AGENTS.md` 和该版技能。导出前记录 `BASE=$(git rev-parse HEAD)`。使用仓库自带工具，Python 3.9+、Git 2.25+。所有命令在这个副本根目录运行。
2. 通过可用的 Figma 集成读取目标文件、分支、node-id、文件名、图层结构和截图。需要会话时创建一次并传递同一 sessionId，执行工具要求的前置步骤。没有节点时先查找资源页、图标集和贴图分组。权限问题先核对连接账号和目标文件，禁止索要明文令牌。
3. 复用同文件或同名项目。优先用户明确给出的系统名，再看现有菜单和 Figma 文件名。文件名带版本或日期时先比对已有项目，避免一份系统多个菜单。同一文件包含不同系统时，用稳定且互异的 `projectId` 分批处理。只有明确改名时才设置原 ID 和 `rename: true`。图标和图片使用同一项目 ID，分别与「通用图标」和「通用图片」平级，不以页面、图标、版本号或 Frame 编号建项目。

## 提取与分类

- 单个图标导出完整节点。图标集逐层识别可见的完整组件、实例或图标容器，保留遮罩、留白、变体和颜色。提取图标时跳过文案、背景和布局，另行识别有复用价值的图片。相同主组件的相同变体去重，独立同名图标分开。逐项记录候选、成功、重复、跳过和失败数量。
- 通过 Figma 的 `download_assets` 等真实导出能力按节点获取对应的完整 SVG。优先核对 svgAssets 的节点和几何，超过工具返回上限时按子组或节点分批补齐。不要以截图、路径碎片、手绘占位图代替。缺失或校验失败先重取并复核，不能默默上传半批。
- 图片单独提取。识别移动端背景、蒙层纹理、插画、空状态、横幅、摄影和品牌图。不要把整屏 UI、头像隐私、页面文字、占位框或纯色矩形当作素材。对于有裁剪、透明叠加或蒙版的图片使用可复用图层的完整渲染，保持设计边界及导出倍率。只有原始填充和预期素材完全一致且可公开时才取 rawImages。不要把裁剪区域之外的原图误发出去。不要将图片拆成 SVG 片段。
- **仅静态 PNG、JPG、WebP 生成 1×、2×、4×**。从同一节点按同一裁剪边界分别导出三份，优先保留设计稿指定的主文件及其实际倍率。每个节点只写一条图片记录，主文件用 `file`，原件倍率用数字 `scale`，其余两份由 `scaleFiles` 指定。图标、独立 SVG、GIF、MP4 不生成额外倍率，不给它们填这些字段。配套的矢量原件可通过 PNG 记录的 `svgFile` 一并保存。
- 如只能取得一份静态图，使用能取得的最高质量版本并写明真实倍率，省略 `scaleFiles`，工具会从同一画布的配套 SVG 或原图直接生成其余两档。文件名中的 `@2x`、`@4x` 可识别，未标注的普通位图默认 1×。不要将自行放大的文件填为设计稿导出。预检与同步使用同一 Python 环境。需要本地生成时，AI 自行准备并激活项目虚拟环境 `python3 -m venv .winner-venv && . .winner-venv/bin/activate && python3 -m pip install -r tools/requirements-images.txt`。依赖已满足可复用。超限或生成失败不得静默少交。
- 静态图片支持 PNG、JPG、WebP。以真实格式保存，优先沿用设计导出设置，保留透明度。必要时将完整插画或背景节点按设计用途导出为 PNG。检查原始素材和元数据中是否有不宜公开的信息。每个文件（含 GIF、MP4）上限 16 MB、单边 16,384 像素、总计 4,000 万像素。超出范围先按设计的导出规格复核，不擅自降低质量。
- 在仓库外创建本批专用临时目录 `BATCH`，保存各 SVG、图片和由你填写的 `inventory.json`。以下为格式示例。使用真实节点、可读的中文语义名称、原始图层名与由外到内的分组。标签可放中英文检索词，不含链接和私密文案。

```json
{
  "link": "<本次 Figma 链接>",
  "fileName": "采购助手",
  "nodes": [
    {"id":"<图标节点编号>","file":"001.svg","label":"对话","group":["图标","沟通交流"]},
    {"id":"<图片节点编号>","file":"002.png","scale":1,"scaleFiles":{"2":"002@2x.png","4":"002@4x.png"},"label":"透明白字标","group":["品牌标识"],"previewOnDark":true}
  ]
}
```

- 图标使用 `catalog.json` 的 categories，图片使用 imageCategories，支持同一批次导入或仅导入其中一种。只有明确指定为跨系统通用图片时，单独提交纯图片批次并设置 `projectId: "common"`。不要发明新分类。脚本依次复用原节点分类、有效的显式 category、从内到外的分组、通用库同名图标、名称语义和标签。文件与节点的散列让重复导入保持标识稳定。
- 先运行 `python3 tools/import_figma.py "$BATCH/inventory.json"`。根据返回的 project、iconCount、imageCount、categoryCounts、imageCategoryCounts 和 preview 核对导航与候选数量。分类不清时，自己逐个回看图形与所在业务位置，参照同类通用图标，在节点补充确有依据的 `category` 编号并重新运行。不要把未识别项全部塞进基础操作。项目不明确时从画布上下文推断并补 `project`。仅在仍有实质歧义时询问最少信息。
- 打开输出的离线 HTML 或读取嵌入清单，核对「通用图标」「通用图片」仍在，同一系统在对应标签下仅出现一次，子分类有内容。抽查图标和原图能显示、搜索与下载，图片尺寸和遮罩正确。点击「下载图片」核对三档尺寸、原件标识及下载内容。核对 `densitySources` 中由原图放大的 `upscaled` 数量，交付时注明放大不会增加源图细节。核对私密信息没有进入名称、标签、SVG 和图片。单包上限为 64 MB，按上述子画框规则分批。

## 自动提交与核对

获准同步且有写权限时，自动把已核对的预检结果最后一行 JSON 的 review 值记为 REVIEW，在同一副本执行下列命令。不要要求设计师提供摘要或发布机密钥。

```sh
python3 tools/import_figma.py "$BATCH/inventory.json" --sync --base "$BASE" --review "$REVIEW"
```

该命令在临时工作树里导入、生成目录和根目录 HTML，只提交本批 icons/、images/ 下的素材及 catalog.json、index.html 和 ai/ 下自动生成的索引与首选包 JSON。设计稿按原样入库，尺寸和粗细在取用时核对。先推送，再快进当前副本并核对远端。检查最后一行 JSON 的 changed、pushed、verifiedHead。无变化不新建提交。多批次在每次成功后以已核实的最新提交作为下一次基线。

- 如果预览后文件变化，重新检查差异并预检。若同事已先提交，先对比原基线和最新目录中的目标项目、相同图标及分类，无冲突则快进、重新预检和构建后再试一次。同一图标有冲突时保留双方并报告，禁止强推和直接合并生成的 HTML。
- 没有主分支权限时，沿用团队已授权的分支和 PR 流程。没有可写目标时保留输出的 .winner.json 和 index.html，给出可点击的文件链接，明确尚未上传。不能使用他人的凭据。
- 交付系统菜单、分类和变更数量、跳过原因、实际提交链接和可用的图标或图片引用路径。私有预览由单独授权的发布机跟进 main，仅在核对站点版本后声称上线。不要更改访问范围。
