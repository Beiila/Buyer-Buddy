#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
jd-caixiao-copilot 一键验收。

两层验证（思路改自 g305595965/cn-ecommerce-ops 的 tests/run_all.py）：
  L1 脚本层 —— 逐个运行 scripts/ 内脚本的 --self-test，并抽查关键行为（含外观验收器放行 assets 全部 html / xlsx、拦下违规）
  L3 结构层 —— SKILL.md 元数据合规、六条使用设置原文在、项目与文件管理原文在、四条铁律（含外观铁规）在、17 份参考与 2 份模板齐全、SKILL.md 引用的文件都存在、记录表可读、项目命令在位

用法:
  python tests/run_all.py
退出码 0 表示全部通过。
"""
from __future__ import annotations
import os, re, subprocess, sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS, REFS, ASSETS = (os.path.join(ROOT, d) for d in ("scripts", "references", "assets"))
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SELF_TEST_SCRIPTS = ["product_score.py", "pricing.py", "inventory.py", "diagnose.py", "compliance.py", "title_gen.py", "scaffold_tool.py",
                     "records.py", "terms_calc.py", "supplier_compare.py", "weekly_report.py", "jd_tune.py", "design_check.py"]
SHARED_MODULES = ["platform_fees.py"]
REF_FILES = ["00-京东术语与规则.md", "01-选品与用户.md", "02-供应商谈判与库存.md", "03-数据复盘.md", "04-运营与文案.md", "05-汇报与经营.md",
             "06-逻辑思考.md", "07-问题拆解.md", "08-策略框架.md", "09-视觉设计.md", "10-设计你自己的tool.md", "11-基础知识库.md",
             "12-采销知识库.md", "口径记录.md", "重复工作记录.md", "Apple-DESIGN.md", "违禁词补充.md"]
ASSET_FILES = ["工具需求单.xlsx", "看板模板.html"]   # 业务模板不预置，使用中向使用者要（使用设置第四条）
SETTINGS = ["但凡跟采销工作相关都自动调用这里面的能力去更好地解决",
            "不确定的口径在第一次就要询问使用者，然后保存更新",
            "面对重复工作（比如制作表格/生成报告超过3次）询问使用者要不要制作一个tool用来辅助，对方肯定后制作，不确定则不做",
            "这种模板类都在使用过程中询问使用者，得到模板后保存下次不再问",
            "3、4步都允许改，但是改动前必须让使用者知道改动后，失去的能力是什么、新增的能力是什么，让使用者确认才改动",
            "其他都确认，输出回答不需要确认，输出文件需要确认"]
SECTION_01 = ("总项目文件夹 / 月份文件夹 / 项目文件夹", "放在桌面，还是本 skill 目录下", "名称必须询问我，不自行命名",
              "【memory 写入硬规则】", "只记录结论、决策依据、待办与上下文", "无法脱敏则不写")
BAD_HTML = ('<style>body{font-size:16px;line-height:1.3;font-family:Arial}.card{box-shadow:0 2px 8px #000;'
            'background:linear-gradient(#fff,#eee);border-radius:12px;color:#ff9900}h1{font-weight:500}</style><h1>x</h1>')
results: list[bool] = []
_read = lambda *p: open(os.path.join(*p), encoding="utf-8").read()
_exists = lambda *p: os.path.exists(os.path.join(*p))
_fail_line = lambda out: next((l.strip() for l in out.splitlines() if "[FAIL]" in l), "")


def record(name: str, ok: bool, msg: str = "") -> None:
    results.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {msg}" if msg else ""))


def run(args: list[str], cwd: str = SCRIPTS):
    p = subprocess.run([sys.executable] + args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


# ---------------- L1 ----------------
def layer1() -> None:
    print("\n[L1] 脚本自检")
    for f in SELF_TEST_SCRIPTS:
        if not _exists(SCRIPTS, f): record(f"{f} 存在", False, "文件缺失"); continue
        code, out = run([f, "--self-test"])
        ok = code == 0 and "全部通过" in out
        record(f"{f} 自检", ok, "" if ok else (_fail_line(out) or f"退出码 {code}"))
    for f in SHARED_MODULES: record(f"{f} 存在", _exists(SCRIPTS, f))
    code, _ = run(["compliance.py", "--text", "全网最低价，销量第一"])
    record("compliance 命中 P0 退出码为 1", code == 1, f"实际 {code}")
    code, _ = run(["compliance.py", "--text", "纯棉衬衫，支持七天无理由退换"])
    record("compliance 合规文案退出码为 0", code == 0, f"实际 {code}")
    code, out = run(["pricing.py", "--cost", "35", "--price", "99", "--platform", "jd", "--json"])
    record("pricing --platform jd 可用", code == 0 and "保本售价" in out, f"退出码 {code}")
    code, out = run(["jd_tune.py", "pricing", "--mode", "自营", "--rebate", "3", "--", "--cost", "100", "--price", "149", "--json"])
    record("jd_tune 自营口径：成本折为 97、佣金 0", code == 0 and '"商品成本": 97.0' in out and '"佣金率%": 0.0' in out, f"退出码 {code}")
    code, out = run(["jd_tune.py", "diagnose", "--benchmark", "click_rate=3,6", "--", "--impression", "100000", "--click", "3000", "--order", "150", "--paid", "120", "--json"])
    record("jd_tune 漏斗基准可覆盖", code == 0 and "3.0~6.0%" in out, f"退出码 {code}")
    code, out = run(["terms_calc.py", "payterm", "--amount", "500000", "--days", "60"])
    record("terms_calc 缺资金成本口径时要求使用者给（退出码 2）", code == 2 and "缺口径" in out, f"退出码 {code}")
    code, out = run(["weekly_report.py", "--metric", "GMV=128000,115000", "--metric", "退款率%=6.2,5.1", "--project", "空气炸锅新品上架：首周 GMV 3.2 万"])
    record("weekly_report 出结论、表、下一步三条", code == 0 and "**结论**" in out and "+11.30%" in out and "3. " in out, f"退出码 {code}")
    record("weekly_report 四段 背景 / 项目 / 难点 / 收益 齐全", all(f"## {k}" in out for k in ("背景", "项目", "难点", "收益")) and "空气炸锅新品上架" in out)
    for f in ASSET_FILES:
        code, out = run(["design_check.py", "check", os.path.join(ASSETS, f)])
        record(f"design_check 放行 assets/{f}", code == 0 and "通过" in out, _fail_line(out) or f"退出码 {code}")
    bad = os.path.join(ROOT, "tests", "_bad_design.html")
    with open(bad, "w", encoding="utf-8") as fh: fh.write(BAD_HTML)
    try: code, out = run(["design_check.py", "check", bad])
    finally: os.remove(bad)
    record("design_check 拦下阴影 / 渐变 / 500 字重 / 外色 / 16px（退出码 2）",
           code == 2 and all(k in out for k in ("阴影", "渐变", "500", "#ff9900", "17px", "圆角")), f"退出码 {code}")


# ---------------- L3 ----------------
def layer3() -> None:
    print("\n[L3] 结构校验")
    for rel in ("SKILL.md", "README.md", "LICENSE"): record(f"存在 {rel}", _exists(ROOT, rel))
    for f in REF_FILES: record(f"参考 {f}", _exists(REFS, f))
    for f in ASSET_FILES: record(f"模板 {f}", _exists(ASSETS, f) and os.path.getsize(os.path.join(ASSETS, f)) > 0)
    if not _exists(ROOT, "SKILL.md"): return
    text = _read(ROOT, "SKILL.md")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    record("SKILL.md 有 frontmatter", bool(m))
    if not m: return
    name, desc = [(x.group(1).strip() if x else "") for x in (re.search(rf"^{k}:\s*(.+)$", m.group(1), re.M) for k in ("name", "description"))]
    record("name 合规", bool(name) and len(name) <= 64 and bool(NAME_RE.match(name)), name)
    record("name 与文件夹名一致", name == os.path.basename(ROOT), f"{name} vs {os.path.basename(ROOT)}")
    record("description 1-1024 字", 0 < len(desc) <= 1024, f"{len(desc)} 字")
    record("默认开场白在 SKILL.md 中", "今天是要处理采销的数据、给自己做个 tool，还是问点采销知识" in text)
    for i, head in enumerate(["## 2　入口一", "## 3　入口二", "## 4　入口三"]): record(f"SKILL.md 有入口{'一二三'[i]}", head in text)
    record("SKILL.md 有四条铁律", "## 1　四条铁律" in text and re.search(r"^4\. \*\*所有产出的外观只认 Apple DESIGN\.md", text, re.M) is not None)
    kj = _read(REFS, "口径记录.md")
    record("口径记录有「外观规则」且已确认", re.search(r"^\| 外观规则 \|.*\| 已确认 \|$", kj, re.M) is not None)
    for i, phrase in enumerate(SETTINGS, 1): record(f"使用设置第 {i} 条原文在 SKILL.md 中", phrase in text)
    record("项目与文件管理原文在 SKILL.md §0.1 中", "## 0.1　项目与文件管理" in text and all(p in text for p in SECTION_01))
    record("口径记录有「总项目文件夹位置」", re.search(r"^\| 总项目文件夹位置 \|", kj, re.M) is not None)
    record(".gitignore 排除 项目/", _exists(ROOT, ".gitignore") and "项目/" in _read(ROOT, ".gitignore"))
    code, out = run(["records.py", "koujing", "pending"])
    record("records.py 能读口径记录表", code == 0 and "待确认" in out)
    record("records.py 能读重复工作记录表", run(["records.py", "repeat", "list"])[0] == 0)
    code, out = run(["jd_tune.py", "compliance", "--coverage", os.path.join(REFS, "违禁词补充.md")])
    record("违禁词补充表：内置词库 0 命中、接上后 100%", code == 0 and "内置词库命中 0/" in out and re.search(r"后命中 (\d+)/\1 = 100%", out) is not None,
           out.strip().splitlines()[-2] if out.strip() else "")
    code, out = run(["jd_tune.py", "compliance", "--", "--text", "这款躺赚神器，央视上榜", "--json"])
    record("jd_tune compliance 检出补充词（躺赚、央视上榜）", code == 1 and "躺赚" in out and "央视上榜" in out, f"退出码 {code}")
    code, out = run(["records.py", "project", "list"])
    record("records.py project 未定总项目文件夹时提示先问（退出码 3）", code == 3 and "放在桌面" in out, f"实际 {code}")
    record("SKILL.md §0.1 写明 project new / base / path", all(c in text for c in ("records.py project new", "project base 桌面", "records.py project path")))
    for ref in sorted(set(re.findall(r"`((?:references|scripts|assets)/[^`\s]+?)`", text))): record(f"引用存在 {ref}", _exists(ROOT, ref))
    readme = _read(ROOT, "README.md")
    record("README 有安装表", "三步安装" in readme)
    record("README 有来源致谢", "来源仓库" in readme)


def main() -> int:
    layer1(); layer3()
    print(f"\n{sum(results)}/{len(results)} 通过"); return 0 if all(results) else 1


if __name__ == "__main__": sys.exit(main())
