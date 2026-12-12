#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
京东口径适配器 —— 不改动原样复制的 diagnose.py / product_score.py / pricing.py / compliance.py，在外面把它们的内置参数换成使用者确认过的口径。

四件事：
  diagnose    漏斗诊断的行业基准区间可换（原脚本写死在 platform_fees.BENCHMARK）
  score       选品六维权重可换（原脚本写死在 product_score.WEIGHTS）
  pricing     加「自营」口径：进销差价、无平台佣金与支付费、成本按返点折算；POP 口径沿用 --platform jd，佣金率可用口径记录里的值
  compliance  违禁词库可接外部名单：内置 216 词之外，自动加上 references/违禁词补充.md，再加 --extra 指的任何名单文件（原脚本词库写死在 compliance.RULES）

参数来源的优先级：命令行 > references/口径记录.md 里状态为「已确认」的值 > 原脚本默认值。
用到口径记录的项目名：「漏斗基准区间」「选品六维权重」「经营模式（自营 / POP）」「类目扣点 / 佣金率」。

用法（`--` 后面的参数原样交给被包的脚本）:
  python jd_tune.py diagnose [--benchmark "click_rate=3,6;cart_rate=6,12"] -- --impression 100000 --click 3000 --order 150 --paid 120 [--json]
  python jd_tune.py score [--weights "利润空间=0.3,市场需求=0.2,竞争强度=0.2,退货风险=0.1,物流成本=0.1,供应链=0.1"] -- --gross-margin 35 --search-index 50000 --supply-ratio 1.2 --return-rate 5 --weight 0.8 --moq 500 --restock-days 15
  python jd_tune.py pricing [--mode 自营|POP] [--rebate 3] [--commission 5] -- --cost 100 --price 149 --shipping 6 --return-rate 5
  python jd_tune.py compliance [--extra 名单.md ...] [--no-supplement] -- --text "文案" [--json] [--file 文案.txt]
  python jd_tune.py compliance --coverage 名单.md            名单里每个词单独过一遍，列出命中 / 未命中；未命中的直接复制进 references/违禁词补充.md
  python jd_tune.py --self-test

写法：
  --benchmark   键=下限,上限 用分号分隔；键只能是 click_rate cart_rate order_rate pay_rate overall_cvr refund_rate
  --weights     六个维度全部给出，和必须等于 1
  --rebate      返点%，只在自营口径用：成本 = 采购价 × (1 - 返点%)
  名单文件      两种都认：① Markdown 表，表头含「违禁词」（或「命中词」「关键词」）列，一格多词用 、 分开，括号注释自动去掉，可带「级别」「类别」「建议改法」列，可多张表（references/违禁词补充.md 就是这个格式）；
                ② 纯文本，一行一词，可写成 词,级别,类别,建议改法（逗号或制表符分隔），# 开头是注释。没给级别的按 --default-level（默认 P1）。
                名单里的词与内置词重复时，以名单为准（使用者口径 > 脚本默认）。
