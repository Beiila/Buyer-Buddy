# 10　设计你自己的 tool（设计模式第 4-5 步：搭、验）

> 规范要点改写自 agentskills/agentskills 的 Agent Skills 规范；写法与自测清单改写自 win4r/skill-creator、VoltAgent/awesome-agent-skills 与 obra/superpowers 的 writing-skills、verification-before-completion。

## 1　一个 skill 长什么样

```
my-tool/                 文件夹名 = SKILL.md 里的 name
├── SKILL.md             必需：元数据 + 给 AI 的指令
├── README.md            给人看的说明
├── references/          参考文档，用到才读
├── scripts/             可运行脚本，自带 --self-test
├── assets/              模板、样例
└── tests/run_all.py     一键验收
```

## 2　SKILL.md 规范要点

| 项 | 要求 |
|---|---|
| `name` | 必填，1-64 字符，只能小写字母、数字、连字符，不能以连字符开头结尾，不能连续两个连字符，必须与文件夹名一致 |
| `description` | 必填，1-1024 字符，写清「做什么」和「什么时候用」，把使用者会说的词写进去 |
| `license` | 可选，许可证名或文件名 |
| `compatibility` | 可选，环境要求（如需 Python、需联网） |
| `metadata` | 可选，键值对（版本、作者、语言） |
| 正文 | 先写什么时候用、怎么开场；再写路由表；再写输出格式；最后写边界。长内容放 references，正文只放路由 |

**渐进加载**：AI 先只读 description 决定要不要用这个 skill，再读 SKILL.md 正文，用到哪份 references 才读哪份。所以 description 决定它会不会被触发，正文决定它怎么做。

## 3　搭：用 `scripts/scaffold_tool.py`

把第 1-3 步的需求单填好后，运行：

```
python scripts/scaffold_tool.py --name my-funnel-review \
    --title 活动复盘助手 \
    --purpose "把后台导出的漏斗数据对比基准，找最弱一环并给三条动作" \
    --input "后台导出的 6 列漏斗 CSV" --output "一张复盘表 + 一句结论 + 三条动作" \
    --audience 品类负责人 --triggers 活动复盘 漏斗 支付率 \
    --out ./我的skills
```

也可以把需求单保存为 JSON 后 `--spec 需求单.json`。生成的文件夹已包含：合规的 SKILL.md、README.md、一份填好的需求文档、一个带 `--self-test` 的脚本模板、一个 `tests/run_all.py`。

生成后告诉使用者三件事：文件夹在哪、先改哪个文件（SKILL.md 的路由表）、怎么跑验收。

## 4　验：三条自测

| 自测 | 怎么做 | 通过标准 |
|---|---|---|
| 输入乱填会不会报错 | 空值、负数、超大数、中文逗号各试一次 | 有提示，不崩，不给错误结论 |
| 输出能不能直接贴进周报 | 把输出原样粘到使用者的周报里 | 不用改格式就能用 |
| 换一个品类还能不能用 | 换一组别的品类数据 | 阈值 / 基准是参数，不是写死的 |

跑 `python tests/run_all.py`，全部 PASS 才算完成。**没跑过验收，不说「做好了」。**

## 5　迭代说明怎么写

```
这版做到了：___
下一步改三处：
1. ___（为什么）
2. ___
3. ___
怎么验：跑 tests/run_all.py + 上面三条自测
```

## 6　从重复工作到 tool

SKILL.md §0 第 3 条触发时（同类表格或报告超过 3 次，使用者说要做），直接从本文 §3 开始：需求单里「每周反复做的事」就是那个重复任务，输入输出按已经做过的几次填，第一版只复现已做过的输出。做完 `records.py repeat mark <任务类型> 已建`。

## 7　常见错误

- `name` 用了大写或下划线，AI 不认。
- description 只写「帮忙做复盘」，没有触发词，AI 不会调用。
- 把所有内容塞进 SKILL.md，AI 每次都读几千字；该放 references。
- 脚本阈值写死，换品类就错。
- 没有 `--self-test`，改一次坏一次没人知道。
