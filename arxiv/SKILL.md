---
name: arxiv
description: 下载、翻译、分析 arXiv 论文，构建本地论文资料库。技能按两层五能力组织。内容层：C1 入库（arXiv 源码包 → source/english/<ID>/）、C2 翻译（基于 source/english 原始 LaTeX 源码做保留原始格式的原地中文翻译 → source/chinese/<ID>/）、C3 双语合并（english + chinese 按内容单元先英后中逐段交替合并 → source/bilingual/<ID>/）。发布层：R1 生成 Markdown（chinese → release/<ID>.md）、R2 编译 PDF（english/chinese/bilingual 三种源统一用 latexmk+XeLaTeX 编译，中文 PDF 采用适合屏幕阅读的字体与行距优化，产物复制到 release/）、R3 双语 HTML（bilingual → site/ 零依赖双语网页，自包含单页 + 书架站点）。用户按目标产物说话，按依赖链自动补全缺失前置层。
---

# arXiv 论文技能（两层五能力）

## 目录结构与名称规范

### 目录结构
```
<project-root>/
├── source/                                  # 内容层源码根（三层 + 索引）
│   ├── index.md                             # 论文索引（层级无关）
│   ├── english/<arXiv编号>-<技术简称>/        # C1 英文原版 LaTeX 源码
│   ├── chinese/<arXiv编号>-<技术简称>/        # C2 中文翻译 LaTeX 源码（与 english 同名同结构）
│   └── bilingual/<arXiv编号>-<技术简称>/      # C3 双语合并 LaTeX 工程（\begin{zh} + \zhstyle）
├── release/                             # 发布层产物
│   ├── <arXiv编号>-<技术简称>.md             # R1 单篇完整 Markdown 译文
│   ├── <arXiv编号>-<技术简称>.pdf            # R2 中文 PDF（与 Markdown 同名同目录）
│   └── <arXiv编号>-<技术简称>-bilingual.pdf  # R2 双语对照 PDF
├── site/                                    # R3 双语 HTML 站点
│   ├── index.html                           # 书架（全部论文卡片）
│   └── papers/<ID>.html                     # 单页自包含双语 HTML + 同级 papers/<ID>/assets/
└── summary/                                 # 论文分析报告
    └── <论文标题>-<日期>.md
```

### 名称规范
- **子目录**: `2606.02800-ExampleName`（arXiv编号-技术简称）；三层目录同名，paper_id 不带任何语言/双语后缀。
- **索引中的摘要字段**：题目、arXiv 编号、目录、作者、机构、发表时间、关键字、核心贡献、摘要、代码仓库、创建日期
- **英文源码目录**: `source/english/2606.02800-ExampleName/`
- **中文源码目录**: `source/chinese/2606.02800-ExampleName/`
- **双语工程目录**: `source/bilingual/2606.02800-ExampleName/`
- **Markdown 文件**: `release/2606.02800-ExampleName.md`
- **PDF 文件**: `release/2606.02800-ExampleName.pdf`（中文）与 `release/2606.02800-ExampleName-bilingual.pdf`（双语），与 Markdown 文件同名同目录

---

## 能力模型与任务路由

### 两层五能力

**内容层**（产出/修改源码，每层一个目录，一次到位）：

| 能力 | 方向 | 门禁要点 |
|------|------|----------|
| C1 入库 | arXiv 源码包 → `source/english/<ID>/` | 主 tex 可定位、`00README.json` 保留、`source/index.md` 有条目 |
| C2 翻译 | `source/english/<ID>/` → `source/chinese/<ID>/` | 原地翻译原则 + 结构覆盖检查（两侧块级结构一致） |
| C3 双语合并 | `source/english` + `source/chinese` → `source/bilingual/<ID>/` | 脚本确定性合并、可重跑（幂等）；块级结构一致为前提 |

**发布层**（只读源码，产出产物，源码永不因发布被修改）：

| 能力 | 方向 | 门禁要点 |
|------|------|----------|
| R1 生成 Markdown | `source/chinese/<ID>/` → `release/<ID>.md` | 忠实逐段（禁止摘要化）+ `md_postcheck.py` 无 ERROR |
| R2 编译 PDF | `english`/`chinese`/`bilingual` 任一层 → PDF | latexmk 退出码 0 + 日志扫 + 渲染抽查；中文/双语产物复制到 `release/` |
| R3 双语 HTML | `source/bilingual/<ID>/`（回退 chinese）→ `site/` | 测试套件 + 产物静态检查 + 浏览器三态验证 |

### 依赖链与自动补全

```
C1 入库 ──→ C2 翻译 ──→ C3 双语合并 ──┬─→ R3 双语 HTML
  │           │             └──────┼─→ R2 双语 PDF
  │           ├─→ R1 Markdown
  │           └─→ R2 中文 PDF
  └─→ R2 英文 PDF
```

- **目标产物驱动**：路由只看用户要的最终产物，中间步骤不是任务。
- **自动补全（唯一规则）**：沿依赖链检查前置层，缺失或过期的自动补齐，每步先过该层门禁再前进；存在且未过期的不重做。
- **失效传播**：C2 重译/修订 → 该论文 C3 过期（需重合并）→ R2 双语 PDF 与 R3 HTML 过期（需重发布）。C1 补充/索引更新不影响已有 C2/C3。
- **最小重建**：修复机制缺陷后默认只重建受影响论文（两种产物都要），全量重建仅在用户明确要求或验收门禁需要时执行——不要主动发起全站重建（耗时 1 小时以上）。

### 术语约定（用户话术 → 目标产物）

- 用户说"翻译""完整翻译""全文翻译""翻译第 X 章"时，目标产物是 **C2 翻译**（`source/chinese/<ID>/`）；缺 C1 先入库。
- 用户说"生成 Markdown""导出 Markdown""生成 release 译文文档"时，执行 **R1：生成 Markdown**（读取 `source/chinese/<ID>/`）；缺 C2 先翻译。
- 用户说"编译 PDF""生成 PDF""重新编译""渲染 PDF"时，执行 **R2：编译 PDF**；按用户指定层选源码，未指定时中文翻译任务后默认 `source/chinese/`。
- 用户说"输出双语 PDF""中英双语""英中对照""先英后中逐段交替"时，目标产物是 **R2 双语 PDF**：先 C3 合并（产出 `source/bilingual/<ID>/`）再 R2 编译。
- 用户说"输出双语 HTML""生成双语网页""单页双语 HTML""双语网页版"时，目标产物是 **R3：双语 HTML**；缺 C3 先合并（若此前做过双语 PDF，`source/bilingual/<ID>/` 已存在，可直接 R3）。
- 不要把"翻译""生成 Markdown""编译 PDF""双语 PDF"混为同一个动作：内容层每步只产出对应目录里的源码；发布层只读取源码生成产物。双语合并阶段读 `english` + `chinese` 两层生成 `bilingual` 工程；双语 HTML 阶段读 `bilingual` 工程转换出零依赖网页，不触碰任何 LaTeX 源码。
- 用户同时要求多个产物（如"翻译并生成 Markdown""翻译并输出双语 HTML"）时，按依赖链顺序执行：先 C2 通过结构覆盖检查，再依次发布。

---

## 内容层

### C1 入库（arXiv → source/english）

**目标**：把一篇 arXiv 论文的完整 LaTeX 源码包落库到 `source/english/<arXiv编号>-<技术简称>/`。

- 从 `arxiv.org/e-print/<ID>`（或 `export.arxiv.org`）下载源码包并解压到 `source/english/<ID>/`；保留上游文件原始格式与 `00README.json`（记录 compiler 等编译要求）。
- 在 `source/index.md` 中按名称规范字段建立该论文条目（题目、arXiv 编号、目录、作者、机构、发表时间、关键字、核心贡献、摘要、代码仓库、创建日期）；可使用技能自带脚本 `<skill_dir>/scripts/build_arxiv_index.py` / `<skill_dir>/scripts/rebuild_index_md.py` 维护索引。
- 门禁：主 tex 可定位（`\documentclass` 所在文件）、index 条目存在、图片/bib/sty 等资源完整。上游文件除非修复构建问题不得改动。
- 编译原文 PDF 属 R2（直接吃 C1），入库本身不要求编译。

### C2 翻译（source/english → source/chinese 原地翻译）

#### 前提

- 来源论文已入库：`source/english/<arXiv编号>-<技术简称>/` 存在。
- `source/index.md` 中已存在该论文的条目。

#### 输出位置

- 中文 LaTeX 源码必须保存到 `source/chinese/<arXiv编号>-<技术简称>/`。
- `source/chinese/<paper>/` 必须与 `source/english/<paper>/` 保持同名子目录和主要文件结构。
- 默认不在翻译阶段写 `release/<paper>.md`；除非用户同时要求生成 Markdown。

#### 原地翻译原则

翻译任务是在英文源码基础上做"原地翻译"，目标是让中文 PDF 尽可能保持原文 PDF 的版式和结构。必须遵守：

- 先完整复制 `source/english/<paper>/` 到 `source/chinese/<paper>/`，再在副本上修改；不得改动 `source/english/<paper>/` 原文。
- 保留原始 `.tex` 文件拆分、`\input` / `\include` 顺序、class、bst、bib、图片目录、宏定义和模板文件。
- 保留原始 LaTeX 环境与排版结构，包括 `figure`、`wrapfigure`、`table`、`table*`、`threeparttable`、`tabular`、`tabularx`、`longtable`、`equation`、`align`、`algorithm`、`itemize`、`enumerate`、脚注、引用和 label。
- 只翻译自然语言内容：标题、摘要、正文段落、图注、表注、列表项、算法说明、脚注、附录文字、必要的表格文本。
- 数学公式、数值、表格数据、引用 key、label key、图片路径、代码片段、模型名、基准名、专有名词按语义需要保留。
- 不要把 LaTeX 表格改成 Markdown 表格；不要把图片改成 Markdown 图片；不要重排 figure/table；不要删除原始浮动体。
- 中文源码建议使用 XeLaTeX 编译：必要时在主文件加入 `\usepackage{ctex}`，并把 `00README.json` 的 compiler 更新为 `xelatex`。
- 如果当前环境没有 TeX 引擎，只生成可编译的 `source/chinese` 源码并明确报告未能编译；不要用重排版 PDF 冒充原始模板编译结果。

#### 原地翻译覆盖清单

在翻译前展开主文件中的 `\input` / `\include`，按真实阅读顺序统计并记录：

- `.tex` 文件列表与章节顺序；
- section、subsection、subsubsection、paragraph 数；
- 非空正文段落数；
- equation/align 等公式环境数；
- figure、wrapfigure、table、table*、algorithm 数；
- `\includegraphics` 路径；
- itemize/enumerate 条目数；
- footnote 数；
- bibliography 条目数。

完成后必须对比 `source/english/<paper>/` 与 `source/chinese/<paper>/`：主要结构计数应一致；如果必须改变结构，需说明原因。该覆盖检查同时是 C3 双语合并的前提（两侧块级结构一致才能逐块配对）。

#### 翻译后的衔接

翻译完成后，如用户同时要求编译，转入 **R2：编译 PDF**（中文 PDF 优先从 `source/chinese/<paper>/` 编译，验证后复制到 `release/`）。没有 TeX 引擎时只产出可编译源码并明确报告。

### C3 双语合并（source/english + source/chinese → source/bilingual）

#### 触发条件

当用户要求"输出双语 PDF""中英双语""英中对照""双语合并""先英后中逐段交替"，或目标产物是双语 HTML 而双语工程尚不存在时，先执行本能力。目标是把英文原文与中文译文合并进同一份 LaTeX 工程：每个内容单元（自然段、章节标题、图注、列表项等）**先英文、后中文**，逐段交替直到全文结束。

#### 与 C2 的依赖关系

本能力需要 `source/english/<arXiv编号>-<技术简称>/`（英文原文）与 `source/chinese/<arXiv编号>-<技术简称>/`（中文译文）同时存在。C2 的结构覆盖检查保证两侧块级结构一致，这正是双语合并的前提。若尚未翻译，先完成 C2 再执行本能力。

#### 输出位置