"""
from __future__ import annotations
import argparse, contextlib, io, json, os, re, shutil, sys, tempfile

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try: from records import koujing_value
except Exception: koujing_value = lambda key, root=None: None

EXIT_NEED_INPUT = 2
BENCH_KEYS = ("click_rate", "cart_rate", "order_rate", "pay_rate", "overall_cvr", "refund_rate")
SUPPLEMENT = os.path.join(os.path.dirname(HERE), "references", "违禁词补充.md")
LEVELS = ("P0", "P1", "P2")
WORD_HEADS = ("违禁词", "命中词", "关键词", "词")
_NOTE_RE = re.compile(r"[（(][^（）()]*[）)]")


def _pairs(s: str, sep: str, what: str, fmt: str):
    """把「键=值」串拆成 (键, 值) 列表，缺 = 的报错。"""
    out = []
    for part in (x.strip() for x in re.split(sep, s) if x.strip()):
        if "=" not in part: raise ValueError(f"{what}「{part}」应写成 {fmt}")
        k, v = part.split("=", 1)
        out.append((k.strip(), v))
    return out


def parse_benchmark(s: str) -> dict[str, tuple[float, float]]:
    out = {}
    for k, v in _pairs(s, r"[;；]", "基准", "键=下限,上限"):
        if k not in BENCH_KEYS: raise ValueError(f"基准键「{k}」不认识，可用：{' '.join(BENCH_KEYS)}")
        nums = [x for x in re.split(r"[,，~\-]", v) if x.strip()]
        if len(nums) != 2: raise ValueError(f"基准「{k}={v}」要给下限和上限两个数")
        lo, hi = float(nums[0]), float(nums[1])
        if not 0 <= lo < hi <= 100: raise ValueError(f"基准「{k}={v}」需满足 0 <= 下限 < 上限 <= 100")
        out[k] = (lo, hi)
    if not out: raise ValueError("基准为空")
    return out


def parse_weights(s: str, keys: tuple[str, ...]) -> dict[str, float]:
    out = {}
    for k, v in _pairs(s, r"[,，;；]", "权重", "维度=数值"):
        if k not in keys: raise ValueError(f"维度「{k}」不认识，可用：{'、'.join(keys)}")
        out[k] = float(v)
    if missing := [k for k in keys if k not in out]: raise ValueError(f"权重缺少：{'、'.join(missing)}（六个维度要全部给出）")
    if any(w < 0 for w in out.values()): raise ValueError("权重不能为负")
    if abs(sum(out.values()) - 1.0) > 1e-6: raise ValueError(f"权重和应为 1，实际 {sum(out.values()):.4f}")
    return out


def _num_in(text: str | None) -> float | None:
    m = re.search(r"-?\d+(?:\.\d+)?", text or "")
    return float(m.group()) if m else None


def _run_module(mod, argv: list[str]) -> int:
    saved, sys.argv = sys.argv, [mod.__name__ + ".py"] + argv
    try: return mod.main()
    finally: sys.argv = saved


def _say(rest, msg):
    if "--json" not in rest: print(msg)


# ---------------------------------------------------------------- 三个入口
def run_diagnose(bench_str: str | None, rest: list[str]) -> int:
    import diagnose, platform_fees
    if bench_str := bench_str or koujing_value("漏斗基准区间"):
        platform_fees.BENCHMARK.update(parse_benchmark(bench_str))
        diagnose.BENCHMARK = platform_fees.BENCHMARK
        _say(rest, f"口径：漏斗基准已按使用者口径替换 {len(parse_benchmark(bench_str))} 项")
    return _run_module(diagnose, rest)


def run_score(weights_str: str | None, rest: list[str]) -> int:
    import product_score
    if weights_str := weights_str or koujing_value("选品六维权重"):
        product_score.WEIGHTS.update(parse_weights(weights_str, tuple(product_score.WEIGHTS)))
        _say(rest, "口径：六维权重已按使用者口径替换")
    return _run_module(product_score, rest)


def run_pricing(mode: str | None, rebate: float | None, commission: float | None, rest: list[str]) -> int:
    import pricing
    rest = list(rest)
    if "自营" in (mode or koujing_value("经营模式（自营 / POP）") or ""):
        if "--cost" not in rest: raise ValueError("自营口径需要 --cost")
        i = rest.index("--cost")
        cost, rebate = float(rest[i + 1]), rebate if rebate is not None else 0.0
        if not 0 <= rebate < 100: raise ValueError("返点需在 [0, 100)")
        eff = cost * (1 - rebate / 100)
        rest[i + 1] = f"{eff:.4f}"
        for flag in ("--platform", "--commission", "--payment-fee"):
            if flag in rest:
                j = rest.index(flag)
                del rest[j:j + 2]
        rest += ["--commission", "0", "--payment-fee", "0"]
        _say(rest, f"口径：京东自营（进销差价，无平台佣金与支付费）；采购价 {cost:g} 按返点 {rebate:g}% 折算为 {eff:.2f}")
    else:
        if "--platform" not in rest: rest += ["--platform", "jd"]
        if "--commission" not in rest:
            commission = commission if commission is not None else _num_in(koujing_value("类目扣点 / 佣金率"))
            if commission is not None:
                rest += ["--commission", f"{commission:g}"]
                _say(rest, f"口径：京东 POP，佣金率按 {commission:g}%")
    return _run_module(pricing, rest)


# ---------------------------------------------------------------- 违禁词名单
def _split_row(line: str) -> list[str]:
    s = line.strip()
    if not s.startswith("|"): return []
    cells = [c.strip() for c in s.strip("|").split("|")]
    return [] if all(set(c) <= set("-: ") for c in cells) else cells


def _rule(level: str, category: str, suggest: str, default_level: str, tag: str):
    level = (level or "").strip().upper()
    return (level if level in LEVELS else default_level, (category or "").strip() or f"外部名单 {tag}", (suggest or "").strip() or "核对名单来源后删改")


def _words_in_cell(cell: str) -> list[str]:
    """一格里可能有多个词（用 、 / ／ 分开），去掉括号注释（如「（无据）」）。"""
    return [w for w in (x.strip("`「」\" ' ") for x in re.split(r"[、/／]", _NOTE_RE.sub("", cell))) if w]


def load_wordlist(path: str, default_level: str = "P1") -> dict[str, tuple[str, str, str]]:
    """读一份名单，返回 词 -> (级别, 类别, 建议改法)。
    文件里有表头含「违禁词 / 命中词 / 关键词 / 词」的 Markdown 表 → 只读表格行（可多张表，表外说明文字不算词；一格多词用 、 分开）；
    否则按纯文本：一行一词，可写 词,级别,类别,建议改法，# 开头是注释。"""
    if default_level not in LEVELS: raise ValueError(f"默认级别只能是 {'/'.join(LEVELS)}")
    if not os.path.exists(path): raise ValueError(f"找不到名单 {path}")
    lines = open(path, encoding="utf-8-sig").read().splitlines()
    tag = os.path.basename(path)
    rules: dict[str, tuple[str, str, str]] = {}
    if any(set(_split_row(ln)) & set(WORD_HEADS) for ln in lines):
        head = None
        for cells in filter(None, map(_split_row, lines)):
            if set(cells) & set(WORD_HEADS): head = cells
            elif head:
                row = dict(zip(head, cells + [""] * len(head)))
                key = next(h for h in head if h in WORD_HEADS)
                suggest = row.get("建议改法") or row.get("建议") or next((row[h] for h in head if "建议" in h), "")
                for word in _words_in_cell(row.get(key, "")): rules[word] = _rule(row.get("级别", ""), row.get("类别", ""), suggest, default_level, tag)
    else:
        for s in (ln.strip() for ln in lines):
            if s and not s.startswith("#"):
                parts = [p.strip() for p in re.split(r"[,\t，]", s)] + ["", "", ""]
                if word := parts[0].strip("`「」 "): rules[word] = _rule(parts[1], parts[2], parts[3], default_level, tag)
    if not rules: raise ValueError(f"名单 {tag} 里没读到任何词（Markdown 表需有「违禁词」或「命中词」表头；纯文本一行一词）")
    return rules


