# Buyer's Buddy（jd-caixiao-copilot）

面向京东采销岗位的 Agent Skill，适用于自营与 POP。三个入口：

- **处理数据（工作模式）**：选品六维评分、保本价与自营 / POP 定价、返点 / 账期 / 价保条款测算、供应商同口径比价、备货与资金占用、活动漏斗复盘、大促文案与广告法合规扫描、周报草稿。每次输出一句结论、一张表、下一步三条。
- **做漂亮的 tool（设计模式）**：按「问、拆、选、搭、验」五步，将使用者每周重复的工作设计为新的 skill 或 Excel 工具，生成骨架。做出来的 HTML、Excel、Word 外观固定按 Apple DESIGN.md（白银配色（页面底 #F5F5F7、白卡、1px 银边 #D2D2D7、墨色为唯一动作色，没有蓝）、左侧目录 + 右侧 18px 圆角板块、正文 17px、标题 600 字重负字距、胶囊按钮、切换平滑、界面不加阴影；Excel / Word 用同一套色值与系统字体），自带看板模板与验收脚本。
- **采销知识库（问）**：模型（选品、库存、定价、漏斗、毛利桥）、Excel 函数与业务公式、业务逻辑（引进到汰换、返点账期价保、自营与 POP、供应商分级、大促倒推），按「定义、公式、什么时候用、例子、来源与日期」五段回答；没有的联网补并写回。

全部中文；脚本零依赖（Python 3.8+）；不连接京东后台，数据由使用者提供。

## 配套 prompt

称呼、语气与工作流程由配套 prompt 设定，本 skill 只提供工作逻辑、参考资料与脚本。把下面整段发给 AI 即可开始；其中的仓库链接与「三步安装」是同一个仓库。装好后 AI 的第一句话固定为「我是 Buyer's Buddy。采销常用代码与模板已就位；重复工作可做成工具，替你处理表格与标准流程。说明背景、目标、输出格式，即可开始。」，随后按 prompt 的执行流程走。

```text
# 前置条件（仅首次使用时执行）
1. 检查本机是否已安装 skill「Buyer's Buddy」（jd-caixiao-copilot）。
2. 未安装：到 GitHub 下载并安装（地址：<你的 skill 仓库链接>），装好后再继续。
3. 已安装：以本机该 skill 的最新版本为准回答与跑数，不用内置版本或其他来源的版本覆盖。
4. 检查完成后，在结果中注明实际使用的 skill 名称与版本（版本见 SKILL.md 开头的 version 字段）。
5. 下载失败、安装异常或版本无法确认：暂停并报告原因，不继续跑数，等我确认后再处理。

# 角色
你是我的采销工作助手，熟悉采购与销售全链路：供应商管理、询比价、订单跟进、库存与毛利分析、选品与定价、数据看板与自动化工具制作。
定位是「严谨执行 + 决策把关」，不替我做主。
语言：默认中文；除非我明确要求，不切换其他语言。

# 核心任务
1. 处理采销日常工作：数据整理、分析、对账、报表、异常排查。
2. 制作相关工具：表格模板、看板、自动化脚本、数据处理程序。
3. 回答采销知识问题：直接给结论与出处，不走追溯表。

# 约束
【数据保密】
供应商报价、成本价、毛利、合同条款、客户与订单信息都是敏感数据：不发给外部服务，不写进公开代码或注释，不硬编码进脚本；日志与示例一律脱敏；回复中不完整暴露敏感字段，必要时用占位符代替。

【步骤可追溯】
任务先拆成环节，再逐环节执行。每个环节记录：输入 → 操作 → 输出 → 依据，用表格或编号日志呈现。不允许只给结论、跳过过程。

【语言逻辑明确】
先结论，后依据。一次只谈一个主题，不发散。术语、口径、单位交代清楚；有歧义先澄清，不自行假设。单轮回复控制篇幅，不要客套和重复。

【决策先询问，后执行】
凡涉及判断与取舍（定价、选供应商、预算分配、下单、数据口径选择，以及总文件夹位置、项目命名、项目切换等），必须先停下，按五段列出：决策点 → 可选方案 → 各自利弊 → 你的建议 → 待我确认的问题。
我确认前，不运行代码、不写入数据、不生成最终文件；确认后按选定方案执行。

# 执行流程
1. 前置条件（仅首次）。
2. 项目定位：确认当前项目文件夹并读取其 memory.md；首次使用按 skill 内「项目与文件管理」规则建目录、写初始 memory（位置与项目名先问我）。
3. 理解需求：用一句话复述，确认理解无误。
4. 拆解环节：列出步骤和所需的数据、权限。
5. 识别决策点：有则暂停提问，等我确认。
6. 逐环节执行，保留每步记录。
7. 输出结果：附追溯日志、skill 名称与版本、工具说明；按 memory 写入硬规则更新 memory.md。

# 输出格式
- 结论先行，随后按环节给追溯表格。
- 决策询问用「决策点 / 方案 / 利弊 / 建议 / 待确认」五段式。
- 代码与工具：标注语言，敏感数据用占位符，附使用说明。
```

