# final-week — 期末周复习 skill

> 一个可调用的 Claude Code skill，指导你从**开学**就启动期末复习，期末复习周按四步法逐科推进，并生成一张 AI 填骨架、你填内容的「复习路线图表」。

## 这是什么

把"期末周怎么复习"做成了一套可复用方法论 + 可调用 skill。它不替你复习，而是**告诉 Claude 怎么帮你复习**：先问什么、再做什么、表怎么生成、PDF 怎么出、踩什么坑。

核心一句话：**复习从开学启动，复习周按"知识清单 → 模拟题 → 难题"逐科推进，全程用一张路线图表调度。**

## 安装

把本仓库目录放到 Claude Code 的用户级 skills 路径下，重命名为 `final-week`：

```bash
# macOS / Linux
git clone <repo-url> ~/.claude/skills/final-week

# Windows (Git Bash)
git clone <repo-url> "$USERPROFILE/.claude/skills/final-week"
```

安装后在任意项目里即可触发，无需 `/final-week` 之外的配置。

## 怎么调用

用户级 skill，任意项目里输入：

```
/final-week
```

或直接说人话触发：

- 期末周 / 期末复习 / 复习计划 / 知识清单 / 考试复习
- "帮我排这学期的期末复习计划"
- final exam review / finals week

## 四步复习方法论

| 步骤 | 做什么 | 关键点 |
|---|---|---|
| ① 学要早 | 从开学就启动，锁定"考得早、难"的课 | 硬性起点，不是可选原则；时间不足的根因是学期中不动手 |
| ② 知识清单 | 材料+大纲+知识点全过，出完整清单 | **复用《methodology-template.md》**，出 大纲/讲解/讲解.pdf |
| ③ 模拟题 | 往年卷/模拟题限时过 | 错题回补清单（闭环），与清单交替 |
| ④ 难题 | 题库/压轴**多刷** | 限时，超时跳过/问人，查漏补缺 |

> ①是学期原则；②③④是复习周每科推进序列。

## 核心产出：复习路线图表

AI 生成骨架，你填科目与材料、自己细化到天。分两段：

**A 段 · 学期中（开学 → 期末复习前）** — 跨科总阶段

| 时间段 | 做什么 | 需要什么 |
|---|---|---|
| 开学头两周 | 摸清考试时间/占比/形式，锁定早考难的课 | 教学日历、大纲 |
| 学期中日常 | 跟进度、留笔记；早锁定的课提前推进 | 课件、教材 |
| 期末前 1–2 周 | 启动各科知识清单制作 | 大纲、材料、方法论模板 |

**B 段 · 期末复习周 · 单科模板**（每科复制一份，科序自排）

| 步骤 | 做什么 | 需要什么 |
|---|---|---|
| ① 知识清单 | 全过出清单（调板块模板） | 大纲、课件、方法论模板 |
| ② 题目 | 模拟题限时，错题回补 | 模拟题、往年卷 |
| ③ 难题 | 多刷限时，查漏补缺 | 题库、错题本 |

## 文件结构

```
final-week/
├── SKILL.md                          # skill 本体（方法论 + 触发词 + 流程）
├── README.md                         # 本文件
├── methodology-template.md     # 第②步知识清单必用（依赖）
├── LICENSE                           # MIT
└── templates/                        # PDF 生成模板（4 个，一次写好不重写）
    ├── build.sh                      # 一键编译，顶部改 TITLE + SRC 两行
    ├── header.tex                    # 全部 tex：4 色块 + booktabs + titlerule + 代码灰底
    ├── cover.tex                     # 封面页，改占位符文字
    └── boxes.lua                     # ::: essence/method/pitfall/example → 四色块
```

## PDF 模板用法（tex 一次写好，不重复）

每个新板块项目：

1. 拷贝 `templates/` 下 4 个文件到项目根目录。
2. 改 `build.sh` 顶部 `TITLE="..."`（页眉用）与 `SRC="讲解.md"`（源 markdown 文件名）。
3. 改 `cover.tex` 里的 `【...】` 文字。
4. `bash build.sh` → 出 `讲解.pdf`。

> tex 全在 `header.tex` 写一次，之后所有项目复用，永不重写。`build.sh` 自动把 `TITLE` 注入页眉。

### 四类彩色色块（md 写法）

框标题由模板自动加，md 里不用手写标签：

```
::: essence    → 本质视角（蓝）
::: method     → 方法（绿）
::: pitfall    → 易错点（橙）
::: example    → 例（灰）
```

四类对应方法论的"本质先行 / 方法选择 / 陷阱 / 例题"。

## 依赖

- **`methodology-template.md`** — 第②步知识清单必须调用它（填占位符 → 大纲 → 讲解 → PDF）。无则降级为自建 markdown 清单。
- **`templates/`** — PDF 生成必用。无则降级为纯 md 不出 PDF。
- 工具链：pandoc ≥ 2.12 + xelatex（TeX Live 2025）+ 中文字体 SimSun/SimHei。

## 与板块讲解模板的关系

`final-week` 是**调度中枢**（排计划、四步法、路线图表）；`methodology-template.md` 是**单科知识清单的执行手册**。第②步把每科信息填进板块模板占位符，走其流程产出该科讲解资料。

## License

MIT，见 [LICENSE](LICENSE)。