def collect_rules(extra: list[str] | None, no_supplement: bool, default_level: str = "P1"):
    """返回 (合并后的补充规则, 来源文件名列表)。"""
    files = ([] if no_supplement or not os.path.exists(SUPPLEMENT) else [SUPPLEMENT]) + list(extra or [])
    merged: dict[str, tuple[str, str, str]] = {}
    for f in files: merged.update(load_wordlist(f, default_level))
    return merged, [os.path.basename(f) for f in files]


def run_compliance(extra: list[str] | None, no_supplement: bool, default_level: str, rest: list[str]) -> int:
    import compliance
    rules, sources = collect_rules(extra, no_supplement, default_level)
    if rules:
        compliance.RULES.update(rules)
        _say(rest, f"口径：违禁词库已补充 {len(rules)} 词（{'、'.join(sources)}），合计 {len(compliance.RULES)} 词")
    return _run_module(compliance, rest)


def run_coverage(path: str, extra: list[str] | None, no_supplement: bool, default_level: str) -> int:
    import compliance
    words = list(load_wordlist(path, default_level))
    rules, sources = collect_rules(extra, no_supplement, default_level)
    hit = lambda: [w for w in words if compliance.check(w)["检出总数"] > 0]
    base_hits = hit()
    compliance.RULES.update(rules)
    hits = hit()
    miss = [w for w in words if w not in hits]
    print(f"名单 {os.path.basename(path)}：{len(words)} 词")
    print(f"内置词库命中 {len(base_hits)}/{len(words)} = {100 * len(base_hits) / len(words):.0f}%")
    if sources: print(f"加上 {'、'.join(sources)} 后命中 {len(hits)}/{len(words)} = {100 * len(hits) / len(words):.0f}%")
    print("未命中：" + ("、".join(miss) if miss else "无") + ("" if not miss else "   ← 需要的话逐行加进 references/违禁词补充.md")); return 0


