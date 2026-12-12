#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
周报草稿 —— 本周 vs 上周的指标贴进来，按周报逻辑出四段 Markdown 草稿：背景、项目、难点、收益（外加一句结论与下一步三条，满足工作模式契约）。

零依赖。每个指标一组 --metric 名称=本周,上周；目标用 --target 名称=目标值；本周做了什么用 --project 一条一次。
  背景：周次、品类、经营模式、对比口径，脚本自动写。
  项目：使用者口述的「动作 → 结果」原样列出，后接环比表；没给 --project 就留「待填」，AI 不编造。
  难点：走坏的指标按幅度排序 + 距目标差额；收益：走好的指标按幅度排序。
  环比：普通指标按 (本周-上周)/上周 算百分比；名称带「率」或「%」的指标按百分点差。
  方向：名称含 退款/退货/缺货/周转天数/库存天数/成本/投诉/差评 的指标，下降算好；其余上升算好。
  结论句取第一个指标做主线（通常放 GMV），再点出最不利的一项；下一步三条按规则生成，--next 可整条替换。

用法:
  python weekly_report.py --title 厨房小电 --week 2026-W50 \
      --metric GMV=128000,115000 --metric 订单=860,790 --metric 客单价=148.84,145.57 --metric 退款率%=6.2,5.1 \
      --target GMV=130000 --project "上线 618 预售页，预售订单 320" [--mode 自营|POP] [--background "…"] [--next "…"]×3 [--json]
  python weekly_report.py --self-test