- 合并工程：`source/bilingual/<arXiv编号>-<技术简称>/`（独立目录，不污染 `english` 与 `chinese` 两层）。
- 最终 PDF 属 R2：`release/<arXiv编号>-<技术简称>-bilingual.pdf`（与纯中文版并列，不覆盖任何现有文件）。
- 工程内写 `00README.json`，compiler 标为 `xelatex`。

#### 合并流程

优先使用技能自带脚本 `<skill_dir>/scripts/merge_bilingual_artifacts.py`（当前主力实现）：

```sh
python3 <skill_dir>/scripts/merge_bilingual_artifacts.py \
  source/english/<paper>/main.tex source/chinese/<paper>/main.tex \
  --out source/bilingual/<paper>/main.tex
```

脚本机制（块级 ttype 词法 + 逐块配对）：

1. **块级对齐**：两个 `main.tex` 按顶层内容单元切分（章节命令、段落、任意 `\begin{env}` 环境等），zip 两侧块序列配对；不一致时报错停止，需先核查翻译结构。
2. **逐块配对合并**：
   - 标题/章节：`\section{英文\newline{} \texorpdfstring{\zhstyle}{}中文}`（英文在上、中文在下）；
   - 正文段落：英文段 + `\begin{zh}` 中文段 `\end{zh}`；`\paragraph` 小标题用挂起式（英文标题 run-in 接英文正文，中文标题挂起插入下一个中文正文块开头）；
   - 显示公式环境（equation/align/gather/multline 等）：只保留英文段，中文段删除以避免重复；
   - 图片：只出现一次，双语图注合并进单个 `\caption`；`wrapfigure`/`wraptable` 先改写为 `figure[t]`/`table[t]`（双语 caption 会让环绕浮体高度翻倍导致裁切）；
   - `tcolorbox` 类带标题盒子（`*box` 命名惯例的任意自定义盒子环境）标题在 `\begin` 行合并为 `EN | CN`（两行标题会溢出标题条）；`\resizebox{\linewidth}{!}` 改为 `\fitline`（只缩不放）；
   - abstract：英文摘要 + 中文摘要合并进同一环境；
   - zh 环境内剥离 `\label{...}`（英文侧已定义，避免 `Label ... multiply defined`）。
3. 合并后配套：复制 `.bbl`、图片目录、bib/sty 到双语工程；注入 xeCJK 字体与 `\zhstyle` 样式（见下"默认字体与样式规范"）。同时产出旁证清单 `source/bilingual/<ID>/bilingual-map.json`（`scripts/sitegen/bilingual_audit.py` 的 `write_manifest`：zh 载体单元的 CJK-only key 记录，可 diff、可一致性校验，`<skill_dir>/tests/test_merge_bilingual.py` 钉住清单与产物一致、重跑字节级幂等）。

变体脚本 `<skill_dir>/scripts/merge_bilingual_showlab.py`：面向 showlab 类单栏模板的适配版；论文私有字符串（模型宏取值、机构行、作者注）通过 `--model-name` / `--cn-affiliation` / `--cn-authornote` 参数传入，不得写进脚本。

早期实现 `merge_bilingual.py` / `merge_bilingual_ext.py` 已废弃删除；多文件工程或含 table/equation 的论文一律用技能脚本 `<skill_dir>/scripts/merge_bilingual_artifacts.py`（任意环境皆成块，无白名单遗漏）。

**`\paragraph` 的两种原文结构与对应方案（重要）**：① 原文标题与正文**同行**（run-in，如 `\paragraph{Data Format.}We describe the data format...`）→ 挂起方案，保持 "EN 标题+EN 正文" 同行，中文标题与中文正文同行对照，不插中文到 EN 标题与 EN 正文之间；② 原文标题**独立一行**（`\paragraph{Annotation pipeline.}` 换行后接正文，**无论换行后有无空行**）→ 同样使用挂起方案（LaTeX 默认 `\paragraph` 为 run-in，标题换行接正文仍会同行渲染）。**禁止**输出 `\paragraph{EN\newline CN}` 合并式：默认 run-in 渲染下该形态会把中文标题粘到英文正文之前，呈现 "EN 标题\nCN标题 EN正文" 的错误版式。**合并后审计（必做）**：`grep -c 'paragraph{.*\\newline' <双语>/main.tex` 必须为 0；若历史工程存在残留合并式，转换方法：`\paragraph{EN.\newline \texorpdfstring{\zhstyle}{}CN。}` + 空行 + EN 正文 + `\begin{zh}` CN 正文 `\end{zh}` 改写为 `\paragraph{EN.} EN正文` / `\begin{zh}` `\paragraph{CN。} CN正文` `\end{zh}`，改后重编译。

**嵌套 `\input` 解析 bug**：早期脚本的 `expand_inputs` 以「当前文件目录」而非「主文件目录」解析二级 `\input`（如 `sections/appendix.tex` 内的 `\input{sections/xxx.tex}` 被解析成 `sections/sections/xxx.tex`），嵌套文件不会被展开且两侧一致地"失败"，**无报错但附录双语丢失**。对策：合并前先用自写脚本按 LaTeX 语义（相对主文件目录）递归展平全部 `\input`/`\include`，再喂给合并脚本。

#### 已知坑位（务必遵守）

- **caption 参数内不能用 `\par`**：触发 natbib `\NR@gettitle` 报错（"Paragraph ended before \NR@gettitle was complete"）。双语图注用 `\newline{}` 分隔。
- **字号命令后紧跟字母会出问题**：如 `\footnotesize The ...` 在 hyperref 写 PDF 书签时被重新解析为未定义命令 `\footnotesizeThe`。用 `\footnotesize{}` 隔离命令与正文，并把字号/换行命令加入 `\pdfstringdefDisableCommands`。
- **英文源是 pdfLaTeX 时**：移除 `\begin{CJK}{UTF8}{gbsn}...\end{CJK}` 包装（XeLaTeX 原生渲染汉字）；把 `{\fontencoding{T2A}\selectfont X}` 改写为 `\cyr{X}`（与中文版 preamble 的 `\cyr` 命令一致）。
- **模板 `\AtBeginDocument` 的 `\newgeometry` 会覆盖 preamble 里的 `\geometry`**（如 neurips_2024.sty）。必须在 `\begin{document}` 之后立即用 `\newgeometry{margin=...,headheight=12pt,headsep=25pt,footskip=30pt}` 才生效。
- **大图溢出**：所有 `width=\textwidth` 的图统一加 `height=0.72\textheight,keepaspectratio`；双语图注字符总数 >900 时图片缩到 `0.85\textwidth` 且图注 `\footnotesize`，>1350 时缩到 `0.5\textwidth` 且 `\scriptsize`，避免 "Float too large" 裁掉中文图注。
- **中文样式相对缩放**：`\zhstyle` 用 `\fontsize{\dimexpr\f@size pt * 9 / 10\relax}{...}`（`\f@size` 必须带 `pt` 单位，否则 "Illegal unit of measure"）。不要同时给 CJK 字体加全局 `Scale=0.9`，否则与 `\zhstyle` 双重缩放成 0.81。
- **书签保护**：进入标题/图注的样式命令（`\zhstyle`、`\headingfont`）用 `\texorpdfstring{\zhstyle}{}` 包裹，并在 `\pdfstringdefDisableCommands` 里 `\let` 为空。
- **不污染源目录**：合并工程放 `source/bilingual/<ID>/`，不得改写 `english` 与 `chinese` 两层的原文。
- **ICML/`icml2026` 模板（无 `\title`、`\twocolumn[...]` 首页）双语方案**：
  1. 脚本要求 CN 侧存在以 `\title` 开头的行（否则 StopIteration）；在 `\begin{document}` 前插入假 `\title{...}` 标记行（脚本会将其从输出 preamble 中剔除，不会编译）。
  2. `\twocolumn[...]` 首页块（含 `\icmltitle`、作者、teaser 图）**不能走脚本配对**（会双份输出导致括号不平衡）。对策：把首页区域在 EN/CN 两侧都替换为同一占位注释行（相同 para 块只输出一次），合并后手工替换为双语首页：`\icmltitle{\headingfont EN\\[3pt]\texorpdfstring{\zhstyle}{}CN}`、双语 `\captionof{figure}`（`\newline{} \texorpdfstring{\zhstyle}{}`）、`\begin{abstract}` 内 EN + `\par\begin{zh}CN\end{zh}`。
  3. **页眉 "Title Suppressed Due to Excessive Size"**：icml2026 用 `\vbox{\small\bf 运行标题}` 测高（>6.25pt 即报错），注入的 `\linespread{1.25}` 会撑高误判。对策：在 `\twocolumn[...]` 闭合 `]` **之后**加 `\makeatletter\gdef\@icmltitlerunning{EN title}\makeatother`。注意不能放在 `\twocolumn[...]` 参数内——参数读入时 `@` 不是 letter catcode，`\gdef\@icmltitlerunning` 会静默失效。
  4. **icml2026 版式守卫**：sty 在 `\AtBeginDocument` 检查 14 个布局尺寸，任何 geometry/`\newgeometry` 都触发并排版警告页。阅读版直接删除工程本地 `icml2026.sty` 副本中的整个守卫块；注意各 `\ifdim...\else xxx has been altered.\\\fi` 行本身就会排版文字，只废掉 `\ifmarginsmessedwith` 分支不够。
  5. 模板的固定坐标 `\AddToShipoutPictureFG*` 覆盖层在新 `\newgeometry` 下会与机构脚注重叠：改用 `\printAffiliationsAndNotice{Project page: \url{...}}`。
  6. icml2026 自带 hyperref，无需额外处理；`\abstractname` 未被本地化（xeCJK 方案），无需改回。