# ---------------------------------------------------------------- 自检
def _capture(fn, *args):
    with contextlib.redirect_stdout(io.StringIO()) as buf: code = fn(*args)
    return code, buf.getvalue()


def _json(fn, *args):
    code, out = _capture(fn, *args)
    return code, (json.loads(out) if code == 0 and out.strip().startswith("{") else {})


def _raises(fn, *args) -> bool:
    try:
        fn(*args)
        return False
    except ValueError: return True


def _self_test() -> int:
    res = []

    def check(name, ok, msg=""):
        res.append(bool(ok))
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {msg}" if msg else ""))

    b = parse_benchmark("click_rate=3,6; cart_rate=6~12")
    check("基准解析两种分隔", b == {"click_rate": (3.0, 6.0), "cart_rate": (6.0, 12.0)}, str(b))
    for bad in ("click=1,2", "click_rate=5,3", "click_rate=1"): check(f"坏基准「{bad}」报错", _raises(parse_benchmark, bad))
    keys = ("利润空间", "市场需求", "竞争强度", "退货风险", "物流成本", "供应链")
    w = parse_weights("利润空间=0.3,市场需求=0.2,竞争强度=0.2,退货风险=0.1,物流成本=0.1,供应链=0.1", keys)
    check("权重解析", abs(sum(w.values()) - 1) < 1e-9 and w["利润空间"] == 0.3)
    check("权重缺维度报错", _raises(parse_weights, "利润空间=0.5,市场需求=0.5", keys))
    check("权重和不为 1 报错", _raises(parse_weights, "利润空间=0.3,市场需求=0.3,竞争强度=0.2,退货风险=0.1,物流成本=0.1,供应链=0.1", keys))

    funnel = ["--impression", "100000", "--click", "3000", "--order", "150", "--paid", "120", "--json"]
    code, base = _json(run_diagnose, None, funnel)
    check("diagnose 原口径可跑", code == 0 and "各环节指标" in base, f"退出码 {code}")
    code, tuned = _json(run_diagnose, "click_rate=3,6", funnel)
    check("diagnose 基准替换生效（点击率 3% 从偏低... 改判）",
          code == 0 and tuned["各环节指标"]["click_rate"]["基准区间"] == "3.0~6.0%" and base["各环节指标"]["click_rate"]["基准区间"] == "2.0~5.0%",
          str(tuned.get("各环节指标", {}).get("click_rate")))
    import platform_fees, product_score, compliance
    platform_fees.BENCHMARK["click_rate"] = (2.0, 5.0)
    score_args = ["--gross-margin", "35", "--search-index", "50000", "--supply-ratio", "1.2", "--return-rate", "5",
                  "--weight", "0.8", "--moq", "500", "--restock-days", "15", "--json"]
    s0 = _json(run_score, None, score_args)[1]
    code, s1 = _json(run_score, "利润空间=0.5,市场需求=0.1,竞争强度=0.1,退货风险=0.1,物流成本=0.1,供应链=0.1", score_args)
    check("score 权重替换生效", code == 0 and s1.get("权重", {}).get("利润空间") == 0.5 and s0.get("权重", {}).get("利润空间") == 0.25, str(s1.get("权重")))
    product_score.WEIGHTS.update({"利润空间": 0.25, "市场需求": 0.20, "竞争强度": 0.20, "退货风险": 0.15, "物流成本": 0.10, "供应链": 0.10})
    price_args = ["--cost", "100", "--price", "149", "--json"]
    pop = _json(run_pricing, "POP", None, None, price_args)[1]
    code, zy = _json(run_pricing, "自营", 3.0, None, price_args)
    check("pricing 自营：成本按返点 3% 折为 97、无佣金",
          code == 0 and zy.get("输入", {}).get("商品成本") == 97.0 and zy["输入"].get("佣金率%") == 0.0 and zy["成本结构"]["平台佣金"]["金额"] == 0.0, str(zy.get("输入")))
    check("自营净利高于 POP", code == 0 and zy.get("单均净利", 0) > pop.get("单均净利", 0), f"自营 {zy.get('单均净利')} vs POP {pop.get('单均净利')}")
    check("自营缺 --cost 报错", _raises(run_pricing, "自营", 3.0, None, ["--price", "149"]))

    builtin = dict(compliance.RULES)
    reset = lambda: (compliance.RULES.clear(), compliance.RULES.update(builtin))
    tmp = tempfile.mkdtemp(prefix="jd_tune_selftest_")
    try:
        def put(name, text):
            path = os.path.join(tmp, name)
            with open(path, "w", encoding="utf-8") as fh: fh.write(text)
            return path

        md = put("补充.md", "# 测试\n\n说明。\n\n| 违禁词 | 级别 | 类别 | 建议改法 | 来源 |\n|---|---|---|---|---|\n"
                 "| 躺赚测试词 | P0 | 收益承诺 | 删除 | 测试 |\n| 包好测试词 |  | 真实性 |  | 测试 |\n\n尾段。\n")
        txt = put("名单.txt", "# 注释\n灵验测试词\n最低,P0,绝对化,改为「低价」\n\n")
        pub = put("公开.md", "# 词库\n\n说明文字。\n\n## 一\n\n| 命中词 | 建议改写方向 |\n|---|---|\n| 最好、最佳（无据） | 优于同行 |\n\n"
                  "## 二\n\n| 命中词 | 说明 |\n|---|---|\n| 央视上榜、CCTV 推荐（无据） | 需证明 |\n")
        r = load_wordlist(md)
        check("Markdown 名单解析", r.get("躺赚测试词") == ("P0", "收益承诺", "删除") and r.get("包好测试词", ("",))[0] == "P1", str(r))
        r3 = load_wordlist(pub)
        check("公开词库格式：多表、一格多词、去括号注释", set(r3) == {"最好", "最佳", "央视上榜", "CCTV 推荐"} and r3["最好"][2] == "优于同行", str(sorted(r3)))
        r2 = load_wordlist(txt, "P2")
        check("纯文本名单解析（默认级别、逗号分级）", r2.get("灵验测试词", ("",))[0] == "P2" and r2.get("最低") == ("P0", "绝对化", "改为「低价」"), str(r2))
        check("名单不存在报错", _raises(load_wordlist, os.path.join(tmp, "无.md")))
        text_args = ["--text", "这款躺赚测试词很灵验测试词", "--json"]
        out = _capture(run_compliance, None, True, "P1", text_args)[1]
        base_n = json.loads(out)["检出总数"] if out.strip().startswith("{") else -1
        reset()
        out = _capture(run_compliance, [md, txt], True, "P1", text_args)[1]
        got = json.loads(out) if out.strip().startswith("{") else {}
        words = {h["违禁词"]: h["风险级别"] for h in got.get("命中明细", [])}
        check("compliance 接外部名单后检出（内置 0 → 2）", base_n == 0 and words.get("躺赚测试词") == "P0" and words.get("灵验测试词") == "P1", str(words))
        check("内置词一个不少，名单新词 +3、重复词「最低」只改级别",
              all(w in compliance.RULES for w in builtin) and len(compliance.RULES) == len(builtin) + 3 and compliance.RULES["最低"][2] == "改为「低价」", str(len(compliance.RULES)))
        reset()
        code, out = _capture(run_coverage, txt, [put("sup.txt", "灵验测试词,P0,迷信,删除\n")], True, "P1")
        check("coverage：内置 1/2，接名单后 2/2", code == 0 and "内置词库命中 1/2" in out and "后命中 2/2" in out and "未命中：无" in out, out.strip().replace("\n", " | "))
        reset()
        if os.path.exists(SUPPLEMENT):
            sup = load_wordlist(SUPPLEMENT)
            check("references/违禁词补充.md 可读且级别合法", len(sup) >= 30 and all(v[0] in LEVELS for v in sup.values()), f"{len(sup)} 词")
            check("补充表的词内置词库都没覆盖", all(compliance.check(w)["检出总数"] == 0 for w in sup), "、".join(w for w in sup if compliance.check(w)["检出总数"]))
    finally:
        reset()
        shutil.rmtree(tmp, ignore_errors=True)
    fails = res.count(False)
    print("全部通过" if fails == 0 else f"{fails} 项失败"); return 0 if fails == 0 else 1


