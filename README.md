# final-week — 单科期末高分复习讲义与题目分析 PDF 生成 skill

面向单门课程的期末高分目标，基于课程复习材料（复习课总结、历年真题、作业小测、教材、日常课件、指定参考题与前人笔记），先做材料预审并在聊天框与用户做一次简短需求确认，再按真实内容体量分批撰写平实无 AI 味的“知识讲解”与独立“题目与常见坑点专项分析”，最后通过锁定的 `Pandoc + XeLaTeX` 学术模板编译并通过日志 + 150 DPI 看图双层检查，输出干净统一的复习 PDF。

## 安装

将本仓库克隆到你所用 Agent 工具的 skills 目录下，命名为 `final-week`：

```bash
# Claude Code (macOS / Linux)
git clone https://github.com/smallpinksquare/final-week-skill.git ~/.claude/skills/final-week

# Codex / Gemini 等工具（按实际 skills 目录替换目标路径）
git clone https://github.com/smallpinksquare/final-week-skill.git ~/.codex/skills/final-week

# Windows (Git Bash)
git clone https://github.com/smallpinksquare/final-week-skill.git "$USERPROFILE/.claude/skills/final-week"
```

## 触发与使用方式

在对话中直接给出目标科目的资料文件夹路径即可（可顺带补充老师口头划的重点、参考题源或自己最困惑的章节）：

- “用 `final-week` 帮我做一下这个文件夹里的计组期末复习讲义，老师说大题可以参考 408”
- “帮我整理这门课的期末复习讲义和真题坑点分析 PDF”

全程无需手动填写任何 `.md` 计划表。AI 会先只读扫完材料，在动笔前用十几行平实的文字与你确认主线和重点安排，确认后分批生成并交付最终 PDF。

## 科目目录下的输出结构（零垃圾文件）

原始课程文件夹内的所有子目录与资料保持严格只读（不移动、不改名、不复制），仅在科目目录下新建 `期末复习讲义/`：

```text
<科目文件夹>/
├── <原有的课件/作业/真题等子文件夹>   # 严格只读，原样不动
└── 期末复习讲义/
    ├── 复习讲义-【科目】.pdf         # 最终交付阅读的成品 PDF（超厚拆册时为知识讲义 + 题目分析 2 本 PDF）
    └── src/                         # 留供后续修改要求、补充新卷子重编 PDF 复用的内部底稿
        ├── plan.md                  # 材料映射、考情重点、定制要求、分批进度与修订记录
        ├── metadata.json            # 封面与页眉的 5 个文字字段
        ├── lecture.md               # 讲义正文底稿（拆册时另含 problems.md）
        └── figures/                 # 按需创建：仅当正文引用了课件/真题配图时才存在
```

所有提取缓存、LaTeX 编译中间文件与 `pdftoppm` 质检预览图均在系统 `/tmp/final-week-*` 中处理并在交付前清理。

## 技能内部文件结构

```text
final-week/
├── SKILL.md                         # 主入口：五步主流程、文件夹白名单禁令、PDF 九条强制规范与十项看图清单
├── README.md                        # 说明文档
├── LICENSE                          # MIT
├── references/
│   ├── material-and-intake.md       # 9 类材料三层分级、复习总结主线、劣质 PPT 降级、三步需求确认与 plan.md 规范
│   ├── lecture-and-style.md         # 知识讲解结构、按章分批写作防 40 页压缩/注水、平实去 AI 味文风、迭代答疑规范
│   └── problem-analysis.md          # 独立“题目与常见坑点专项分析”写法（题型映射表 + 四步拆解 + 变式避坑）
└── templates/
    ├── build.py                     # Python 3 标准库跨平台统一构建、两阶段字体探测、日志硬检与 150 DPI 抽样渲染程序
    ├── build.sh                     # macOS / Linux 兼容调用包装脚本
    ├── master.tex                   # 固定主控模板（封面 / 目录罗马页码 / 正文阿拉伯页码三区隔离）
    ├── header.tex                   # 固定白底深蓝学术讲义全部视觉参数（A4 版心、11 项配色、6 类提示框、折行代码框）
    ├── cover.tex                    # 单页白底居中封面模板
    └── boxes.lua                    # Pandoc 过滤器（1~3 级标题与 6 类提示框校验、固定列宽三线长表、纯文本代码块）
```

## 运行环境依赖

- Python 3.10+（仅使用标准库）
- Pandoc 3.0+（支持 `+lua`）
- TeX Live / MacTeX / MiKTeX（含 `xelatex`、`latexmk` 及 `ctex`、`xeCJK`、`unicode-math`、`tcolorbox`、`booktabs`、`longtable`、`fvextra` 等常用宏包）
- Poppler `pdftoppm`（用于渲染 150 DPI 页面图片完成视觉检查）

## License

MIT，见 [LICENSE](LICENSE)。