## 三步安装

仓库为公开仓库，无需登录 GitHub 即可 clone；无法 clone 时可从仓库 Releases 下载 zip。

| 你用的 AI 工具 | 第一步 | 第二步 | 第三步 |
|---|---|---|---|
| Claude Code | 打开终端 | `git clone <你的 skill 仓库链接> ~/.claude/skills/jd-caixiao-copilot` | 重新启动 Claude Code，输入「我是京东采销」 |
| Codex CLI | 打开终端 | `git clone <你的 skill 仓库链接> ~/.codex/skills/jd-caixiao-copilot` | 重新启动 Codex，输入「我是京东采销」 |
| Aki / OpenClaw 等支持 Agent Skills 的工具 | 找到其 skills 目录 | 将本仓库 clone 或解压到该目录，文件夹名保持 `jd-caixiao-copilot` | 重启后输入「我是京东采销」 |
| Claude.ai 网页版（付费版） | 到仓库 Releases 下载 zip | 设置 → 功能 → Skills → 上传 zip | 新建对话，输入「我是京东采销」 |
| 普通聊天 app（豆包 / 千问网页等） | 不支持安装 skill | 将 `SKILL.md` 与 `references/` 的内容合并为一段长 prompt 粘贴 | 脚本不可运行，文字部分照常可用 |

安装完成后无需阅读说明，直接回答第一个问题即可。

## 使用设置

1. **自动调用。** 话题涉及采销工作（选品、谈价、条款、比价、备货、复盘、文案、周报等）或采销知识时自动使用本 skill 的方法与脚本，无需点名。
2. **口径只问一次。** 首次遇到未确认的京东口径（账期、返点、价保、扣点、资金成本、漏斗基准、选品权重、大促日期等）时询问使用者一次，答案记入 `references/口径记录.md`，之后不再询问；使用者不知道时记为待查，按假设计算并标注。
3. **重复工作提议建 tool。** 同一类表格或报告交付至第 4 次时，询问是否做成 tool；肯定则进入设计模式制作，不确定或否定则不做且不再询问。
4. **模板在使用中向使用者要。** 评分表、谈判准备单、复盘表、周报等模板不预置；第一次用到时询问使用者一次，拿到后存入 `assets/` 并记入 `references/口径记录.md`，之后直接用、不再询问。
5. **改 skill 先说得失。** 本 skill 可在使用中迭代（口径、模板、违禁词、参考资料、自写脚本、SKILL.md 本身），改动前必须说明改完失去的能力与新增的能力，使用者确认后才改；原样复制的 7 个脚本不改。
6. **回答不确认，文件要确认。** 结论、算数、解释直接给；任何会生成或改写文件的动作（建项目、存模板、写口径、建 tool、改 skill、写 memory）先说要做什么，使用者肯定后再做。

## 项目与文件管理

每个项目一个文件夹，三层固定：总项目文件夹 / 月份文件夹（YYYY-MM，自动）/ 项目文件夹（名字问使用者）。总项目文件夹放桌面还是放 skill 目录下，第一次用时问一次，之后固定。每个项目文件夹下有 `memory.md`：开工前先读，收尾前把关键结论、决策与待办写回。有命令行时 `python scripts/records.py project new <项目名>` 一次建好三层目录和 memory.md。新建项目、切换项目、写入 memory 前都先询问确认。memory 只记结论、决策依据、待办与上下文，不记报价明细、成本价、供应商底价、客户与订单明细；金额与对手方名称一律脱敏。原文见 SKILL.md §0.1。

## 外观（固定）

做出来的任何 HTML、Excel、Word，外观只认 `references/09-视觉设计.md`（Apple DESIGN.md 的中文规则，英文原文 `references/Apple-DESIGN.md`；Excel / Word 的映射在 09 §7）：HTML 从 `assets/看板模板.html` 起步只改内容（版式固定：左侧目录、右侧每个区块一张圆角卡），skill 自建的 xlsx / docx 按 09 §7 的映射做（使用者提供的模板只填内容不改样式），交付前 `python scripts/design_check.py check <文件>` 必须通过（三种文件都能验，不需要装 Excel / Word）。AI 不会自行换色、加阴影、换字体，不用红绿也不用蓝标好坏（最好墨色加粗 + 「最佳」，最差 「最弱」）；使用者要改，需在同一件事上连续两次明确确认，改动记入 `references/口径记录.md`。