- **theorem/proposition 类环境跨块配对报错**：`\begin{proposition}` 与 `\end{proposition}` 分属 EN/zh 交替块时，zh 块先 `\end{zh}` 截断环境（"ended by \end{zh}"）。对策：合并后在 main.tex 手工重写该区域为单个 EN 环境 + 环境内末尾 `\newline{}\texorpdfstring{\zhstyle}{}中文`。
- **CN 段落块内重复 `\newcommand`**：EN 段与 CN（zh）段各含同一 `\newcommand{\kk}{...}`（块内容不完全相同导致未去重）时报 "Command \kk already defined"。对策：zh 块内的副本改为 `\providecommand`。
- **中文斜体回退**：XeLaTeX 下 `\textit` 作用于中文时 PingFang 无斜体字形，加 `AutoFakeSlant=0.15`（`\setCJKmainfont[Color=...,AutoFakeSlant=0.15]{PingFang SC}`）。
- **latexmk 后台运行**：`run_in_background` 时 shell 工作目录不持久，`cd ... && latexmk` 可能丢前缀；用 `latexmk -cd -xelatex /abs/path/main.tex` 最稳。
- **IEEEtran 双语工程的标题/图注换行**：① `\section{EN\newline \texorpdfstring{\zhstyle}{}CN}` 中 `\newline`（`\@gnewline`：`\unskip\nobreak\hfil\break`）在 `\centering` 下因 breakpoint 后的 hfil 被保留、左右伸展不对称导致标题整行左偏不居中；改用 `\\`（`\@centercr`，每行独立段落即恢复居中），并在 `\pdfstringdefDisableCommands` 补 `\let\\\relax` 保书签。② IEEEtran 传统 `\@makecaption` 对宽度不超一行的图注走 `\hbox to\hsize` 路径，hbox 内 `\newline`/`\\` 的 penalty 被静默忽略 → 中英文图注粘成一行；需在双语工程 main.tex 重定义 `\@makecaption` 强制图注走 `\parbox[t]{\hsize}` 路径（复制类定义、删去单行 hbox 分支），caption 内换行用 `\\`。③ `\paragraph{EN\newline CN}` 在 IEEEtran run-in 机制下会把 CN 标题粘到英文正文前；正确形态为 `\paragraph{EN}`（EN 标题 run-in 接英文正文）+ 下一个 `zh` 环境开头插入 `\textbf{CN标题}\par`（CN 标题独立成行 + 中文正文）。④ ctex 会把 `\abstractname` 本地化为"摘要"，英文摘要行变成"摘要—English text"；`\renewcommand{\abstractname}{Abstract}` 恢复，中文摘要块加 `\textbf{摘要}——` 标签。⑤ IEEEtran 双语段落小标题的中英格式需一致：EN 是「`a)` 编号 + 斜体标题 + 冒号 + run-in 正文」，CN 对应 `{\itshape 中文标题：}中文正文`（同段接排，不要 `\textbf{标题}\par` 独立成行）；中文斜体需在 CJK 字体上加 `AutoFakeSlant`（如 0.15）才可见。⑥ 字体按本 skill 默认规范（Inter/Helvetica/PingFang SC）在本机的加载要点：fontspec 带 `Path=` 时必须用完整文件名（`Inter-Regular.otf` + `BoldFont=Inter-Bold.otf` 等，写族名 "Inter" 会报 cannot be found）；`Helvetica` 直接 `/System/Library/Fonts/Helvetica.ttc` 按族名加载（`BoldFont={Helvetica Bold}`、`ItalicFont={Helvetica Oblique}`）；`PingFang SC` 按 fontconfig 族名加载即可（勿写 AssetsV2 路径）；`Microsoft YaHei` 未安装时回退苹方。
- **pdfLaTeX 专用模板（bytedance.cls 等）的 XeLaTeX 兼容**：编译双语 PDF 需在工程副本内处理，不要改上游 cls：① `\pdfoutput=1` 与 `\pdfmapline{...}` 是 pdfTeX 原语，用 `\ifdefined\pdfoutput` / `\ifdefined\pdfmapline` 包裹；② 若模板重定义 `\sfdefault` 为自定义 TFM+TTF 字体（如 bytesans），XeLaTeX 无法使用，改为 `\ifXeTeX\renewcommand{\sfdefault}{lmss}\else ...\fi`，并在 `main.tex` 中 `\setsansfont{Helvetica}`（同时满足"标题 Helvetica"需求）；③ `\DisableLigatures`（microtype）仅 pdfTeX 可用，XeTeX 下跳过；④ sectsty 与 templatesec/titlesec 冲突（`\sectionfont already defined`），移除脚本注入的 `\usepackage{sectsty}` + `\allsectionsfont`，仅保留 `\newfontfamily\headingfont` 供 `\title` 使用；⑤ 检查模板中其他自定义字体族（如 `\fontfamily{bytesansmedium}`），XeTeX 下替换为 `lmss` 等可用族。
- **脚本重跑会覆盖手工修改**：合并脚本每次运行都会重新注入样式并覆盖 `main.tex`，对模板的定制（如移除 sectsty、注入 `\setsansfont`）需要做成合并后的固定后处理步骤，或先跑脚本再统一修补。
- **旧版合并产物补齐新约定**：早期脚本产出的双语工程缺后来加入的约定（如 `\resizebox→\fitline` 重写、字体注入升级）时，直接重跑当前合并脚本补齐；重合并前先快照旧 `main.tex`，合并后 diff 审查正文区差异，确认手工定制是否被覆盖（被覆盖的定制应固化为脚本的固定后处理，而不是再手改回去）。
- **zh 内重复 `\label`**：若 `\label{...}` 与段落文本同属一个 para 块，双语合并会把 label 同时输出在英文侧与中文（zh）侧，导致 `Label ... multiply defined`。中文（zh）侧必须剥离 `\label{...}`（合并脚本已内置）。
- **多行 `\caption`**：跨多行的表注/图注（如表注含内部 `%` 注释行）必须先折叠为单行再合并；caption 参数内以 `%` 开头的行为注释行，若不剔除会把其后同一行文本（包括 `\newline{} \texorpdfstring{...}` 与中文表注）整体注释掉，表现为表注只剩英文、中文丢失。
- **pdfLaTeX 源无 CJK 字体命令**：若源工程 preamble 没有 `\setCJK*` 命令（pdflatex + `\usepackage{CJKutf8}` 时代工程），字体替换不到任何行，合并后 XeLaTeX 中文会缺字体。需注释 `\usepackage{CJKutf8}` 并注入 `\usepackage{xeCJK}` + `\setCJKmainfont`/`\setCJKsansfont`/`\setCJKmonofont`（均加 `Color=<cn-color>`）。若中文等宽字体（如 Arial Unicode MS）本机缺失，回退 `PingFang SC`（先 `fc-list | grep -i <font>` 确认）。
- **大表超宽（Overfull hbox）**：≥10 列的表在版心内容易 `Overfull \hbox` 数十 pt（原论文固有）。可在双语工程 `main.tex` 内把该 `tabular` 用 `\resizebox{\linewidth}{!}{% ... %}` 包裹，不污染 `english` 与 `chinese` 两层。
- **边距压缩与竖版大图溢出**：用户要求压缩页边距时，直接改双语工程 `main.tex` 的全部 `\newgeometry`（标题页、TOC、正文段各有独立 newgeometry，正文段常在 1.5in/1in 左右，可统一压到 0.5in/0.55in；teaser/visualization 宽图页 0.28in 已很小、参考文献保持不动）。注意：textwidth 变大后，竖版长截图（超高分辨率示例图）按 `width=0.75\linewidth` 缩放会超出 letter 物理页高被裁，必须改用 `\includegraphics[width=...,height=0.9\textheight,keepaspectratio]`；超高浮动表（如多 subtable 大表）会把同页文字压到接近页底。验收用 PIL `getbbox()` 对每页渲染 PNG（阈值 200 非白）检查 L/R/T/B 边距 ≥0 且无空页，`Overfull` 应归零。此修改属脚本重跑会被覆盖的后处理，需固化进后处理清单。

#### 默认字体与样式规范

双语工程/双语 PDF 的默认样式（本资料库既定偏好）：

| 项目 | 默认值 | 说明 |
|------|--------|------|
| 英文正文 | Inter | `\setmainfont{Inter}` |
| 英文标题（章节标题 + 论文主标题） | Helvetica | sectsty `\allsectionsfont{\headingfont}`，`\title` 内加 `\headingfont` |
| 中文字体 | PingFang SC | 用户偏好微软雅黑（Microsoft YaHei）；macOS 未装时用系统苹方，装好微软雅黑后改用微软雅黑 |
| 中文颜色 | `7A7A7A`（深灰） | 与英文黑色正文视觉区分，灰度约 50% 黑度，保证可读 |
| 中文相对字号 | 0.9 倍环境字号 | 段落/标题/图注各自环境字号 × 0.9，不写死磅值 |
| 中文内容内英文/数字/符号 | 与中文一致 | 中文段落、标题中文、图注中文中的英文单词、数字、引用编号 `[12]`、`§` 符号、内联公式均同色同字号 |
| 页面边距 | `0.7in` | 减小白边（原模板约 1.5in 左右 + 1in 上下）；用户要求压缩时可在双语工程 main.tex 直接改各 `\newgeometry`（正文段可至 0.5in/0.55in，详见"边距压缩与竖版大图溢出"坑位） |
| 行距 | `\linespread{1.25}` | 模板 10pt 正文默认 12pt 行距偏密；注入 `\linespread{1.25}`（等价 `\renewcommand{\baselinestretch}{1.25}`）：西文 10pt→15pt（1.5×）、中文 9pt→13.5pt（1.5×9pt，zhstyle 按 `\baselineskip×9/10` 比例自动跟随，无需单独设置）。**必须同时**注入段距 `\setlength{\parskip}{0.5em plus 0.15em minus 0.1em}` 与去首行缩进 `\setlength{\parindent}{0pt}`（齐头排式），EN/CN 块之间才有清晰分段间隔，否则行距放大后段落依然挤在一起。副作用：页数约增 15-20%，表格/图注随之增大需复查大表页不溢出；少量 Underfull（段末留白）属行距放宽的正常现象 |

实现要点：

- 中文样式通过 `\zhstyle`（`\color{zhgray}` + `\fontsize{\dimexpr\f@size pt * 9 / 10\relax}{...}`）统一作用于：中文段落（`zh` 环境包裹）、abstract 中文、itemize 中文 item、标题与图注的中文部分（`\texorpdfstring{\zhstyle}{}` 包裹）。
- 行距与段落注入位置在 `\newenvironment{zh}` 之后、`\title` 之前：`\linespread{1.25}` + `\setlength{\parskip}{0.5em plus 0.15em minus 0.1em}` + `\setlength{\parindent}{0pt}`。`\linespread` 在 preamble 生效于 `\begin{document}` 执行 `\normalsize` 时；手工修补既有双语工程 main.tex 时在 `\newenvironment{zh}` 后补同样三行即可（勿只加行距不加段距/缩进）。
- 中文字体只加 `Color=7A7A7A`，**不加全局 `Scale`**，避免与 `\zhstyle` 双重缩放成 0.81 倍。
- 中文等宽字体（`\setCJKmonofont`）保持 `Arial Unicode MS`，仅加同色。
- 字体名依赖本机已安装字体；缺字体时 fontspec 会报错，先 `fc-list | grep -i <font>` 确认，再回退到已装近似字体。

#### 样式定制（可选，按用户要求传参）

默认规范可通过脚本参数覆盖：`--cn-font` / `--cn-mono-font` / `--cn-color`（中文字体、中文等宽字体、中文颜色，hex 无 `#`）、`--en-font`（英文正文）、`--heading-font`（章节与论文主标题）、`--margin`（页面边距，"减小白边"用，默认 `0.7in`）。"中文字号缩小/变灰/换字体/中文段内英文同步/减小白边"等需求都通过上述参数实现，脚本在合并时自动注入对应 preamble 配置。

---

## 发布层

### R1 生成 Markdown（source/chinese → release）

#### 前提
- 中文源码已存在于 `source/chinese/<arXiv编号>-<技术简称>/` 目录中。
- 原始论文资源仍存在于 `source/english/<arXiv编号>-<技术简称>/` 目录中，用于 Markdown 图片链接。
- `source/index.md` 中已存在该论文的条目。

#### "生成 Markdown"的交付契约

当用户要求"生成 Markdown"或在完成原地翻译后继续要求导出 Markdown 时，目标是基于 `source/chinese/<paper>/` 忠实生成可阅读 Markdown，而不是总结论文。Markdown 必须满足：

- 原文每个非空正文段落都有语义等价的译文；保留原始段落边界，除非中文表达确有必要拆分。
- 不得把多个原文段落合并成摘要、要点或概括，也不得用综合评价替代原文。
- 保留动机、解释、限定条件、转折、因果链、实现细节、实验目的和局限性；看似重复不构成省略理由。
- 每个公式、图注、表注、脚注、列表项、算法步骤、附录和参考文献都有对应内容。
- 每个 `figure` 除中文图注外，还必须用 Markdown 图片语法直接引用 `source/english/<paper>/` 目录中的原文图片资源，确保译文可直接预览图片；若原始资源是 PDF，必须先在 `source/english/<paper>/` 对应目录生成同名 PNG，再在 Markdown 中引用该 PNG。不要引用 `source/chinese/<paper>/` 中的图片。
- 表格保留全部数据行、数据列和数值；不得只摘录最佳值或核心指标。
- 算法保留输入、输出、初始化、每一步操作和注释；不得改写为高层步骤摘要。
- 如果受上下文、时间或源文件缺失限制而无法完成，明确报告"部分 Markdown"，不得声称完整 Markdown 已经生成。

"覆盖了主要观点"不等于"完成了 Markdown 译文"。Markdown 文件与分析文件必须隔离：`release/` 保存忠实 Markdown 译文，压缩、重组、评分和批判只写入 `summary/`。

#### 生成 Markdown 前建立覆盖清单

在生成 Markdown 前，先展开 `source/chinese/<paper>/<main>.tex` 中的 `\input` / `\include`，确定真实阅读顺序，并按 section/subsection 统计：

- 非空正文段落数；
- section、subsection、subsubsection、paragraph 数；
- 公式环境及公式组数；
- figure、table、algorithm 数；
- figure 中 `\includegraphics` 引用的图片资源路径；
- algorithmic 步骤数；
- itemize、enumerate 条目数；
- footnote 数；
- bibliography 条目数。

为内容单元赋予稳定标识，例如 `S3.2-P01`（3.2 节第 1 个正文段落）、`S3.2-E01`（第 1 组公式）、`S3.2-A01-L03`（算法 1 第 3 步）。生成 Markdown 时逐项勾销。只有该节所有单元都有对应 Markdown 内容后，才能把该节标为完成。

