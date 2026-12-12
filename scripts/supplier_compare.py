#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
供应商同口径比价 —— 把几家报价拉到同一口径（含税、含运、扣掉账期价值）再排序。

零依赖。每家供应商一组 --supplier，第一个词是名称，后面是 键=值：
  报价      必填，单价（元）
  含税      是/否，默认 是
  税率      不含税时用来补税，默认 13
  运费      每件运费（元），默认 0
  起订量    件数，默认 0；与 --need 比较，不够起订量会标注
  账期      天数，默认 0；按年化资金成本折成每件价值，从单价里扣掉
  返点      %，默认 0；直接从单价里扣掉
  备注      自由文字

用法:
  python supplier_compare.py --need 2000 --supplier 甲 报价=10 含税=否 税率=13 运费=0.5 起订量=500 账期=30 \
                                         --supplier 乙 报价=11.2 含税=是 运费=0 起订量=3000 账期=0 返点=2 [--rate 8] [--json]
  python supplier_compare.py --self-test

口径:
  含税单价 = 报价 × (1 + 税率%)（报价不含税时）
  到手单价 = 含税单价 × (1 - 返点%) + 运费 - 含税单价 × 年化资金成本% × 账期/365
  --rate 不填则读 references/口径记录.md「资金成本（年化%）」；没有账期的比价不需要 --rate。
