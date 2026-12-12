#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
新 skill 骨架生成器 —— 设计模式第 4 步「搭」。

把「工具需求单」里的答案变成一个符合 Agent Skills 规范的新 skill 文件夹：
  <out>/<name>/
  ├── SKILL.md              frontmatter（name / description / metadata）+ 路由表 + 输出格式
  ├── README.md             人话版说明
  ├── references/00-需求单.md   第 1-3 步的答案，原样留档
  ├── scripts/calc_template.py  带 --self-test 的脚本模板，照着改
  ├── scripts/design_check.py   外观验收器 HTML / Excel / Word（原样带走，Apple DESIGN.md 铁规）
  ├── assets/说明.md            放模板的地方
  ├── assets/看板模板.html       HTML 起点（左侧目录 + 右侧圆角板块）：只改目录文字与 <main> 内容，不改 <style>
  └── tests/run_all.py          一键验收（脚本自检 + 外观验收 + 结构校验）

外观铁规：新 skill 做出的任何 HTML 都从 assets/看板模板.html 起步，自建的 xlsx / docx 按母 skill references/09-视觉设计.md §7 的映射；
  交付前 python scripts/design_check.py check <文件>（.html / .xlsx / .docx）必须通过（规则见母 skill references/09-视觉设计.md）。

用法:
  python scaffold_tool.py --name my-funnel-review --title 活动复盘助手 \\
      --purpose "把后台导出的漏斗数据对比基准，找最弱一环并给三条动作" \\
      --input "后台导出的 6 列漏斗 CSV" --output "一张复盘表 + 一句结论 + 三条动作" \\
      --audience 品类负责人 --triggers 活动复盘 漏斗 支付率 --out ./我的skills
  python scaffold_tool.py --spec 需求单.json --out ./我的skills
  python scaffold_tool.py --self-test

--spec 的 JSON 字段与命令行参数同名（name, title, purpose, input, output, audience,
triggers, steps, reuse, author）；命令行参数覆盖 JSON。
退出码 0 成功，2 参数不合规，1 其他错误。
"""
from __future__ import annotations
import argparse, json, os, re, shutil, subprocess, sys, tempfile

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import design_check  # noqa: E402  同目录的外观验收器：提供 TEMPLATE_HTML，并随骨架一起复制

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
FIELDS = ["name", "title", "purpose", "input", "output", "audience", "triggers", "steps", "reuse", "author"]
LIST_FIELDS = ("triggers", "steps", "reuse")


# ---------------------------------------------------------------- 校验
def validate_name(name: str) -> str | None:
    """返回错误信息；合规返回 None。规则来自 Agent Skills 规范。"""
    if not name: return "name 不能为空"
    if len(name) > 64: return "name 不能超过 64 个字符"
    return None if NAME_RE.match(name) else "name 只能用小写字母、数字和连字符，不能以连字符开头或结尾，不能连续两个连字符"


def validate_spec(spec: dict) -> list[str]:
    errs = [e for e in [validate_name(spec.get("name", ""))] if e]
    return errs + [f"{k} 不能为空" for k in ("title", "purpose", "input", "output") if not str(spec.get(k, "")).strip()]


def build_description(spec: dict) -> str:
    trig = spec.get("triggers") or []
    desc = (f"{spec['title']}：{spec['purpose']}。输入：{spec['input']}。输出：{spec['output']}。"
            + (f"当使用者提到 {'、'.join(trig)} 时使用。" if trig else ""))
    return desc if len(desc) <= 1024 else desc[:1021] + "…"


def fmt(v) -> str:
    if v is None or v == "" or v == []: return "（空）"
    return "、".join(str(x) for x in v) if isinstance(v, list) else str(v).replace("|", "／").replace("\n", " ")


# ---------------------------------------------------------------- 文件内容
LOOK = ("做出来的任何 HTML 页面从 `assets/看板模板.html` 起步（左侧目录 + 右侧圆角板块），只改 `<aside>` 目录文字与 `<main>` 里的内容，不改 `<style>`；"
        "Excel / Word 用同一套色值与系统字体（微软雅黑；Excel 表头 #f5f5f7 底墨色加粗，Word 正文 12.5pt、标题墨色加粗，不走 Office 主题色）。"
        "交付前每个文件 `python scripts/design_check.py check <文件>`（.html / .xlsx / .docx）必须通过。"
        "配色、字体字号、圆角、投影按 Apple DESIGN.md 的白银配色（墨色 #1d1d1f 是唯一动作色、银边 #d2d2d7、白与 #f5f5f7 画布交替、没有蓝、正文 17px、标题 600 字重负字距、胶囊按钮、界面不加阴影、不加渐变；"
        "好坏不用红绿也不用蓝，最佳行加粗 + 墨色实心「最佳」、最弱行描边「最弱」）。AI 不自行改样式；使用者要改，需在同一件事上连续两次明确确认。")


def skill_md(spec: dict) -> str:
    steps = spec.get("steps") or ["读取输入", "按规则判断", "按格式输出"]
    step_rows = "\n".join(f"| {i} | {s} | 待填 | 待填 |" for i, s in enumerate(steps, 1))
    reuse_block = "\n".join(f"- {r}" for r in spec.get("reuse") or []) or "- 待填"
    return f"""---