对 LaTeX 环境中的换行要谨慎：源码行数不是段落数。以空行、章节命令和块级环境边界识别段落，不能按固定行数截断段落、公式、表格或算法。

#### 禁止摘要化

生成 Markdown 时，以下做法均视为内容缺失：

- 用"作者提出……结果表明……"替代完整论证；
- 将多个原文段落压成一个总结段落；
- 删除看似次要或重复的解释、比较、限定条件；
- 把算法代码改写成较少的概括步骤；
- 用"其余配置同上"替代原表中真实存在的数据；
- 只保留表格最优值、均值或主要指标；
- 先写全篇摘要式译文，再依赖后处理零散补齐。

若用户只要求摘要、综述或评价，才允许压缩内容，并应保存到 `summary/` 而非冒充完整 Markdown 译文。

#### Markdown 生成规则

##### 章节标题
- `\title{...}` → `# 中文标题`（一级标题，论文标题）
- `\begin{abstract}...\end{abstract}` → 移除环境标记，在内容前加 `**摘要**` 标记行
- `\section{...}` → `## X 中文标题`
- `\subsection{...}` → `### X.X 中文标题`
- `\subsubsection{...}` → `#### X.X.X 中文标题`
- `\paragraph{...}` → `**中文标题**`
- 移除所有 `\label{...}`
- **必须**生成一级标题（`#`），不得遗漏论文标题

##### 公式
- `\begin{equation}...\end{equation}` → `$$...$$`
- `\begin{equation*}...\end{equation*}` → `$$...$$`
- `\begin{align}...\end{align}`、`\begin{align*}...\end{align*}` → `$$...$$`
- `\begin{gather}...\end{gather}`、`\begin{multline}...\end{multline}` → `$$...$$`
- `\begin{aligned}...\end{aligned}` 等保持 `$$...$$` 内
- `\[...\]` → `$$...$$`
- `\(...\)` → `$...$`
- 内联公式保留 `$...$`
- **自定义命令必须展开为 KaTeX 兼容命令**（见下方"自定义命令处理"）
- **严禁**在正则替换中将 `$$` 替换为数字或其他字符串。处理数学公式时，必须先提取保护 `$...$` 和 `$$...$$` 块，再做其他文本替换，最后还原数学块。错误的替换会导致公式无法渲染。

##### 图/表
- `\begin{figure}...\end{figure}` → 转为 Markdown 引用块格式：
  ```
  ---

  ![图X](../source/english/<arXiv编号>-<技术简称>/figures/<图片文件>.png)

  **图X：标题。** 标题内容...

  ---
  ```
- `\begin{table}...\end{table}` → 转换为 Markdown 表格，保留标题，并像图片一样在表格块前后加入分割线：
  ```
  ---

  **表X：标题。** 标题内容...

  | 列1 | 列2 |
  |-----|-----|
  | ... | ... |

  ---
  ```
- 图/表编号从 1 开始计，在全文中全局递增
- 多个 `\includegraphics` 合并为同一图
- 如果多个图表块相邻，或表格块紧邻图片块，只保留一条共享分割线；不得出现连续重复的分割线，例如 `---` 空行后紧接另一个 `---`。
- 图片链接必须直接指向英文源码目录中的图片资源，**必须使用相对路径**（例如 `../source/english/<arXiv编号>-<技术简称>/figures/fig1.png`），不得使用绝对路径；如果一张图包含多个 `\includegraphics`，按原文顺序在同一图注前逐个插入 Markdown 图片引用。
- 图片 alt 文本应使用图注摘要（例如 `![方法总览](...)`），不得仅用 `![图](...)`。
- 生成后**必须验证所有图片链接的目标文件存在**；不存在时报告缺失项。
- 若原始图片是 PDF，先在 PDF 所在目录生成同名 PNG（例如 `foo.pdf` → `foo.png`），再在 Markdown 中引用生成的 PNG；保留原始 PDF 文件，不要删除或替换上游资源。
- 推荐转换命令：`pdftoppm -png -singlefile source/english/<paper>/figures/foo.pdf source/english/<paper>/figures/foo`。若 `pdftoppm` 不可用，可使用系统等价工具，但输出文件仍必须是同目录、同名 `.png`。

##### 引用
- `\citep{key}` → `[key]`
- `\citet{key}` → `name et al.`
- `\citep{key1,key2}` → `[key1, key2]`
- `\ref{fig:xxx}` → `图X`（用实际编号）
- `\ref{tab:xxx}` → `表X`（用实际编号）
- `\ref{sec:xxx}` → `「章节标题」`（用实际章节中文标题，因为 Markdown 无节号）
- `\ref{eq:xxx}` → `公式X`
- `\cref{...}` / `\Cref{...}` → 同上（判断前缀决定图/表/节/公式）
- **波浪号+引用组合**：`~\ref{fig:xxx}` 和 `~\cref{fig:xxx}` 中的 `~` 必须与 `\ref`/`\cref` 一起替换为 `图X`，**不得**只剥离 `\ref` 而留下孤立 `~` 或空格。常见错误模式：`表~\ref{tab:data}` 被错误转换为 `表 ` （编号丢失），正确结果应为 `表 1`。
- **引用替换后不得留下孤立空格**：替换完成后检查 `图 ` / `表 ` 后跟标点或空行而非数字的模式。
- 移除 `\label{...}`

##### 列表
- `\begin{itemize}...\end{itemize}` → 移除，转为 `- ` 列表
- `\item` → `- `
- `\begin{enumerate}...\end{enumerate}` → 移除，转为 `1. ` 列表
- 嵌套列表保留缩进（2 空格 per level）

##### 行首空格处理
- Markdown 中 **4 个及以上行首空格会触发代码块渲染**，导致正文显示为等宽字体代码块。
- 所有正文行、段落、列表项**不得有行首空格**（数学块 `$$` 内部除外）。
- 列表项统一从行首开始（`- item`），嵌套列表用 2 空格缩进。
- LaTeX 源码中的缩进（如 `\item` 前的空格、段落前的空格）在转换为 Markdown 时**必须去除**。
- 后处理脚本必须检测并清除行首空格（数学块 `$$` 内部除外）。

##### 算法
- `\begin{algorithm}...\end{algorithm}` → 代码块或文本描述格式
- 保留算法标题和步骤

