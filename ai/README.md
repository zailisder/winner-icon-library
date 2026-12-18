# Winner Icons 快速引用

把这个页面的链接发给 AI，附上“用这套图标替换当前系统的图标”。已有业务项目时，从菜单、按钮、路由、点击行为和无障碍名称推断用途。导航、工具栏、统计卡片分别成组。只读这里的索引和选中的素材，跳过整库克隆、目录遍历、离线 HTML 和完整 catalog.json。

## 按需取图

1. 读取 [轻量索引](https://raw.githubusercontent.com/zailisder/winner-icon-library/main/ai/index.json)。在本地解析 JSON，按中文用途和 aliases 批量匹配 intents。每项 paths 的第一个是首选，其余是同规格备选。默认套系为 Necle 18 px 线框，主线宽 1.5 px。
2. 同一页面需要多个常用图标时，一次读取 [首选 SVG 包](https://raw.githubusercontent.com/zailisder/winner-icon-library/main/ai/regular.json)。按路径取出 SVG 字符串，只把选中的文件放进业务项目。只取单个图标或备选时可直接下载对应路径。
3. 指定项目时先从 projects 读取该项目的 file。通用长尾需求从 categories 选相关分类，只读对应的 file。每行字段顺序见 columns，依次是路径、名称、系列、画布尺寸、样式、原始线宽。review 或空值须在真实页面核对。
4. 所有路径相对仓库根目录。直连超时时，可用 [GitHub API 获取索引](https://api.github.com/repos/zailisder/winner-icon-library/contents/ai/index.json?ref=main) 或 [获取首选包](https://api.github.com/repos/zailisder/winner-icon-library/contents/ai/regular.json?ref=main)。请求头用 `Accept: application/vnd.github.raw+json`。同次引用使用同一版本，保留 [素材授权说明](../NOTICE.txt)。

## 能运行 Python 时

只需取得 [lookup.py](https://raw.githubusercontent.com/zailisder/winner-icon-library/main/ai/lookup.py) 即可用 Python 3.9+ 查询。脚本只读，输出 JSON。下列命令从脚本所在目录运行。已有完整工作副本时可去掉 `--remote`。

```sh
python3 lookup.py --remote --svg 首页 心声小铺 消息中心 我 管理员后台
python3 lookup.py --remote 对话 点赞 添火
python3 lookup.py --remote --project "Winner Harness" 搜索 下载
python3 lookup.py --remote --check icons/time/necle-18px-bell-1-6671-79767.svg icons/users/necle-18px-user-1-6671-88849.svg
```

普通查询返回 matches 和 missing。加 `--svg` 返回首选源码。用 `--check` 传入同组的仓库路径，检查通用标准线框，默认 18 px，小尺寸专用组可指定 `--size 12`。项目图标在检查时也传 `--project`，可用 `--size` 检查目标尺寸。批量获取项目图标时自动检查同组规格，遇到冲突或待核对的混合图形时返回 issues 和路径，暂停输出该组 SVG。缺项、规格冲突或需要复核时退出码为 1。项目缺项的 commonAlternatives 仅供整组改用通用套系时参考。

## 一致性规则

- 同组锁定一个系列、设计尺寸、视觉样式和主线宽。12 px 小图标放大到 18 px 可能粗 50%。选中态优先换色，实心状态需要整套配对。
- 保留原始 viewBox、描边和填充。组件控制宽高和可继承颜色，避免对全部路径覆盖 stroke、stroke-width 或 fill。内联多份 SVG 时为每个实例的内部 ID 和引用加独立前缀。
- 优先采用同一项目已确认的整套图标。缺项先找同规格备选，再考虑整组换套。用途不明确时保留原图并列出缺口。只给了链接、没有目标时先返回可用项目和示例。
- 收到“渲染差，换类似的”时，先核对上次改动范围和组件样式。保持动作与状态，排除已否定的图形，在同组备选里替换。记录位置与选用路径，按真实尺寸检查粗细、留白、裁切、对齐、普通态与选中态。