"""
from __future__ import annotations
import argparse, json, os, re, sys, unicodedata
from decimal import Decimal, ROUND_HALF_UP

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: from records import koujing_value
except Exception: koujing_value = lambda key, root=None: None
try: from platform_fees import pad
except Exception:
    def pad(s: str, n: int) -> str: return s + " " * max(0, n - _w(s))

EXIT_NEED_INPUT = 2
KEYS = {"报价", "含税", "税率", "运费", "起订量", "账期", "返点", "备注"}
COLS = ["名称", "报价", "含税", "含税单价", "返点%", "运费", "账期天数", "账期价值/件", "到手单价", "起订量", "标注"]
r2 = lambda x: float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
_w = lambda s: sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def _num_in(text: str | None) -> float | None:
    m = re.search(r"-?\d+(?:\.\d+)?", text or "")
    return float(m.group()) if m else None


def parse_supplier(tokens: list[str]) -> dict:
    if not tokens: raise ValueError("--supplier 后至少要有名称和 报价=")
    name, kv = tokens[0], tokens[1:]
    d = {"名称": name, "报价": None, "含税": True, "税率": 13.0, "运费": 0.0, "起订量": 0.0, "账期": 0.0, "返点": 0.0, "备注": ""}
    for item in kv:
        if "=" not in item: raise ValueError(f"「{item}」应写成 键=值")
        k, v = item.split("=", 1)
        k = k.strip()
        if k not in KEYS: raise ValueError(f"不认识的键「{k}」，可用：{'、'.join(sorted(KEYS))}")
        if k == "含税": d[k] = v.strip() in ("是", "y", "Y", "true", "1", "含税")
        elif k == "备注": d[k] = v.strip()
        else:
            try: d[k] = float(v)
            except ValueError: raise ValueError(f"「{k}」的值「{v}」不是数字")
    if d["报价"] is None or d["报价"] <= 0: raise ValueError(f"供应商「{name}」缺少有效的 报价=")
    if min(d["税率"], d["运费"], d["起订量"], d["账期"]) < 0 or not 0 <= d["返点"] <= 100: raise ValueError(f"供应商「{name}」有负数或返点超出 0-100")
    return d


def compare(suppliers: list[dict], need: float | None = None, rate: float | None = None) -> dict:
    if len(suppliers) < 2: raise ValueError("至少两家才能比")
    if any(s["账期"] > 0 for s in suppliers) and rate is None: raise ValueError("有账期的报价需要年化资金成本 --rate（或先在口径记录里确认「资金成本（年化%）」）")
    rows = []
    for s in suppliers:
        taxed = s["报价"] if s["含税"] else s["报价"] * (1 + s["税率"] / 100)
        term_value = taxed * (rate or 0) / 100 * s["账期"] / 365
        landed = taxed * (1 - s["返点"] / 100) + s["运费"] - term_value
        flag = f"起订量 {s['起订量']:g} > 需求 {need:g}" if need is not None and s["起订量"] > need else ""
        rows.append({"名称": s["名称"], "报价": r2(s["报价"]), "含税": "是" if s["含税"] else f"否（+{s['税率']:g}%）",
                     "含税单价": r2(taxed), "返点%": s["返点"], "运费": r2(s["运费"]), "账期天数": s["账期"], "账期价值/件": r2(term_value),
                     "到手单价": r2(landed), "起订量": s["起订量"], "标注": flag, "备注": s["备注"]})
    rows.sort(key=lambda r: r["到手单价"])
    best, second = rows[0], rows[1]
    gap = second["到手单价"] - best["到手单价"]
    conclusion = (f"{best['名称']} 到手单价最低 {best['到手单价']} 元，比第二名 {second['名称']} 低 {r2(gap)} 元（{r2(gap / second['到手单价'] * 100)}%）"
                  + (f"；注意：{best['标注']}" if best["标注"] else "") + (f"；按需求 {need:g} 件，总价差 {r2(gap * need)} 元" if need else ""))
    return {"结论": conclusion, "年化资金成本%": rate, "需求量": need, "排序": rows}


def _cell(v) -> str:
    return (f"{v:g}" if v == int(v) else f"{v:.2f}") if isinstance(v, float) else str(v)


def render(res: dict) -> str:
    table = [[_cell(r[c]) for c in COLS] for r in res["排序"]]
    widths = [max(_w(c), *(_w(row[i]) for row in table)) + 2 for i, c in enumerate(COLS)]
    lines = ["供应商同口径比价", "-" * 60, "结论：" + res["结论"], ""]
    lines += ["".join(pad(v, w) for v, w in zip(row, widths)).rstrip() for row in [COLS] + table]
    return "\n".join(lines + ["", "到手单价 = 含税单价 × (1 - 返点) + 运费 - 账期价值/件；排序仅看到手单价，起订量与备注请人工复核。"])


def _raises(fn, *args) -> bool:
    try: fn(*args); return False
    except ValueError: return True


def _self_test() -> int:
    res = []

    def check(name, ok, msg=""):
        res.append(bool(ok)); print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {msg}" if msg else ""))

    a = parse_supplier(["甲", "报价=10", "含税=否", "税率=13", "运费=0.5", "起订量=500", "账期=30"])
    b = parse_supplier(["乙", "报价=11.2", "含税=是", "起订量=3000", "返点=2"])
    check("不含税补税：10 × 1.13 = 11.3", r2(a["报价"] * 1.13) == 11.3)
    out = compare([a, b], need=2000, rate=8)
    rows = {r["名称"]: r for r in out["排序"]}
    check("甲 到手 = 11.3 + 0.5 - 11.3×8%×30/365", rows["甲"]["到手单价"] == r2(11.3 + 0.5 - 11.3 * 0.08 * 30 / 365), str(rows["甲"]["到手单价"]))
    check("乙 到手 = 11.2 × 0.98", rows["乙"]["到手单价"] == r2(11.2 * 0.98), str(rows["乙"]["到手单价"]))
    check("乙 更便宜排第一", out["排序"][0]["名称"] == "乙")
    check("乙 起订量 3000 > 需求 2000 被标注", "起订量" in rows["乙"]["标注"])
    check("结论含总价差", "总价差" in out["结论"])
    check("有账期无 rate 报错", _raises(compare, [a, b], 2000, None))
    check("未知键报错", _raises(parse_supplier, ["丙", "价格=9"]))
    check("只有一家报错", _raises(compare, [a], None, 8))
    check("无账期无需 rate", compare([b, parse_supplier(["丙", "报价=10.9"])])["排序"][0]["名称"] == "丙")
    fails = res.count(False)
    print("全部通过" if fails == 0 else f"{fails} 项失败"); return 0 if fails == 0 else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--supplier", nargs="+", action="append", metavar="项", help="名称 报价=.. 含税=是/否 税率=.. 运费=.. 起订量=.. 账期=.. 返点=.. 备注=..（可多次）")
    p.add_argument("--need", type=float, help="本次需求件数，用来对照起订量与算总价差")
    p.add_argument("--rate", type=float, help="年化资金成本%%；不填读口径记录「资金成本（年化%%）」")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    p.add_argument("--self-test", action="store_true", help="运行内置自检")
    a = p.parse_args(argv)
    if a.self_test: return _self_test()
    if not a.supplier: p.print_help(); return 1
    rate = a.rate if a.rate is not None else _num_in(koujing_value("资金成本（年化%）"))
    try: res = compare([parse_supplier(t) for t in a.supplier], a.need, rate)
    except ValueError as e: print(f"[错误] {e}"); return EXIT_NEED_INPUT
    print(json.dumps(res, ensure_ascii=False, indent=2) if a.json else render(res)); return 0


if __name__ == "__main__": sys.exit(main())