##### 特殊符号
- `\cmark` → `✓`
- `\xmark` → `✗`
- `\texttt{...}` → `` `<...>` ``
- `\textbf{...}` → `**...**`
- `\textit{...}` → `*...*`
- `\footnote{...}` → 注：...
- `\makecell{...}` → 合并为同一单元格文本
- `\textsc{...}` → `*...*`（小型大写字母转为斜体）
- `\textlangle` → `⟨`
- `\textrangle` → `⟩`
- `\textbackslash` → `\`
- `\textbar` → `|`
- `\textgreater` → `>`
- `\textless` → `<`
- `\_` → `_`（文本模式中的转义下划线）
- `\{` → `{`、`\}` → `}`（文本模式中的转义花括号）
- `\,` → 空格（文本模式中）；数学模式中保留
- `\;` → 空格（文本模式中）；数学模式中保留
- `\!` → 移除（文本模式中）；数学模式中保留
- `\:` → 空格（文本模式中）；数学模式中保留
- `\quad` → 空格（文本模式中）；数学模式中保留
- `\qquad` → 空格（文本模式中）；数学模式中保留
- `\newline` → `<br>`（表格单元格内换行）
- `\noindent` → 移除
- `\ldots` / `\dots` → `...`
- `~`（波浪号/不间断空格）→ 空格（文本模式中，非引用连接符场景）
- `\underline{...}` → `**...**`（表格中）或 `*...*`（正文中）

##### 表格元素
- `\toprule`, `\midrule`, `\bottomrule` → 替换为 Markdown 表头分隔符 `---|---`
- `\cmidrule(lr){2-4}` 等 → **完整移除**，正则模式 `\\cmidrule\([^)]*\)\{[^}]*\}` 全部替换为空。**不得**残留 `\cmidrule` 或部分匹配如 `\cmidrule(lr){2-4**`。
- `\cline{...}` → 移除
- `\multirow{n}{*}{text}` → 展平为 `text`（放在对应行对应列）
- `\multicolumn{n}{c}{text}` → 展平为 `text`（放在对应列位置，占用 n 列）
- `\resizebox{...}{...}{...}` → 移除前两个参数，保留第三个参数（表格内容）
- `\begin{threeparttable}...\end{threeparttable}` → 移除
- `\begin{tabularx}{\textwidth}{...}...\end{tabularx}` → 转为普通 Markdown 表格（如作者列表）
- 转换后**必须验证每行列数一致**：用 Python 脚本检查每个 Markdown 表格中所有 `|` 分隔的列数相同。列数不一致会导致表格渲染错乱。
- 嵌套 `\multicolumn`/`\multirow` 展平后，需重新对齐列数，确保表头行与数据行列数匹配。

#### 自定义命令处理

论文常定义自己的 LaTeX 命令（`\newcommand`）。这些在 Markdown/KaTeX 中无法识别，必须展开：

1. **在源码中查找定义**：
   ```bash
   grep 'newcommand\|DeclareMathOperator\|def' common.tex | head -20
   ```

2. **常见替换模式**：
   - `\vect{#1}` = `\boldsymbol{\mathrm{#1}}`
   - `\rvv{text}` = 移除外层包裹，保留内部文本
   - 其他自定义命令类似展开

3. **用 Python 脚本批量替换**：
   ```python
   content = content.replace('\\vect{x}', '\\boldsymbol{\\mathrm{x}}')
   content = re.sub(r'\\rvv\{([^}]*)\}', r'\1', content)
   ```

4. **检查所有数学模式中的命令**：提取 `$...$` 和 `$$...$$` 中的 `\command{` 模式，对照 KaTeX 支持列表验证。

#### 引用编号策略

由于论文中引用是 `\ref{fig:xxx}` 形式，翻译时需要人工映射编号：

1. 统计源码中 `\begin{figure}` 出现的顺序（全局）
2. 记录每个 figure 中 `\includegraphics{...}` 的资源路径，并映射到对应图号
3. 统计 `\begin{table}` 出现的顺序
4. 在翻译中替换为 `图1`、`图2`...`表1`、`表2`...

**图表标题也必须带编号**：图注和表注本身也必须使用编号，即 `**图 1：...**` 而非 `**图：...**`。标题编号和正文引用编号必须来自同一映射表，确保一致。

**注意嵌套 `\input`**：统计图表顺序时必须递归展开所有 `\input`/`\include`，因为图表环境可能定义在被嵌套引入的文件中。只展开一层会遗漏嵌套文件中的图表，导致编号映射错误。

**验证**：翻译完成后统计所有 `图\d+`、`表\d+`，确保最大编号与图/表总数一致；同时检查所有 Markdown 图片链接的目标文件存在，且图号与原始 figure 顺序一致。Markdown 图片链接不应指向 `.pdf`；PDF 原图必须已转换为 `source/english/<paper>/` 同目录同名 `.png` 后再引用。

#### 术语一致性

在翻译文件开头维护术语对照表：
```
### 术语对照

| 原文 | 翻译 |
|------|------|
| end-to-end | 端到端 |
| baseline | 基线 |
| ablation study | 消融实验 |
```

生成 Markdown 过程中遇到新的技术术语时追加到该表中。

#### 后处理：完整性验证

Markdown 生成完成后，**必须运行后处理验证脚本** `<skill_dir>/scripts/md_postcheck.py`，对生成的 Markdown 文件进行全面的自动化检查：

```bash
python3 <skill_dir>/scripts/md_postcheck.py <markdown_file> [--source-dir <chinese源码目录>] [--figures-dir <english图片目录>]
```

脚本检查以下项目，按严重程度分类为 ERROR（必须修复）和 WARNING（建议修复）：

**ERROR 级检查**：
1. **数学分隔符完整性**：`$$` 出现次数为偶数；检测纯数字行（可能是 `$$` 被错误替换为数字的损坏分隔符）
2. **行首空格检测**：数学块 `$$` 外的行不得有行首空格（4+ 空格触发代码块渲染）
3. **LaTeX 残留命令检测**：检查文本模式中残留的 LaTeX 命令，包括但不限于：`\textlangle`、`\textrangle`、`\textbackslash`、`\textbar`、`\textgreater`、`\textless`、`\_`（文本模式）、`\{`、`\}`、`\,`（文本模式）、`\;`（文本模式）、`\!`（文本模式）、`\newline`、`\noindent`、`\textsc{`、`\underline{`、`\cmidrule`、`\multicolumn`、`\multirow`、`\tabularx`、`\begin{`、`\end{`、`\input{`、`\label{`、`\bibliography`、`\appendix`、`\citep{`、`\citet{`、`\cref{`、`\ref{`、`\texttt{`、`\textbf{`、`\textit{`、`\emph{`
4. **表格列数一致性**：每个 Markdown 表格中所有行的列数必须一致
5. **引用断链检测**：`图 ` / `表 ` 后跟空格、标点或行尾而非数字的模式（引用编号丢失）
6. **论文标题存在**：检测一级标题 `# ` 是否存在
7. **图片路径有效性**：所有 `![...](path)` 的目标文件是否存在（需要 `--figures-dir` 参数）

**WARNING 级检查**：
8. **图表标题编号完整性**：`图：` / `表：` 标题缺少编号（应为 `图 N：` / `表 N：`）
9. **图表编号一致性**：标题中的编号与正文引用编号是否匹配
10. **摘要标记存在**：检测 `**摘要**` 标记是否存在
11. **图片 alt 文本**：`![图](...)` 使用了无意义的 alt 文本
12. **KaTeX 兼容性**：提取数学模式中的 `\command{...}`，对照 KaTeX 支持列表验证

脚本退出码：有 ERROR 时返回 1，仅有 WARNING 时返回 0。**有 ERROR 时不得向用户报告"完整 Markdown"。**

#### 分节生成 Markdown 策略

对于长论文（>200 行 LaTeX），按章节分批处理，但每个章节内部仍须逐段生成 Markdown：

1. 阅读并展开论文结构，建立全篇覆盖清单。
2. 按完整 section/subsection 分组，不在段落或环境中间切分。
3. 依照原始顺序处理"正文段落—公式—图表—算法—列表"。
4. 每完成一个内容单元，就在覆盖清单中标记对应关系。
5. 逐节检查段落、公式、图表和算法步骤数量，再进入下一节。
6. 合并后统一术语、引用和编号，但不得在润色时合并或删减原文内容。

若允许使用子代理，可按章节并行生成 Markdown，但必须向每个子代理提供该节完整 `source/chinese` 源码和内容单元清单。主代理合并时必须自行进行覆盖审计，不能仅相信子代理的"已完成"声明。

### R2 编译 PDF（一个引擎，三种源）

#### 触发条件

当用户要求"编译 PDF""生成 PDF""重新编译""渲染 PDF""把源码编译出来"时，执行本任务。目标是使用论文目录中的 LaTeX 工程生成 PDF，而不是重新排版或用脚本仿制 PDF。一个引擎（latexmk + XeLaTeX，特殊模板按 `00README.json` 覆盖）服务三种源码层。

#### 输入目录选择

| 用户要什么 | 源码目录 |
|-----------|---------|
| 英文原版 PDF | `source/english/<arXiv编号>-<技术简称>/` |
| 中文 PDF | `source/chinese/<arXiv编号>-<技术简称>/` |
| 双语对照 PDF | `source/bilingual/<arXiv编号>-<技术简称>/`（不存在时先走 C3 合并） |

- 用户没有指定中英文时：中文翻译任务后默认编译 `source/chinese/`；否则编译 `source/english/` 的原文 PDF。
- 编译前先读取 `00README.json`；如果其中声明了主文件、编译器或 TeX Live 版本，优先遵循。
- 若没有 `00README.json`，通过 `latexmkrc`、`\documentclass`、主 `.tex` 文件、`\input` / `\include` 关系判断主文件。常见主文件名包括 `main.tex`、`paper.tex` 等，部分工程用自定义名（以 `\documentclass` 所在文件为准）。

#### 输出位置

- PDF 先输出到被编译的源码目录中（用于编译验证），例如：
  - `source/english/<paper>/<main>.pdf`
  - `source/chinese/<paper>/<main>.pdf`
  - `source/bilingual/<paper>/<main>.pdf`
- **编译验证通过后，必须将中文 PDF 复制一份到 `release/<arXiv编号>-<技术简称>.pdf`、双语 PDF 复制到 `release/<arXiv编号>-<技术简称>-bilingual.pdf`**，与同名的 Markdown 译文保持一致。英文原版 PDF 留在 `source/english/<paper>/` 即可。
- 不要把 `.aux`、`.log`、`.out`、`.bbl`、`.blg`、`.fls`、`.fdb_latexmk` 等 LaTeX 中间产物作为交付内容；如果仓库需要保持清洁，完成验证后可清理中间产物，但不要删除源码、图片、bib、bst、cls 或最终 PDF。

#### 编译命令

优先使用 `latexmk`，让其自动处理多轮编译和参考文献：

```sh
latexmk -xelatex -interaction=nonstopmode <main>.tex
```

如果 `latexmk` 不可用，按显式轮次执行：

```sh
xelatex -interaction=nonstopmode <main>.tex
bibtex <main>
xelatex -interaction=nonstopmode <main>.tex
xelatex -interaction=nonstopmode <main>.tex
```

对于明确要求 `pdflatex`、`lualatex`、`biber` 或特定构建命令的论文，以 `00README.json`、`latexmkrc` 或论文源码说明为准。

#### 中文 PDF 字体优化方案

编译 `source/chinese/<paper>/` 时，目标是让中文 PDF 既保持原文版式，又适合屏幕阅读。优先使用 XeLaTeX，并在主文件中采用以下策略：

- 使用 `ctex` / `xeCJK` 支持中文，不使用 pdfLaTeX 强行编译中文。
- 本资料库默认中文字体：**苹方 `PingFang SC`**（用户偏好微软雅黑 `Microsoft YaHei`，macOS 未装时用系统苹方；装好微软雅黑后优先使用）。字体必须先通过实际编译验证，若 `PingFang SC` 的 TTC 映射导致 `fontspec` / `xeCJK` 错误，回退到 `Heiti SC` 或其他稳定字体。
- 字体优先级：
  - 屏幕阅读版：中文主字体优先选 `Heiti SC`、`PingFang SC`、`Noto Sans CJK SC`、`Source Han Sans SC` 等无衬线字体，粗体更清晰；
  - 原文论文风格版：若用户要求更接近传统论文，可选 `Songti SC`、`SimSun`、`Noto Serif CJK SC`、`Source Han Serif SC`。
- 推荐屏幕阅读参数：
  - 正文字号约 `9.8pt` 到 `10.2pt`；
  - 正文行高约 `13.5pt` 到 `14.5pt`，或 `\linespread{1.15}` 到 `\linespread{1.22}`；
  - 段间距约 `0.35\baselineskip` 到 `0.5\baselineskip`，避免行距放大后段落过散；
  - 摘要可使用 `10.2pt / 13.2pt` 左右，避免首页过度拥挤。
- 粗体优化：
  - 优先使用字体自带粗体或较重字重；
  - 如果伪粗体 `FakeBold` 触发 `xeCJK` 字形边界错误，不要继续使用，改用稳定的黑体类字体；
  - 粗体必须在正文、列表、图注中肉眼可辨。
- 保留原文图表、页眉、边距和浮动体结构；字体优化不得重排为全新版式。

示例配置，可按本机字体可用性调整：

```tex
\usepackage[fontset=none]{ctex}
\setCJKmainfont{Heiti SC}
\setCJKsansfont{Heiti SC}
\setCJKmonofont{Arial Unicode MS}
\linespread{1.18}
\AtBeginDocument{%
  \renewcommand\normalsize{\fontsize{9.8}{13.8}\selectfont}%
  \normalsize
}
```

如果追求传统论文观感，可改用：

```tex
\usepackage[fontset=none]{ctex}
\setCJKmainfont{Songti SC}
\setCJKsansfont{Heiti SC}
\setCJKmonofont{Arial Unicode MS}
\linespread{1.15}
```

#### 双语 PDF 编译与验证

```sh
cd source/bilingual/<paper>
latexmk -xelatex -interaction=nonstopmode -halt-on-error main.tex
```

- 退出码 0；日志无 `^!`、`LaTeX Error`、`Float too large`、`fontspec Error`。
- `pdfinfo` 确认页数与纸张；渲染抽查首页、正文方法页、图注页、附录页、参考文献页。
- 通过后复制 `main.pdf` 到 `release/<arXiv编号>-<技术简称>-bilingual.pdf`，并清理 `.aux/.log/.out/.fls/.fdb_latexmk` 等中间产物（保留 `main.tex`、`main.bbl`、图片、bib、sty）。
- **像素级边缘扫描（必做）**：`pdftotext -bbox` 只能量化**文字**越界，对矢量图（`\includegraphics` 的 PDF 图）溢出完全失明，文字检查通过不代表矢量图不溢出。必须渲染全部页面做像素检查：页面边缘 25px（100dpi 下约 0.25in，边距 0.7in 内不应有内容）内出现非白像素即溢出。检验方法本身也要先用已知有问题版本验证能检出，再用于验证新版：

```python
from PIL import Image
import glob
for f in sorted(glob.glob('pg-*.png')):  # pdftoppm -r 100 -png main.pdf pg
    im = Image.open(f).convert('L'); w, h = im.size; px = im.load()
    dark_bottom = sum(1 for y in range(h-25,h) for x in range(w) if px[x,y]<200)
    dark_right  = sum(1 for x in range(w-25,w) for y in range(h) if px[x,y]<200)
    if dark_bottom or dark_right: print(f, dark_bottom, dark_right)
```

- **wrapfigure/wraptable 高度风险（双语版尤甚）**：双语 caption 使环绕浮体高度大增（图高 + 中英两行以上图注），页面剩余空间不足时 wrapfig 会把浮体**硬塞到页底直接裁切**（不是安全分页），且 `Float too large` 警告可能不出现。处置：① 优先把 wrapfigure/wraptable 改为普通 `figure[t]`/`table[t]` 浮体（双语阅读场景下不再挤压正文，浮体机制保证永不裁切，`merge_bilingual_artifacts.py` 已内置此改写）；② 若必须保留环绕，需按图实际宽高比（`pdfinfo` 查原始尺寸）计算高度并正确设置 lines 参数，编译后用上述像素扫描确认。

#### 编译验证（通用）

编译后必须验证：

- 命令退出码为 0，或日志中没有致命错误且 PDF 已正确生成；优先追求退出码为 0。
- `rg -n '^!|Undefined control sequence|LaTeX Error|Package .* Error|fontspec Error|Missing character|undefined references|undefined citations|Rerun' <main>.log` 不应出现未解释的严重问题。
- 使用 `pdfinfo` 或等价工具确认页数、纸张尺寸和输出文件。
- 渲染抽查至少首页、正文方法页、实验表格页、附录页和参考文献页，确认：
  - 中文不乱码；
  - 字号和行距适合阅读；
  - 粗体可辨；
  - 图表未大面积错位或溢出；
  - 页眉、页脚、引用和参考文献正常。
- 若字体调整导致页数变化，需要在交付中说明；为了屏幕阅读放大行距导致页数增加是可接受的。

#### 失败处理

- 如果缺少 TeX 引擎或宏包，报告缺失项和已尝试的命令。
- 如果中文字体不可用，列出已测试字体，并回退到可编译字体。
- 如果原始工程本身无法编译，不要伪造 PDF；保留源码并说明阻塞点。
- 如果只生成了部分 PDF 或存在严重排版问题，明确标注为"编译未通过验收"，不要声称完成。

### R3 双语 HTML（source/bilingual → site）

#### 触发条件

当用户要求"输出双语 HTML""生成双语网页""单页双语 HTML""双语网页版"时，执行本任务。产出一个**自包含单文件 HTML**：三态语言切换（中文 / English / 双语，默认中文）、目录悬浮展宽、图片悬浮窗、引用悬浮提示、字体/布局样式面板，`file://` 直接打开、零网络请求。

#### 与内容层的依赖关系

本任务读取 `source/bilingual/<arXiv编号>-<技术简称>/` 双语工程（即 C3 的合并产物：`\begin{zh}` + `\zhstyle` 双语正文、自带图片目录（通常 `figures/` 或 `static/`，随论文而异）与 `.bbl`（文件名可能不是 main.bbl，构建按目录内 .bbl 自动解析，不必与 main.tex 同名）。该工程不存在时回退 `source/chinese/<arXiv编号>-<技术简称>/`（页面退化为纯中文、语言切换禁用）。需要 `source/english/<arXiv编号>-<技术简称>/` 同时存在（宏提取与插图兜底）。尚未翻译时先完成 C2，双语工程缺失时先走 C3。

#### 输出位置

- 单页 HTML：`site/papers/<arXiv编号>-<技术简称>.html` + 同级 `site/papers/<arXiv编号>-<技术简称>/assets/`（图片相对路径）。
- 站内阅读页（书架入口）：`site/papers/<arXiv编号>-<技术简称>/index.html`。

#### 生成命令（在论文仓库根目录）

```sh
python3 <skill_dir>/scripts/build_single_page.py <arXiv编号>-<技术简称>     # 1) 单页自包含 HTML（主交付物）
python3 <skill_dir>/scripts/build_site.py --only <arXiv编号>-<技术简称>     # 2) 站内阅读页（书架可进；用户只要单页时可跳过）
rtk proxy python3 -m pytest <skill_dir>/tests/ -q                          # 3) 回归测试（TDD 套件）
```

两条构建命令各自独立执行 tikz 编译（同一片段会编译两次，失败警告重复出现属已知行为，非两次不同失败）。

依赖：pandoc、xelatex、pdfcrop、pdftoppm、node（KaTeX 服务端渲染，`<skill_dir>/scripts/sitegen/node/` 已含 npm 依赖）。

#### 交付契约（页面能力清单，改样式时不得回退）

- 自包含：CSS/JS/KaTeX 全部内联，KaTeX 字体内嵌 base64 woff2，`file://` 直接打开零请求。
- 三态语言切换：中文 / English / 双语，默认中文；顶栏标题、目录、章节标题、正文、图注、表题同步显隐；未配对内容恒显。
- 段尾「原/译」半透明小标签（不独占一行，块级盒内放进最后一项行内末尾）：点击弹出悬浮窗显示另一语言；浮窗宽度=正文列宽、高度=完整显示不滚动、可拖动/缩放/驻留屏幕，图注中英文两行。
- 图片浮窗：弹出尺寸按原图自然大小等比缩放（上限 1280 宽 / 84% 视高）。
- 目录：sticky 固定不随正文滚动 + 独立滚动条；鼠标悬浮时浮层展宽至最长标题完整显示（占位槽模式，正文零重排）；点击条目平滑滚动到章节。
- 图/表卡片：圆角白底包住内容与 caption，宽度=正文列宽；超宽表格卡片内横向滚动。
- 章节锚点平滑滚动；正文引用序号悬浮直接显示参考文献条目；右上「Aa 样式」面板（字体方案 + 字号 + 布局 标准/宽屏）。

#### 验证

- 构建期双语完整性审计（门禁，方案一）：`build_paper_html` 写页后自动执行 `<skill_dir>/scripts/sitegen/bilingual_audit.py` 的审计——以双语 main.tex 的 zh 载体（`\begin{zh}` 环境 + `\zhstyle`/@@ZHSPLIT@@ 行内标记，CJK-only sha1 key，宏定义语句剔除、单 token 无参文本宏在引用处展开）与产物 HTML 的 zh 区域做**多重集比对**，丢失/截断/重复/合并 → ValueError → `build_site` 记 [skip]（strict 模式 exit 1）。**fresh 构建出现 [skip] 即为真实丢失**：按审计消息（缺失=管线丢内容 / 多余=HTML 区域无源载体）先定位归一层（审计抽取保真 → preprocess 归一 → merge 产物），修完重跑，不得绕过或弱化门禁；未重建的历史页面沿用旧产物，其失真不视为本次构建问题，判定一律以 fresh 构建为准。
- 单测：`rtk proxy python3 -m pytest <skill_dir>/tests/ -q` 全绿（`<skill_dir>/tests/test_single_page.py` 是单页契约测试）。全量套件含 LaTeX 编译类测试，正常需数分钟；若 10 分钟无输出，用 `rtk proxy python3 -m pytest <skill_dir>/tests/<单文件> -q` 逐文件定位，不要无限等待。命令必须带 `rtk proxy` 前缀（裸 `python3 -m pytest` 会被 rtk 包装层错误快捷化为 spawn pytest 可执行文件，PATH 无 pytest 即报 No such file or directory）。
- 产物静态检查（命令模板，`<HTML>` 为产物路径）：

```sh
# 1) 占位=0：矢量图/插图缺失提示不得残留
python3 -c "h=open('<HTML>',encoding='utf-8').read(); print(h.count('矢量图未能转换'), h.count('插图缺失'))"
# 2) html.parser 栈平衡：零未闭合、零错配（参考实现见 <skill_dir>/tests/test_paper_page.py 的 DOM 断言）
# 3) 宏展开内容存在：抽查正文自定义文本宏，产物中零未展开残留
#    （\宏名 原样出现即残留）且其展开值存在
# 4) 哨兵残留=0：__TIKZ__、__FIG__、@@ 不得出现在产物
```

- 浏览器（ego-browser）：三种语言模式逐一截图检查显隐与几何（目录同行、浮窗尺寸、标签行内）。

#### 已知坑位（务必遵守）

**pandoc 转换与宏提取**

- pandoc 只展开内置与显式提供的宏：自定义宏靠 `<skill_dir>/scripts/sitegen/texsource.py` 的 `extract_macros` 提取后随 preamble 提供。含 `@` 内部命令的定义（`\def\@fnsymbol` 等）整条跳过，否则独立编译必炸。
- `\newcommand*` 星号形式提取时正则**不能以 `\b` 收尾**（`*` 与 `{` 之间无词边界，回溯后 `m.end()` 落在 `*` 前，语句被截成残缺定义），残缺定义会让 pandoc 解析崩溃、正文宏全部不展开——症状是某类内容整体消失。
- `\includegraphics[...]` 可选参数内的注释行/空白行会让 pandoc ConvertError：convert.py `_strip_comments_in_graphics_opts` 已内置。
- pandoc 把 `'` 转义成 `&#39;`，公式送 KaTeX 前必须 `html.unescape`，否则 ParseError 后公式原码裸红显示。

**双语配对与语言切换（assemble 层）**

- 块级 zh（tcolorbox/minipage/列表）必须用 `<div class="zhblock">` 包裹，`<p>` 内嵌块级会被浏览器拆散 DOM；配对后必须做 **DOM 级**验证（html.parser 栈）确认 zhblock 是 `.pair` 直接子级——字符串断言看不出嵌套错误。
- 外层 div 内嵌块级 EN + 相邻 div.zh 内也是块级的"包装形状"（自定义盒子宏展开结果）必须走 `_WRAP_PAIR_RE` 预匹配，否则内层闭合标签被通用配对误当锚闭合，zhblock 嵌进 enz 内部，语言选择器全部失效。
- **display 公式占位符会终结配对正则的防回溯捕获**：占位符本身是 `<div data-mid="mN"></div>`（div，不是 span——span 是行内公式），`_PAIR_RE` 的 `(?:(?!</div>).)*?` 在占位符自闭合 `</div>` 处硬停——EN 锚含 display 公式就永远配不上对，EN/ZH 副本双双恒显即"中英错乱"；ZH 侧更会把占位符的 `</div>` 误当 zh div 闭合，截断出未闭合 div。捕获必须把占位符当原子 token 放行（assemble.py `_MATH_PH_TOKEN` 分支）。**验收识别法**：定理/段落体内含 display 公式即落单（两种语言模式同时可见），构建后按定理类 div 全扫。
- 行内配对（`_INLINE_PAIR_RE`）：zh span 闭合与容器闭合间可夹 `</em>`（斜体环境）等标签，惰性捕获跨 `</span></p>` 会吞掉后续全部段落并留未闭合 span.zh；`<div data-mid>` 占位符的 `</div>` 会被误当 zh 闭合。已内置：配对前把占位符改写为无尖括号哨兵（_mask/_unmask_math_placeholders）+ zh 捕获不跨 `</span>`/`</p>` + 尾部容忍夹层闭合标签。
- **行内 zh 标记严禁插在段中**（后随 display 公式处）：产物 span.zh 会向后吞公式与其后英文正文——C2/合并产物必须用空行分隔的 `\begin{zh}…\end{zh}` 独立段。
- **zh 环境内不得有未闭合花括号/孤立定界符**：verbatim 邻接的 `}`/`{\small` 碎片行（EN 段块与分组片段粘连所致）、孤立 `\[`/`\]` 粘连，都会让 pandoc 从该环境起吞掉后续大段内容；后者还需把 EN 侧紧邻 `\[` 移到 zh 环境之后（zh 环境必须在 math 区域外）。合并产物做碎片清理后再构建。
- **zh 配对捕获里的内层 `</p>` 不能粗暴剥**：`_PAIR_RE` 的惰性 zh 捕获止于内层 `</div>`，zh 以内层 `</p>` 结尾（zh 块含定理环境 div.definition>p 时）——旧的尾部 `</p>` 剥除会吃掉它 → zhblock 内 `<p>` 无闭合，浏览器隐式收口把后续内容拆出语言容器。现在只剥完整裸 `<p>…</p>`（assemble.py `_strip_bare_p` 全匹配才剥）。**验收识别法**：html.parser 栈扫描 `<p>` 隐式闭合（`<p>` 未闭合又遇块级开始标签）。
- **兄弟块配对形状（双语源复制整个环境进 zh 环境时）**：EN 块级 div 含嵌套子 div（pandoc 的 `algorithm>algorithmic`）+ 相邻 div.zh 是**兄弟**而非内层——`_PAIR_RE` 防回溯捕获止于内层 `</div>`、`_WRAP_PAIR_RE` 只认 div.zh 在外层内部，兄弟形状无人认领 → ZH 副本恒显。assemble.py `_SIB_BLOCK_PAIR_RE` 已内置（须先于 `_PAIR_RE`，内层原子捕获同样放行 display 占位符 token）。
- **zh 环境只含 `\footnotetext` 时产出空 div.zh**：脚注内容走脚注区，zh div 变空盒——空配对噪声须在配对前丢弃（`_EMPTY_ZH_DIV_RE`），否则夹在已配对内容与下一对锚之间永远残留。
- **含标题（`\paragraph` 等）的 zh 环境 → pandoc 输出 `<section class="zh">` 而非 div.zh**：配对正则全不认 → 整节恒显（高频形状）。转换层已内置 `_normalize_zh_sections`（平衡深度改写为 div.zh；footnotes 等其他 section 不动）。**改写产物与下游匹配器必须同步契约**：归一化产物带 id（`<div id="…" class="zh">`），下游配对正则不得硬编码字面 `<div class="zh">`——assemble.py 统一用属性容忍的 `_ZH_OPEN`（`\bclass="zh"` 锚定，不会误配 zhblock）。验收加查 `<section[^>]*class="zh"` 残留=0。
- **多段块序列配对缺失**：`_PAIR_RE` 只能锚最后一个 EN 块 → 前面段落裸露恒显，ZH 整体吞进 p.zhblock 会产出 **p 嵌套（非法 HTML）**——浏览器隐式闭合把内层段落拆出语言容器、全模式可见。assemble.py `_bulk_pair_sub`（线性标签扫描）：EN 块序列（p/h4-h6 混合）+ div.zh 内块序列，等量同型逐段 1:1（标题对包 enz/zhblock div——pair 的 h4 子级没有语言隐藏规则）；不等量/型别错位打包 div.enz+div.zhblock。验收加查 p 嵌套（`<p class="zhblock"><p>`）=0。
- **配对类测试必须用 pandoc 真实换行布局**：紧凑单行字符串能配、元素间带 `\n` 的真实输出配不上（`<div class="zh">` 开标签后的换行曾是块序列正则的盲区）。手写测试样例一律按 pandoc 实际输出换行排版。
- **正则回溯灾难（曾把单页构建挂到数十分钟）**：(a) `(?:TOKEN|(?!</p>).)` 的 token 分支与通配点重叠——懒惰回溯时每处 math 占位符两条路径；(b) `(\s*X\s*)+` 边界空白二义；(c) **p+h4 交替序列**是最大指数源（纯 p 序列线性、含 h4 交替爆炸）；「整体失配」的输入（无 zh div 的 zh-only 页，每段起点全量失败回溯）是温床。**出路是线性标签扫描（`_bulk_pair_sub`），不要继续调正则**——每次"修复"只挪走一个指数源。挂死类缺陷不会在功能测试露头：**性能回归必须进套件**（构造含占位符段落 × 无配对目标的输入，断言秒级完成；RED 阶段会真挂死，用子进程 timeout 强杀守卫跑 RED）。
- **h4-h6 段落级标题（`\paragraph` 惯用法）也要双语**：无 zen 包裹时 zh 模式 EN 半截恒显、en 模式 span.zh 恒显。make_toc 内 `_wrap_h46` 已内置（不进目录、不编号）。
- **通用行内显隐规则**：正文/标题/表格内未配对的 `span.zh`/`span.zen` 曾全模式恒显。site.css 已内置 `body.lang-en span.zh` / `body.lang-zh span.zen` 通用隐藏（双语模式都显示）。
- **混语言脚注区**：脚注 li 级 EN/CJK 交错、fn 锚点 id 必须保留——li 级语言分类 fzh/fzen（启发式：CJK>10 字 / EN 词组≥8；已有 class 不动），site.css 按模式隐藏整条。普通列表 li 不受影响（只认 id="fnN"）。
- **定理族编号必须镜像 pandoc**：pandoc 对 amsthm 定理族环境（theorem/lemma/proposition/definition/observation/…）按类型独立计数、EN/ZH 副本逐实例计入（EN=1,3,5…ZH=2,4,6…）。numbering.py 计数器表必须含同集合，`\ref{prop:x}` 才能对上页面上 pandoc 印的 "Proposition N."。algorithm/algorithm2e 走 alg 计数器。

**审计门禁（bilingual_audit 契约）**

- 审计抽取器（`bilingual_audit.py`）与装配层（`assemble.py`）的 zh 形状识别约定必须同步改（zhblock/fzh/span.zh 采集面、figcaption 合成「图/表 N：」前缀剥离、目录/顶栏/sec-abs/sec-refs/KaTeX annotation 排除清单等），改动一侧必须连跑 `<skill_dir>/tests/test_bilingual_audit.py` 与 `<skill_dir>/tests/test_build_cli.py`。
- 审计门禁只约束**双语层论文**（`paper.bilingual`）：纯中文层论文 src_dir 是 chinese 层、无 zh 载体真值，误审会把整页判多余。
- 挂起式段落 EN 序列被 display 公式占位符夹断时，zh 侧前导 h4 标题会与正文合并进单一 zhblock → 标题载体缺失 + 正文错配：assemble.py pack 分支已内置 zh_inner 以 h4-h6 开头时拆为同 pair 内两个 zhblock 直接子级（`.pair > .zhblock` CSS 语义保持）。
- 挂起式段落（zh 环境首部 `\paragraph{CN标题。}正文`）在产物侧是 h4 标题区域 + zhblock 正文两个区域：审计抽取器按 `_ZH_ENV_HEAD_RE` 拆标题/正文两载体镜像该语义（不拆则合并载体缺失+区域多余成对）。
- 挂起式标题可无中文（如 `\paragraph{Choice。}`）：审计源侧标题载体绕过「无中文丢弃」、直接走 `_content_key`（alnum 回退），否则 HTML 侧 h4 区域报多余。
- 含 `\diagbox` 的 table 族环境会被 convert 层抽哨兵独立编译 PNG（caption 文字进图片，不可审计）：审计与 tikzpicture 同类排除，否则假缺失（`normalize_float_envs` 先 table*→table，故原始 table*/wraptable/longtable 都要排除）。
- zh 环境里纯命令（`\renewcommand`/`\setcounter` 族）不是载体（不渲染可审计文本，审计侧不采）；裸 `\zhstyle` 独占行（minipage 表注惯例）与跨行 caption 的 CN 延续按块收集（`_block_open_depth`）。
- 无参单 token 文本宏（如 `\renewcommand{\appname}{附录\xspace}`）的展开体常含中文：审计源侧先在引用处展开再取 key，宏定义语句本身从 body 剔除（见"验证"节）。
- zh 环境内的段界与脚注必须按 pandoc 渲染粒度拆载体：`\par` 是段界（装配层逐段配成独立 p.zhblock 区域），`\footnote{…}` 内容被 pandoc 抽到文末脚注区（li.fzh 区域）——源侧不拆则合并载体缺失、逐段/脚注区域恒多余。audit 的 `_PAR_SPLIT_RE`/`_extract_footnotes` 已内置；`\parbox`/`\partial` 等含 par 前缀的命令不作段界。

**表格与浮动归一（preprocess/sanitize）**

- pandoc 表格脆弱点已在 `<skill_dir>/scripts/sitegen/preprocess.py` 的 `normalize_float_envs` 统一归一：`threeparttable` 拆壳、`wraptable`→`table[t]`、`multirow`（含 `\multirow{n}*{内容}` 星号后置形态）/`shortstack` 拆包、单元格 `\color{色}{值}` 剥壳（色组会被 pandoc 连格吞掉；裸开关 `{\color{x} …}` 不动）、figure 内含 `\captionsetup{type=table}` 的 minipage→`table[h]`、纯表格 figure 拆壳（防表 caption 被二次提升为 figcaption 双份）。遇到新形状：先看审计 [skip] 消息分清缺失/多余再决定在哪层修。**验收识别法**：页面表格以「A & B」字面或 `&amp;` 文本行出现、caption 消失，即表格环境退化（先对照双语源表格环境逐构造二分：用 pandoc 单独跑隔离的表环境，逐个剥构造看哪个恢复真表）。
- `\setlength{len}{val}` 之后的游离 `{` 包裹组（列间距压缩惯例，超宽基准表常见）会让 pandoc 把整个 table 浮动体**静默丢弃**——数据行与双语 caption 全部消失，页面无任何痕迹。normalize_float_envs 已内置剥组留内容（仅当组内含 tabular 族环境；setlength 本体保留）；测试用 pandoc e2e 断言归一后表与 caption 双双在。
- **`\twocolumn[…]` 通栏 teaser 与 `\captionof`**：pandoc 的可选参数扫描处理不了参数内的环境——`\twocolumn[\begin{center}…\end{center}]` 里 center 永远等不到闭合，报 `expecting \end{document}`；`\captionof{figure|table}{…}` 在浮动体外则被**连参静默吞掉**（题注消失）。sanitize 已内置：`\twocolumn` 是纯版式命令，剥命令与方括号定界符保留内容（括号配平失败回退原文）；`\captionof{figure|table}{…}` 重写为 `\begin{figure|table}[H]\caption{…}\end{…}`。**逐实例扫描循环里 `re.search(doc, idx)` 的 match 坐标是绝对位置——不得再加 idx**（首轮 idx=0 碰巧正确，第二个实例起双重累加把重写落点飞到无关正文：空 caption + 任意残尾、构建直接炸）。测试必须覆盖**同文档多实例**（嵌套组/多行参数），单实例测试测不出坐标累加错误。
- **`\multicolumn` 内层列规格含 `@` 表达式会让整表退化**：`\multicolumn{2}{@{}l}{…}` / `{r@{}}` 让 pandoc 的表格解析器失败，连正常数据行一起丢成段落（对照组：`\multicolumn{2}{l}{…}` 正常、`@{}` 在表级列规格里正常）。sanitize 已剥 multicolumn 内层的 `@{}`/`|`。**验收识别法**：页面上表格内容以「A & B」字面形式出现、或只剩表头加粗行、或整表缺失——先怀疑表格环境退化，对照源文件表格环境（longtable/multicolumn+@）定位。
- **longtable 必须转成 table+tabular**：pandoc 解析不了 `\endfirsthead/\endhead/\endfoot/\endlastfoot` 机制——列规格泄漏成字面文本、表头行重复两遍、全部行退化成 `&` 相连的段落、不产生 `<table>`。构建已内置转换（convert.py `longtable_to_tabular`：剥 head/foot 块、保留 endfirsthead 表头行作首行、caption+label 保留在 table 内、p/含控制序列长度的列退化为固定宽度）。
- **`\captionof{figure|table}{…}` 的 label 绑定用 pending 计数器**（ICML teaser 惯用法 `\twocolumn[\begin{center}\captionof{figure}{…}\label{fig:teaser}…\end{center}]`）。TeX 语义：label 绑最近的计数器步进——captionof 步进 fig/tab 并置 pending，label 取 pending；浮动环境内的 captionof 不重复步进（caption 已随环境步进）；编号环境/节开始重置 pending（numbering.py 已内置）。
- **注释块 `%\{` 开头、孤立 `}` 结尾的模板文物会让 pandoc 报 `unexpected }`**（如标题区 center 内 `%{\normalsize…` 多行注释 + 忘注释的裸 `}`；TeX 容忍、pandoc 不容忍）。sanitize 已内置 `_neutralize_commented_open_stray_brace`：孤立 `}` 行紧跟的注释行串含行首 `%{` → 该 `}` 注释掉。规则锚定行首 `%{`（整块被注释的组开头），`{\large` + 注释 + `}` 的合法结构不受影响；注释行内**其他位置**的 `{`（如 `% $^{number}$`）不算开启。

**tikz/算法独立编译（convert/compile_tikz）**

- tikz/复杂表格片段转图：复制论文自带 `.sty/.cls` 进编译目录；`table` 浮动转 `center`、`\caption` 转 `\captionof`；用 `article + varwidth` 包裹（standalone 竖排模式不支持 center/换行）；`@@ZHSPLIT@@` 哨兵转 `\\`。**内容全被注释的 tikzpicture（模板横幅残留）跳过抽取**（`_has_drawable_content`：剥 begin/end 含 `[options]` 后无未注释非空行即不抽）——抽取后哨兵编译必败、占位符又被 pandoc 静默吞掉；留原文给 pandoc 干净（env 消失、正文无损）。判内容时别按行排除 begin/end——单行环境（`\begin{tikzpicture}\draw…\end{tikzpicture}` 同行）会被误杀。
- `\usetikzlibrary{…}` 必须随宏提取进入独立编译（缺库报 Unknown arrow tip kind 'Stealth' 等）；tikzpicture 内嵌 `\includegraphics` 时被引用图片必须一并复制进编译目录（只复制 .sty/.cls 会报 File not found），且需确保 `graphicx` 在包列表。
- `\includegraphics` 引用 `.eps`（arXiv 原包常见）而工程内只有同名 `.pdf`（C2 转换产物）时，扩展名回退必须按同基名**替换**匹配——追加式回退试不到替换形态，图全部 `__MISSING__`。figures.py `_resolve_image` 已内置（prepare_figures 与 compile_tikz 共用：追加扩展优先、同基名替换次之）；compile_tikz 命中替换时按实际文件名复制并改写片段引用（xelatex/graphicx 无法直接收 eps）。验收识别法：页面图区空白、构建警告「图缺失」而磁盘确有同名不同扩展的文件。
- `\resizebox{\textwidth}{!}{%…tikz…%}` 包裹片段时，哨兵在 pandoc 未知命令参数内会被**连参静默丢弃**——产物只剩图注、无占位无提示。转换层必须在哨兵替换后剥掉包住哨兵的 resizebox 包装（见 convert.py unwrap_resizebox_around_sentinels）。验收时若图片数比原文图表数少且无占位，优先怀疑此类静默丢失。
- **figure 环境内 `\newcommand` 包装宏会让图静默消失**：论文惯用自定义角标/存盒包装宏（定义写在 figure 体内，如 `\newcommand{\xx}[2]{\sbox…\usebox…}`），调用形如 `\xx{a}{\includegraphics{…}}`。pandoc 会**注册并展开体内定义的宏**，展开时参数组里的 `\includegraphics` 被静默丢弃——即使定义是 `\usebox{#2}` 也一样；结构（subfigure/minipage div、caption、label 锚点）全部还在，只有图消失，页面表现为**空的圆角占位框**。`\newsavebox` 本身无害，`\sbox{\box}{IMG}` 是存图调用需剥壳。转换层已内置通用剥壳（convert.py `_unwrap_graphic_wrappers`：参数组含 `\includegraphics`/`__TIKZ__` 哨兵的自定义命令保留含图组、迭代剥到不动点，安全清单见 `_UNWRAP_SAFE_CMDS`）。**验收识别法**：页面图片数少于原文图表数、图注正常但图区空白，逐图核对；优先怀疑包装宏（adjustbox/raisebox/rotatebox 链及自定义存盒宏）与 resizebox 类静默丢失。已知的次要残留：`\makebox/raisebox/rotatebox` 包的**纯文字**（如旋转的 y 轴标签）不在剥壳范围（只剥含图组），仍会被 pandoc 丢弃。
- **preamble 存盒包装宏会让表/图静默消失**：`\newcommand{\xx}[1]{\savebox{\box}{#1}…\usebox{…}}`（超宽缩放惯例）被 pandoc 注册展开，参数组里的 `tabular`/图被丢弃——与含图包装宏同类。`_unwrap_graphic_wrappers` 的含内容参数组判定已覆盖 `\begin{tabular}` 族环境，安全清单外的包装宏一律剥壳保留内容。
- **论文模板的排版副作用会污染 tikz 独立编译渲染（两类机制，均可致"整页空白图"）**：
  1. **会议模板竖尺**（ICLR/CVPR 系：sty 内 `\AddToShipoutPicture` + `\ifxxxfinal\else` 在每次 shipout 向页边画零填充行号尺；如 ICLR 系模板的开关是 `\iclrfinalcopy`，普通 preamble 宏提取不带裸语句所以进不了独立编译）。它是 shipout 覆盖层，`\pagestyle{empty}`/`\thispagestyle` **管不住**；lineno 包的 `\AtBeginDocument{\linenumbers}` 行号同理。
  2. **窄文本块裁图**：模板把 `\textwidth` 改窄并居中时，tikz 内嵌 `\includegraphics[width=\linewidth]` 从文本左边距起排，图按页宽/默认版式计算就超出右页边被**整段裁掉**。
  构建已压制（compile_tikz：`\begin{document}` 后注入 `\ifdefined\nolinenumbers\nolinenumbers\fi` + 对各类 `\ifxxxfinal` 开关置 true + `\ifdefined\ClearShipoutPictureBG\ClearShipoutPictureBG\fi` + `\thispagestyle{empty}`；document 前把 `\oddsidemargin/-evensidemargin=-1in`、`\textwidth/\columnwidth/\linewidth=\paperwidth`，图完整落页后由 pdfcrop 裁到内容区）。**验收识别法**：渲染图出现行号/页码/页眉，或图片长宽比接近整页而内容缩在角落，或图右侧文字被垂直截断——均属 sty 副作用泄漏，对照 `figures/` 原始 PDF 判断裁切是否来自编译。
- **algorithm2e 伪代码环境必须抽哨兵走独立编译**：pandoc 解析不了 `\SetKwInOut/\Input/\For/\Return`，全部静默丢失 → Algorithm 块整体消失。转换层 `_extract_tikz` 已含 algorithm2e；独立编译还有两个前置，均在 compile_tikz 内置：(a) texsource 抽 usepackages 时剥掉了算法包选项——algorithm2e 无 `algo2e` 选项时环境名是 `algorithm` 而非 `algorithm2e`，报 Undefined environment，检测到片段含该环境时重注入 `[ruled,linesnumbered,algo2e]`；(b) `fontawesome/fontawesome5` 依赖系统装好的图标字体，缺字体整次编译直接炸，片段无 `\fa` 命令时剔除。
- **双语哨兵 → `\\` 的替换必须分位置**（compile_tikz）：组首 `{\zhstyle …}`（双语续行惯例）、行首哨兵、`\newline{}` 后紧跟哨兵——这些位置换行已存在，直接删标记；只有行中哨兵才换成 `\\`。`\\` 落在 algorithm2e 行首竖直模式报 "There's no line here to end"；错误行号会被 TeX 报到很远的后续语句上，别信 l.NNN，用探针二分定位（全量 → 去疑似形状 → 对照）。
- **`\end{equation}` 与英文后文之间无空行（共享公式惯例）**：LaTeX 语义下这仍是同一段落，pandoc 会把 display 公式与英文后文并成一个 `<p>` → 双语配对后公式落进英文侧，中文模式下公式消失。转换层已在占位替换后把「段首 display 占位 + 同段文本」拆成独立段落（convert.py `_LEADING_MATH_SPLIT_RE`，只认 div 占位、行内公式不受影响）。**验收识别法**：中文模式下浏览公式时逐节检查，编号公式若整体消失即此坑。
- compile_tikz 失败仅返回 None、警告不含 xelatex 日志、workdir 随构建删除：需要诊断时在 scripts 外手工复刻 doc 构造跑 xelatex 取完整日志（技能执行者不要为此改构建代码，向用户报告）。

**验收纪律**

- **验收「中英错乱」的直接信号是全站裸 `div.zh` 计数**：site.css 的 `lang-en` 只隐藏 `.pair > .zhblock`（及标题/图注 span），裸 div.zh 在**所有**语言模式恒显——每处都是一个未配对中文块。验收命令：`grep -c '<div class="zh">' 各页面`（应为 0；标题/图注的 `span.zh` 不在此列）。同时记得其余页面可能是旧代码的陈旧产物——排查覆盖率前先确认各页构建批次；验收前至少重建受影响论文，全量重建见"最小重建"规则（须用户明确要求）。
- **落单定理扫描的两类假象**：(a) 定理 div 直接子级是完整 `div.pair`（双语源以内联 `@@ZHSPLIT@@` 把中文副本写进定理段 → 行内配对把 pair 放进定理 div **内部**）是功能正确形状，扫描须接受"pair 父级"，只报既非 pair 子级、又无 pair 子级的定理 div；(b) KaTeX 渲染产物内嵌 `<annotation encoding="application/x-tex">` 原始 TeX，tag-strip 纯文本 dump 会把它暴露成"裸 LaTeX 泄漏"假象——判断公式泄漏看 katex-error 计数与计算样式，别信文本抽取。另：诊断用过的 pandoc 输入捕获（monkeypatch `_run_pandoc` 存盘）会随 sanitizer 演进过期——sanitizer 变更后必须重新捕获，旧输入复跑会在已修复处报错。
- **验收扫描的两条纪律**：(a) 自定义 HTML 扫描器**必须保留非目标标签**——曾在跳过 pair 子树时把其余标签一并剥掉，后续 `<p>` finditer 永远 0 匹配，整轮"全站通过"是假绿；(b) 静态扫描只是廉价预滤，**浏览器渲染扫描（TreeWalker + computed style）是权威**。扫描判读：lang=zh 纯中文页（seg disabled）的 EN 模式命中全是假阳性；参考文献 `<ol class="refs">` 是 `sec-refs` h2 的**兄弟**而非子级（按祖先排除会漏）；表格单元格/未翻译图注/附录 prompt 模板属内容层缺口，不是机制错乱。
- **手工复刻管线调试时的路径陷阱**：`source/chinese/<ID>` 是**纯中文翻译**，`source/bilingual/<ID>` 才是双语源——手工复刻必须用 discover 出的 PaperSrc.src_dir，别手拼目录名（拿错目录会得出"编译正常"的假阴性，恰好掩盖哨兵类坑位）。probe 二分 compile 失败时 monkeypatch `compile_tikz` 打印 workdir 可保留 xelatex 日志。
- ego-browser 验证必须在重建后重新 goto：旧 page 是陈旧 DOM，会产生假阴性。ego-browser CLI 挂起时不要反复重试，改用静态 DOM 检查并向用户说明。脚本文件方式（`ego-browser … script.js`）在本机不可用，改用 `-e "$(cat 文件)"` 传整段脚本。
- 全量 pytest 约 15-17 分钟（含多次 xelatex 编译）；逐文件/逐用例跑则秒级到分钟级，改哪层先跑哪层的文件。

---

## 内容层完整性验收门禁

KaTeX 和残留命令检查只能证明格式基本可用，不能证明内容完整。交付前必须额外完成以下验收。

### 结构覆盖

- `source/chinese` 与 Markdown 的章节、子章节和显式 paragraph 覆盖一致。
- 公式组、图、表、算法、列表项、脚注和参考文献数量一致。
- 每个图都有对应 Markdown 图片引用，且链接到 `source/english/<paper>/` 目录中的真实图片资源；PDF 原图必须已在 `source/english/<paper>/` 同目录生成同名 PNG，Markdown 引用 PNG。
- 每个算法的步骤数量一致。
- 每张表的数据行、数据列和单元格内容均已保留。
- 每个表格块前后都有 Markdown 分割线，并且全文不存在连续重复的分割线。
- 图表编号全局连续，并与 label 映射一致。

### 逐节段落覆盖

为每个 section/subsection 生成内部审计表：

```markdown
| 章节 | 源文正文段落 | 已翻译段落 | 公式 | 图/表 | 算法步骤 | 未覆盖单元 |
|------|--------------|------------|------|-------|----------|------------|
| 3.2  | 5            | 5          | 5    | 0     | 7        | 无         |
```

Markdown 段落数量不要求机械地与源文一模一样，因为中文可能需要拆句；但每个 `source/chinese` 段落必须能明确映射到一个或多个 Markdown 段落。任何 `source/chinese` 段落映射不到 Markdown 时，验收失败。

### 压缩预警

出现以下信号时，暂停交付并逐句复核相关章节：

- 多个原文段落只对应一个短译文段落；
- 算法步骤数、列表项数或表格单元格数减少；
- 源文有完整的动机—方法—解释链，译文只剩方法结论；
- 源文中的 `however`、`because`、`therefore`、`crucially`、`in contrast` 等关系没有对应表达；
- 某节译文规模异常小于相邻、相似长度章节。

字符或词数比例只能用于触发复核，不能单独证明完整或不完整；中文通常比英文紧凑。

### 高风险章节人工回查

至少逐句回查以下部分：

- 方法章节及所有算法；
- 实验设置和训练协议；
- 消融实验的解释段落；
- Discussion、Limitations 和 Conclusion；
- 附录中的训练配置与实现细节。

### 完成条件

只有同时满足以下条件，才能向用户报告"Markdown 已完整生成"：

1. 覆盖清单没有未翻译单元。
2. 所有章节逐段完成，没有摘要式替代。
3. 公式、图、表、算法、列表、脚注、附录和参考文献全部处理。
4. 表格完整保留所有数据，算法完整保留所有步骤。
5. 所有图均已通过 Markdown 图片语法引用 `source/english/<paper>/` 中的图片资源，且链接路径存在；不得在 Markdown 中直接引用 PDF 图片，PDF 原图需先转换为同目录同名 PNG。
6. 所有表格块前后都有分割线，且没有连续重复的分割线。
7. 引用映射、KaTeX 兼容性和残留 LaTeX 命令检查通过。
8. 高风险章节人工回查未发现段落合并、信息删减或因果链丢失。
9. 数学分隔符 `$$` 完整，无被数字或其他字符串替代的损坏分隔符。
10. 无行首空格导致代码块渲染（数学块 `$$` 内部除外）。
11. 图表标题带编号（`图 N：` / `表 N：`），且与正文引用编号一致。
12. 所有 LaTeX 文本命令已转换（`\textlangle`、`\_`、`\,`、`\newline`、`\textsc`、`\underline`、`\cmidrule` 等）。
13. 论文一级标题（`\title`）已转换为 `#` 标题，摘要已有 `**摘要**` 标记。
14. 后处理验证脚本 `md_postcheck.py` 运行通过（无 ERROR）。

任一条件不满足时，报告当前进度和未完成章节，使用"部分 Markdown"而不是"完整 Markdown"。

---

### 保存位置

- Markdown 文件保存到 `release/<arXiv编号>-<技术简称>.md`。注意：该文件必须基于 `source/chinese/<paper>/` 已翻译源码生成；Markdown 图片链接必须直接指向 `../source/english/<paper>/...` 下的原文 PNG 资源。
- PDF 文件保存到 `release/<arXiv编号>-<技术简称>.pdf`（中文）与 `release/<arXiv编号>-<技术简称>-bilingual.pdf`（双语），与 Markdown 文件同名同目录，便于对照查阅。