"""
from __future__ import annotations
import argparse, json, sys
from decimal import Decimal, ROUND_HALF_UP

sys.stdout.reconfigure(encoding="utf-8")
EXIT_NEED_INPUT = 2
LOWER_BETTER = ("退款", "退货", "缺货", "周转天数", "库存天数", "成本", "投诉", "差评", "断货")
FILLERS = ["盘点库存与在途，对照周转目标确认下周补货 / 清货清单。", "检查主推商品的价格与竞品差距，更新一次比价表。", "把本周数据写进口径记录与复盘表，供下次对比。"]
r2 = lambda x: float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
fmt = lambda x: "—" if x is None else (f"{x:,.0f}" if x == int(x) else f"{x:,.2f}")   # 整数带千分位，小数两位
pct = lambda v: ("+" if v > 0 else "") + f"{v:.2f}"                                  # 变化量：带符号，两位小数
is_rate = lambda name: "率" in name or "%" in name
lower_better = lambda name: any(k in name for k in LOWER_BETTER)
_unit = lambda r, pp: "%" if r["单位"] == "%" else pp
_mag = lambda r: abs(r["变化"] or 0)


def parse_metric(s: str) -> tuple[str, float, float]:
    if "=" not in s or "," not in s.split("=", 1)[1]: raise ValueError(f"「{s}」应写成 名称=本周,上周")
    name, vals = s.split("=", 1)
    try: return name.strip(), *map(float, vals.split(",", 1))
    except ValueError: raise ValueError(f"「{s}」里有不是数字的值")


def parse_target(s: str) -> tuple[str, float]:
    if "=" not in s: raise ValueError(f"「{s}」应写成 名称=目标值")
    name, v = s.split("=", 1)
    try: return name.strip(), float(v)
    except ValueError: raise ValueError(f"目标「{s}」不是数字")


def _row(name, cur, prev, tgt):
    if is_rate(name): change, unit = r2(cur - prev), "pp"
    else: change, unit = (None if prev == 0 else r2((cur - prev) / prev * 100)), "%"
    good = None if not change else ((change < 0) if lower_better(name) else (change > 0))
    return {"指标": name, "本周": cur, "上周": prev, "变化": change, "单位": unit, "利好": good, "目标": tgt, "达成率%": r2(cur / tgt * 100) if tgt else None}


def _line(r):
    t = f"{r['指标']} {fmt(r['上周'])} → {fmt(r['本周'])}（{pct(r['变化'])}{_unit(r, ' pp')}）"
    return t + (f"，目标 {fmt(r['目标'])} 达成 {r['达成率%']:.2f}%" if r["达成率%"] is not None else "")


def build(title: str, week: str, metrics: list[tuple[str, float, float]], targets: dict[str, float] | None = None, nexts: list[str] | None = None,
          projects: list[str] | None = None, mode: str = "", background: str = "") -> dict:
    if not metrics: raise ValueError("至少一个 --metric")
    targets = targets or {}
    rows = [_row(name, cur, prev, targets.get(name)) for name, cur, prev in metrics]
    bad = sorted((r for r in rows if r["利好"] is False), key=_mag, reverse=True)
    goodr = sorted((r for r in rows if r["利好"] is True), key=_mag, reverse=True)
    worst, best = (bad[0] if bad else None), (goodr[0] if goodr else None)
    head = rows[0]
    s = f"本周 {head['指标']} {fmt(head['本周'])}"
    if head["变化"] is not None: s += f"，环比 {pct(head['变化'])}{_unit(head, ' 个百分点')}"
    if head["达成率%"] is not None: s += f"，目标达成 {head['达成率%']:.2f}%"
    if worst and worst is not head:
        s += f"；{worst['指标']} {fmt(worst['本周'])}，{'上升' if worst['变化'] > 0 else '下降'} {abs(worst['变化']):.2f}{_unit(worst, ' 个百分点')}，是本周最需关注的一项"
    elif worst is head: s += "，是本周最需关注的一项"
    s += "。"
    short = [r for r in rows if r["达成率%"] is not None and r["达成率%"] < 100]
    auto = []
    if worst: auto.append(f"排查 {worst['指标']}{'上升' if worst['变化'] > 0 else '下降'}的原因：按商品、渠道、活动拆到最小单元，找出贡献最大的 1-2 个，下周三前给结论。")
    if best: auto.append(f"固定 {best['指标']} 的做法：确认是哪个商品 / 活动带来的增量，复制到同类商品，下周继续跟踪。")
    if short:
        r = short[0]
        gap = r["目标"] - r["本周"]
        auto.append(f"{r['指标']} 距目标还差 {fmt(gap)}，下周按日拆解补齐（日均需多做 {fmt(gap / 7)}），确认活动资源与库存是否够。")
    auto = (auto + FILLERS)[:3]
    steps = (nexts or [])[:3] + auto[len(nexts or []):3]
    bg = background or (f"{week} {title}" + (f"（{mode}）" if mode else "") + "；对比口径：本周 vs 上周" + ("，含目标达成" if targets else "") + "；数据来自使用者提供的后台导出。")
    hard = [_line(r) for r in bad][:3]
    hard += [f"{r['指标']} 距目标 {fmt(r['目标'])} 还差 {fmt(r['目标'] - r['本周'])}" for r in short if all(r["指标"] not in h for h in hard)][:3 - len(hard)]
    return {"标题": title, "周次": week, "结论": s, "表": rows, "下一步": steps[:3], "背景": bg,
            "项目": list(projects or []) or ["待填：本周做了什么（动作 → 结果），由使用者口述，AI 不编造"],
            "难点": hard or ["本周没有走坏的指标"], "收益": [_line(r) for r in goodr][:3] or ["本周没有走好的指标"]}


def render(d: dict) -> str:
    has_t = any(r["目标"] is not None for r in d["表"])
    lines = [f"# {d['标题']} 周报（{d['周次']}）", "", f"**结论**：{d['结论']}", "", "## 背景", "", d["背景"], "", "## 项目", ""] + [f"- {x}" for x in d["项目"]]
    lines += ["", "| 指标 | 本周 | 上周 | 环比 |" + (" 目标 | 达成率 |" if has_t else ""), "|---|---|---|---|" + ("---|---|" if has_t else "")]
    for r in d["表"]:
        ch = "—" if r["变化"] is None else pct(r["变化"]) + _unit(r, " pp")
        lines.append(f"| {r['指标']} | {fmt(r['本周'])} | {fmt(r['上周'])} | {ch} |"
                     + (f" {fmt(r['目标'])} | {'—' if r['达成率%'] is None else f'{r['达成率%']:.2f}%'} |" if has_t else ""))
    lines += ["", "## 难点", ""] + [f"{i}. {x}" for i, x in enumerate(d["难点"], 1)]
    lines += ["", "## 收益", ""] + [f"{i}. {x}" for i, x in enumerate(d["收益"], 1)]
    return "\n".join(lines + ["", "**下一步**"] + [f"{i}. {s}" for i, s in enumerate(d["下一步"], 1)])


def _self_test() -> int:
    res = []

    def check(name, ok, msg=""):
        res.append(bool(ok)); print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {msg}" if msg else ""))

    ms = [parse_metric(x) for x in ["GMV=128000,115000", "订单=860,790", "退款率%=6.2,5.1", "周转天数=42,45"]]
    d = build("厨房小电", "2026-W50", ms, {"GMV": 130000})
    rows = {r["指标"]: r for r in d["表"]}
    check("GMV 环比 11.30%", rows["GMV"]["变化"] == 11.3, str(rows["GMV"]["变化"]))
    check("退款率按百分点 +1.1 pp 且不利", rows["退款率%"]["变化"] == 1.1 and rows["退款率%"]["利好"] is False)
    check("周转天数下降算利好", rows["周转天数"]["利好"] is True)
    check("GMV 达成 98.46%", rows["GMV"]["达成率%"] == 98.46, str(rows["GMV"]["达成率%"]))
    check("结论点出退款率", "退款率%" in d["结论"] and "最需关注" in d["结论"], d["结论"])
    check("下一步恰好三条", len(d["下一步"]) == 3)
    check("第一条排查退款率", "退款率%" in d["下一步"][0])
    check("有一条讲距目标差 2,000", any("2,000" in s for s in d["下一步"]), str(d["下一步"]))
    md = render(d)
    check("四段齐全且顺序对", md.index("## 背景") < md.index("## 项目") < md.index("## 难点") < md.index("## 收益"))
    check("没给 --project 时项目段留待填", any("待填" in x for x in d["项目"]))
    check("难点第一条是退款率", d["难点"][0].startswith("退款率%"), str(d["难点"]))
    check("难点含距目标差 2,000", any("2,000" in x for x in d["难点"]), str(d["难点"]))
    check("收益含 GMV 与周转天数", any(x.startswith("GMV") for x in d["收益"]) and any(x.startswith("周转天数") for x in d["收益"]), str(d["收益"]))
    d4 = build("x", "w", ms, None, None, ["上线预售页，预售订单 320"], "自营")
    check("--project 原样进项目段，背景带经营模式", d4["项目"] == ["上线预售页，预售订单 320"] and "（自营）" in d4["背景"])
    check("环比两位小数 +11.30%", "+11.30%" in md and "+1.10 pp" in md)
    check("Markdown 有表头与达成率列", "| 指标 | 本周 | 上周 | 环比 | 目标 | 达成率 |" in md)
    d2 = build("x", "w", [("GMV", 100, 0)])
    check("上周为 0 环比为空", d2["表"][0]["变化"] is None and "—" in render(d2))
    d3 = build("x", "w", ms, None, ["自定一", "自定二"])
    check("--next 替换前两条，第三条自动", d3["下一步"][:2] == ["自定一", "自定二"] and len(d3["下一步"]) == 3)
    try: parse_metric("GMV=128000"); check("缺上周值报错", False)
    except ValueError: check("缺上周值报错", True)
    fails = res.count(False)
    print("全部通过" if fails == 0 else f"{fails} 项失败"); return 0 if fails == 0 else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for flag, kw in [("--title", dict(default="品类", help="品类 / 业务名")), ("--week", dict(default="本周", help="周次，如 2026-W50")),
                     ("--metric", dict(action="append", metavar="名称=本周,上周", help="可多次；第一个作为主线指标")),
                     ("--target", dict(action="append", metavar="名称=目标值", help="可多次")),
                     ("--next", dict(action="append", metavar="文字", help="自定下一步，最多 3 条，按顺序替换自动生成的")),
                     ("--project", dict(action="append", metavar="文字", help="本周做了什么（动作 → 结果），可多次；不给则「项目」段留待填")),
                     ("--mode", dict(default="", help="经营模式，自营 / POP，写进背景")), ("--background", dict(default="", help="自定背景一句，替换自动生成的")),
                     ("--json", dict(action="store_true", help="输出 JSON")), ("--self-test", dict(action="store_true", help="运行内置自检"))]:
        p.add_argument(flag, **kw)
    a = p.parse_args(argv)
    if a.self_test: return _self_test()
    if not a.metric: p.print_help(); return 1
    try:
        d = build(a.title, a.week, [parse_metric(x) for x in a.metric], dict(parse_target(x) for x in (a.target or [])), a.next, a.project, a.mode, a.background)
    except ValueError as e: print(f"[错误] {e}"); return EXIT_NEED_INPUT
    print(json.dumps(d, ensure_ascii=False, indent=2) if a.json else render(d)); return 0


if __name__ == "__main__": sys.exit(main())