name: {spec['name']}
description: {build_description(spec)}
metadata:
  version: "0.1.0"
  language: zh-CN
  author: "{spec.get('author') or '待填'}"
---

# {spec['title']}

## 什么时候用

{spec['purpose']}。使用者给出「{spec['input']}」时启用；产出「{spec['output']}」，给{spec['audience'] or '使用者'}看。

## 开场

先确认两件事再动手：数据口径（时间窗、是否含退款等）和要回答的那一个问题。一次只问一个。

## 步骤

| 步 | 做什么 | 用哪个脚本 / 模板 | 读哪份参考 |
|---|---|---|---|
{step_rows}

## 输出格式

```
结论：一句话，带数字。
表：{spec['output']}。
下一步：
1. …
2. …
3. …
```

## 可复用的现成模块

{reuse_block}

## 外观（固定）

{LOOK}

## 边界

- 基准、阈值都是参数，换品类前先核对。
- 不连后台，数据由使用者粘贴。
- 外观固定（见上节），HTML / Excel / Word 全部在内。
- 需求原文见 `references/00-需求单.md`。
"""


def readme_md(spec: dict) -> str:
    return f"""# {spec['title']}（{spec['name']}）

{spec['purpose']}。

- 输入：{spec['input']}
- 输出：{spec['output']}
- 给谁看：{spec['audience'] or '使用者'}

## 怎么用

1. 把本文件夹放进你 AI 工具的 skills 目录，文件夹名保持 `{spec['name']}`。
2. 对 AI 说出触发词之一：{'、'.join(spec.get('triggers') or ['（待填）'])}。
3. 按它的问题给数据。

## 怎么验

```
python tests/run_all.py
```

三条自测：输入乱填会不会报错；输出能不能直接贴进周报；换一个品类还能不能用。
做出的每个文件（.html / .xlsx / .docx）再跑 `python scripts/design_check.py check <文件>`：外观按 Apple DESIGN.md 固定，不通过不交付。

## 作者

{spec.get('author') or '待填'}
"""


def spec_md(spec: dict) -> str:
    rows = "\n".join(f"| {k} | {fmt(spec.get(k))} |" for k in FIELDS)
    return f"# 00　需求单\n\n设计模式第 1-3 步的答案，原样留档。改需求时先改这里，再改 SKILL.md。\n\n| 项 | 内容 |\n|---|---|\n{rows}\n"


CALC_TEMPLATE = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
脚本模板 —— 把「能算的」那部分放这里。照着改：
  1. 在 ARGS 里声明输入参数（都给默认值与中文说明）
  2. 在 compute() 里写规则，阈值全部放 THRESHOLDS，不写死在逻辑里
  3. 在 self_test() 里至少放三组用例：正常值、边界值、乱填值

用法:
  python calc_template.py --value 80
  python calc_template.py --value 80 --json
  python calc_template.py --self-test
"""
from __future__ import annotations
import argparse, json, sys