# ---------------------------------------------------------------- 入口
def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--self-test", action="store_true", help="运行内置自检")
    sub = p.add_subparsers(dest="cmd")
    d = sub.add_parser("diagnose", help="漏斗诊断，基准可换")
    d.add_argument("--benchmark", help='"click_rate=3,6;cart_rate=6,12"；不填读口径记录「漏斗基准区间」')
    s = sub.add_parser("score", help="选品评分，权重可换")
    s.add_argument("--weights", help='"利润空间=0.3,…" 六项全给；不填读口径记录「选品六维权重」')
    c = sub.add_parser("pricing", help="定价，自营 / POP 口径")
    c.add_argument("--mode", help="自营 或 POP；不填读口径记录「经营模式（自营 / POP）」，再不填按 POP")
    c.add_argument("--rebate", type=float, help="自营返点%%，成本按 (1 - 返点%%) 折算")
    c.add_argument("--commission", type=float, help="POP 佣金率%%；不填读口径记录「类目扣点 / 佣金率」，再不填用脚本默认")
    m = sub.add_parser("compliance", help="违禁词扫描，词库可接外部名单")
    m.add_argument("--extra", action="append", help="外部名单文件（Markdown 表或一行一词），可多次")
    m.add_argument("--no-supplement", action="store_true", help="不自动加 references/违禁词补充.md")
    m.add_argument("--default-level", default="P1", help="名单没写级别时按此级别（P0 / P1 / P2，默认 P1）")
    m.add_argument("--coverage", help="只做覆盖对照：名单里每个词单独过一遍，列出命中 / 未命中")
    for sp in (d, s, c, m): sp.add_argument("rest", nargs=argparse.REMAINDER, help="-- 之后原样交给被包脚本的参数")
    a = p.parse_args(argv)
    if a.self_test: return _self_test()
    if not a.cmd: return p.print_help() or 1
    rest = [x for x in a.rest if x != "--"]
    try:
        if a.cmd == "diagnose": return run_diagnose(a.benchmark, rest)
        if a.cmd == "score": return run_score(a.weights, rest)
        if a.cmd == "compliance":
            if a.coverage: return run_coverage(a.coverage, a.extra, a.no_supplement, a.default_level.upper())
            return run_compliance(a.extra, a.no_supplement, a.default_level.upper(), rest)
        return run_pricing(a.mode, a.rebate, a.commission, rest)
    except ValueError as e:
        print(f"[错误] {e}"); return EXIT_NEED_INPUT
    except ImportError as e:
        print(f"[错误] 找不到被包的脚本，请确认 {HERE} 下有 diagnose.py / product_score.py / pricing.py / compliance.py / platform_fees.py：{e}"); return 1


if __name__ == "__main__": sys.exit(main())