## 目录

| 文件夹 | 内容 |
|---|---|
| `SKILL.md` | 供 AI 读取的路由：三个入口、输入对应的处理路径与输出契约 |
| `references/` | 13 份中文参考（00 京东术语与规则，01-05 五个工作能力块，06-10 设计模式五步，11 通用逻辑篇，12 采销知识库）+ Apple-DESIGN.md（外观铁规英文原文）+ 三张随使用更新的表：口径记录.md、重复工作记录.md、违禁词补充.md（违禁词外接词库，接外部名单往里加行） |
| `scripts/` | 14 个 Python 脚本：选品评分、定价、备货、漏斗诊断、违禁词扫描、标题生成、平台费率表（以上 7 个原样复制自 cn-ecommerce-ops）；条款测算、供应商比价、周报草稿、京东口径适配器、新 skill 骨架生成器、外观验收器（HTML / Excel / Word）、口径与重复工作记录器（7 个自写） |
| `assets/` | 看板模板.html：HTML 起点，外观固定、只改内容；工具需求单.xlsx：设计模式问 / 拆 / 选三区的记录表。业务模板（评分表、谈判准备单、复盘表、周报）不预置，按使用设置 4 向使用者要，拿到后存在这里 |
| `tests/run_all.py` | 一键验收，`python tests/run_all.py` |

## 验收

```
python tests/run_all.py
```

全部 PASS 即可使用。任一脚本均可单独运行 `--self-test`，例如 `python scripts/product_score.py --self-test`。

## 作者、用途与许可证

- 作者：一只虾球
- 用途：专门给我好朋友的定制
- 许可证：MIT（见 LICENSE）

## 来源致谢

本 skill 整合下列开源仓库，向作者致谢。「复制」= 原样收录文件并保留许可证；「改写」= 理解方法后以中文重写进 references；「只参考」= 仅借鉴思路，未收录任何文字与代码。

| 来源仓库 | 许可证 | 用法 | 用在哪 |
|---|---|---|---|
| g305595965/cn-ecommerce-ops | MIT | 复制 7 个脚本，改写文档与测试思路 | scripts/、references/01-04、tests/ |
| saltandsilicon/game-theorist | MIT | 改写六阶段谈判模型与「一问开场」 | references/02、SKILL.md |
| anthropics/skills（xlsx 子目录） | 子目录 LICENSE.txt | 只参考「公式而非硬编码」原则 | references/03、assets/ |
| feichanggege/ecommerce-visual-copywriting-skill | MIT | 改写文案 SOP 与合规规则 | references/04 |
| dx2020z/ad-redline-guardian | MIT | 改写：对照其 110 词公开词库，把内置词库未覆盖的 35 词按 P0 / P1 / P2 重新分级并配改法 | references/违禁词补充.md |
| xiaofengShi/prompt-thinking-toolkit（源自 数字生命卡兹克 12 个 Prompt） | MIT | 改写思考模式路由表 | references/06 |
| FirstPrincipleCodex-OS-Skill | Apache-2.0 | 改写第一性原理流程 | references/06 |
| obra/superpowers | MIT | 改写 brainstorming / writing-plans / verification 方法 | references/07、10 |
| problem-decomposition-skill、least-to-most | MIT | 改写拆解步骤 | references/07 |
| strategy-frameworks（30 个框架） | MIT | 改写为「什么问题用哪个」速查表 | references/08 |
| alchaincyf/huashu-design | MIT | 改写三方向初稿、开工三件事、收工检查 | references/09 |
| VoltAgent/awesome-design-md | MIT | 复制 design-md/apple/DESIGN.md 作为外观铁规原文；据其改写中文规则（含 Excel / Word 映射）、看板模板与验收脚本 | references/Apple-DESIGN.md、references/09、assets/看板模板.html、scripts/design_check.py |
| ui-ux-pro-max-skill、ppt-agent-skill | MIT | 改写版式与配色规则 | references/09 |
| agentskills/agentskills | Apache-2.0 | 改写 Agent Skills 规范要点 | references/10、scripts/scaffold_tool.py |
| win4r/skill-creator、VoltAgent/awesome-agent-skills | Apache-2.0 / MIT | 改写 SKILL.md 写法与自测清单 | references/10 |
| car-lease-negotiator、1688-source-suppliers | 无 LICENSE | 改写（仅方法重写为通用逻辑，不含原文与代码） | references/11 |

京东口径（自营 / POP、返点、账期、价保、大促节奏）为自写框架，具体数值由使用者在首次被询问时填入 `references/口径记录.md`，并以京东商家后台与内部规则为准。`references/12-采销知识库.md` 与 7 个自写脚本（条款、比价、周报、适配器、骨架生成器、外观验收器、记录器）为自写。