sys.stdout.reconfigure(encoding="utf-8")
THRESHOLDS = {"good": 75.0, "ok": 60.0}
ARGS = [("--value", float, None, "示例输入，0-100")]


def compute(value: float) -> dict:
    if value is None:
        raise ValueError("缺少输入 --value")
    if not (0 <= value <= 100):
        raise ValueError("--value 必须在 0 到 100 之间")
    verdict = "优" if value >= THRESHOLDS["good"] else "可" if value >= THRESHOLDS["ok"] else "弃"
    return {"输入": value, "结论": verdict, "阈值": THRESHOLDS}


def self_test() -> int:
    fails = 0
    for v, want in [(80, "优"), (65, "可"), (10, "弃"), (75, "优"), (60, "可")]:
        got = compute(v)["结论"]
        fails += got != want
        print(f"  [{'PASS' if got == want else 'FAIL'}] value={v} -> {got} (期望 {want})")
    for bad in (-1, 101, None):
        try:
            compute(bad); fails += 1; print(f"  [FAIL] 乱填值 {bad!r} 未报错")
        except ValueError:
            print(f"  [PASS] 乱填值 {bad!r} 正确报错")
    print("全部通过" if fails == 0 else f"{fails} 项失败")
    return 0 if fails == 0 else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for flag, typ, default, help_ in ARGS:
        p.add_argument(flag, type=typ, default=default, help=help_)
    p.add_argument("--json", action="store_true", help="以 JSON 输出")
    p.add_argument("--self-test", action="store_true", help="运行内置自检")
    a = p.parse_args(argv)
    if a.self_test:
        return self_test()
    try:
        r = compute(a.value)
    except ValueError as e:
        print(f"输入有误：{e}")
        return 2
    print(json.dumps(r, ensure_ascii=False, indent=2) if a.json
          else f"结论：{r['结论']}（输入 {r['输入']}，阈值 优≥{THRESHOLDS['good']} 可≥{THRESHOLDS['ok']}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''

TESTS_TEMPLATE = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键验收：L1 跑 scripts/ 里每个脚本的 --self-test；L2 每个 HTML 过外观验收；L3 校验结构与 SKILL.md 元数据。
用法: python tests/run_all.py   退出码 0 = 全部通过
"""
from __future__ import annotations
import os, re, subprocess, sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
results = []


def record(name, ok, msg=""):
    results.append(ok)
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {msg}" if msg else ""))


def run(args, cwd=SCRIPTS):
    p = subprocess.run([sys.executable] + args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def listdir(d, exts):
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.lower().endswith(exts)] if os.path.isdir(d) else []


def layer1():
    print("\\n[L1] 脚本自检")
    files = listdir(SCRIPTS, ".py")
    if not files:
        record("scripts/ 至少一个脚本", False)
    for f in files:
        code, out = run([os.path.basename(f), "--self-test"])
        record(f"{os.path.basename(f)} 自检", code == 0 and "全部通过" in out)


def layer2():
    print("\\n[L2] 外观（Apple DESIGN.md 铁规：html / xlsx / docx）")
    checker = os.path.join(SCRIPTS, "design_check.py")
    if not os.path.exists(checker):
        return record("scripts/design_check.py 存在", False)
    exts = (".html", ".htm", ".xlsx", ".xlsm", ".docx")
    for path in listdir(os.path.join(ROOT, "assets"), exts) + listdir(ROOT, exts):
        code, out = run([checker, "check", path], cwd=ROOT)
        fails = [l.strip() for l in out.splitlines() if "[FAIL]" in l]
        record(f"{os.path.basename(path)} 外观验收", code == 0, fails[0] if fails else "")


def layer3():
    print("\\n[L3] 结构校验")
    for rel in ("SKILL.md", "README.md", "references", "scripts", "assets", "tests"):
        record(f"存在 {rel}", os.path.exists(os.path.join(ROOT, rel)))
    skill = os.path.join(ROOT, "SKILL.md")
    if not os.path.exists(skill):
        return
    text = open(skill, encoding="utf-8").read()
    m = re.match(r"^---\\n(.*?)\\n---\\n", text, re.S)
    record("SKILL.md 有 frontmatter", bool(m))
    if not m:
        return
    name, desc = [(x.group(1).strip() if x else "") for x in (re.search(rf"^{k}:\\s*(.+)$", m.group(1), re.M) for k in ("name", "description"))]
    record("name 合规", bool(name) and len(name) <= 64 and bool(NAME_RE.match(name)), name)
    record("name 与文件夹名一致", name == os.path.basename(ROOT), f"{name} vs {os.path.basename(ROOT)}")
    record("description 1-1024 字", 0 < len(desc) <= 1024, f"{len(desc)} 字")
    for ref in set(re.findall(r"`((?:references|scripts|assets)/[^`]+)`", text)):
        record(f"引用存在 {ref}", os.path.exists(os.path.join(ROOT, ref)))


def main():
    layer1(); layer2(); layer3()
    print(f"\\n{sum(results)}/{len(results)} 通过")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
'''

ASSETS_NOTE = """# assets

放这个工具要用的模板（xlsx / docx / 示例数据）。规则：

1. 能用公式的不手填数字。
2. 阈值、基准放在表的显眼位置，标注来源与日期。
3. 文件名用中文、说清用途，一个用途一个文件。
4. HTML 一律从 看板模板.html 复制起步，只改内容不改样式；自建的 xlsx / docx 按母 skill references/09-视觉设计.md §7 的映射（微软雅黑、表头 #f5f5f7、不走主题色）；使用者给的模板只填内容不改样式；交付前每个文件 `python scripts/design_check.py check <文件>`。
"""


# ---------------------------------------------------------------- 生成
def scaffold(spec: dict, out_dir: str, force: bool = False) -> str:
    errs = validate_spec(spec)
    if errs: raise ValueError("；".join(errs))
    target = os.path.join(out_dir, spec["name"])
    if os.path.exists(target):
        if not force: raise FileExistsError(f"已存在：{target}（加 --force 覆盖）")
        shutil.rmtree(target)
    for sub in ("references", "scripts", "assets", "tests"): os.makedirs(os.path.join(target, sub), exist_ok=True)
    files = {"SKILL.md": skill_md(spec), "README.md": readme_md(spec), "references/00-需求单.md": spec_md(spec),
             "scripts/calc_template.py": CALC_TEMPLATE, "assets/说明.md": ASSETS_NOTE,
             "assets/看板模板.html": design_check.TEMPLATE_HTML, "tests/run_all.py": TESTS_TEMPLATE}
    for rel, content in files.items():
        with open(os.path.join(target, *rel.split("/")), "w", encoding="utf-8", newline="\n") as fh: fh.write(content)
    shutil.copyfile(os.path.join(HERE, "design_check.py"), os.path.join(target, "scripts", "design_check.py"))
    return target


def load_spec(args: argparse.Namespace) -> dict:
    spec = json.load(open(args.spec, encoding="utf-8")) if args.spec else {}
    spec.update({k: v for k in FIELDS if (v := getattr(args, k, None)) not in (None, [], "")})
    for key in LIST_FIELDS:
        if isinstance(spec.get(key), str): spec[key] = [s for s in re.split(r"[,，、\s]+", spec[key]) if s]
    return spec


# ---------------------------------------------------------------- 自检
def self_test() -> int:
    res = []

    def check(name, ok, msg=""):
        res.append(bool(ok))
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {msg}" if msg else ""))

    check("name 合规：my-tool", validate_name("my-tool") is None)
    for label, bad in [("大写", "My-Tool"), ("下划线", "my_tool"), ("连续连字符", "my--tool"), ("首尾连字符", "-my-tool"), ("超长", "a" * 65)]:
        check(f"name 拒绝{label}", validate_name(bad) is not None and (label != "首尾连字符" or validate_name("my-tool-") is not None))
    check("spec 缺字段报错", bool(validate_spec({"name": "x"})))
    spec = {"name": "demo-funnel-review", "title": "活动复盘助手", "purpose": "对比基准找最弱一环并给三条动作",
            "input": "后台导出的 6 列漏斗数据", "output": "一张复盘表 + 一句结论 + 三条动作", "audience": "品类负责人",
            "triggers": ["活动复盘", "漏斗"], "steps": ["读取六列", "对比基准", "输出三段"], "reuse": ["diagnose.py"]}
    tmp = tempfile.mkdtemp(prefix="scaffold_selftest_")
    try:
        target = scaffold(spec, tmp)
        rd = lambda *p: open(os.path.join(target, *p), encoding="utf-8").read()
        for rel in ("SKILL.md", "README.md", "references/00-需求单.md", "scripts/calc_template.py", "scripts/design_check.py",
                    "assets/说明.md", "assets/看板模板.html", "tests/run_all.py"):
            check(f"生成 {rel}", os.path.exists(os.path.join(target, rel)))
        check("生成的看板模板通过外观验收", not design_check.check_html(rd("assets", "看板模板.html"))[0])
        text = rd("SKILL.md")
        check("生成的 SKILL.md 写明外观固定", "## 外观（固定）" in text)
        check("SKILL.md name 一致", f"name: {spec['name']}" in text)
        check("SKILL.md description 含触发词", "活动复盘" in text and "漏斗" in text)
        desc = re.search(r"^description:\s*(.+)$", text, re.M).group(1)
        check("description ≤1024", len(desc) <= 1024, f"{len(desc)} 字")
        try: scaffold(spec, tmp); check("已存在时不覆盖", False)
        except FileExistsError: check("已存在时不覆盖", True)
        scaffold(spec, tmp, force=True)
        check("--force 可覆盖", os.path.exists(os.path.join(target, "SKILL.md")))
        p = subprocess.run([sys.executable, "run_all.py"], cwd=os.path.join(target, "tests"), capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = (p.stdout or "") + (p.stderr or "")
        check("生成的 tests/run_all.py 全部通过", p.returncode == 0, out.strip().splitlines()[-1] if out.strip() else "")
    finally: shutil.rmtree(tmp, ignore_errors=True)
    fails = res.count(False)
    print("全部通过" if fails == 0 else f"{fails} 项失败"); return 0 if fails == 0 else 1


# ---------------------------------------------------------------- 入口
def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for flag, kw in [("--spec", dict(help="需求单 JSON 文件")), ("--name", dict(help="skill 英文名，小写字母、数字、连字符")),
                     ("--title", dict(help="中文标题")), ("--purpose", dict(help="一句话：做什么")), ("--input", dict(help="输入是什么、从哪来")),
                     ("--output", dict(help="输出是什么")), ("--audience", dict(help="给谁看")), ("--triggers", dict(nargs="*", help="触发词")),
                     ("--steps", dict(nargs="*", help="步骤（输入 → 判断 → 输出）")), ("--reuse", dict(nargs="*", help="可复用的现成脚本 / 模板")),
                     ("--author", dict(help="作者")), ("--out", dict(default=".", help="输出到哪个目录（默认当前目录）")),
                     ("--force", dict(action="store_true", help="目标已存在时覆盖")), ("--self-test", dict(action="store_true", help="运行内置自检"))]:
        p.add_argument(flag, **kw)
    a = p.parse_args(argv)
    if a.self_test: return self_test()
    try: target = scaffold(load_spec(a), a.out, a.force)
    except ValueError as e:
        print(f"需求单不合规：{e}"); return 2
    except FileExistsError as e:
        print(str(e)); return 1
    print(f"已生成：{target}")
    print("接下来：1) 改 SKILL.md 的步骤表  2) 把 scripts/calc_template.py 改成你的规则  "
          "3) 要做页面就复制 assets/看板模板.html 只改内容，自建 xlsx / docx 按母 skill 09 §7 的映射  4) 跑 python tests/run_all.py")
    return 0


if __name__ == "__main__": sys.exit(main())
