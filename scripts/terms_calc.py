#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
条款测算 —— 把供应商合同里的三类条款算成钱：返点、账期、价保。

零依赖，自营口径为主（采销向供应商采购）；POP 场景把「供应商」换成合作商家同样可用。

用法:
  python terms_calc.py rebate --cost 100 --volume 400000 --tiers "100000:2,300000:3,500000:5" [--mode 全额|累进]
      返点阶梯 -> 适用返点率、返点金额、到手单价、距下一档还差多少
  python terms_calc.py payterm --amount 500000 --days 60 [--rate 8] [--alt-days 0 --alt-discount 1.5]
      账期值多少钱 -> 资金占用价值、折算成相当于降价几个点；给了备选方案时比较两方案
  python terms_calc.py priceguard --old-price 120 --new-price 110 --stock 1500 [--share 100]
      价保分摊 -> 单件差价、总差价、供应商承担、我方承担
  python terms_calc.py --self-test

口径:
  --tiers 写「门槛金额:返点%」，逗号分隔；全额 = 达到哪一档整单按该档返，累进 = 分段各按各档返。
  --rate 年化资金成本%：不填则读 references/口径记录.md 的「资金成本（年化%）」，未确认则报错并提示先问使用者。
  --share 供应商承担比例%：不填则读口径记录「价保条款（谁承担降价成本）」里的数字，否则必须填。
  任何参数都可覆盖，结果仅供谈判准备，以合同原文为准。
"""
from __future__ import annotations
import argparse, json, os, re, sys
from decimal import Decimal, ROUND_HALF_UP

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: from records import koujing_value
except Exception:  # 没有 records.py 时照常可用
    def koujing_value(key, root=None):
        return None

EXIT_NEED_INPUT = 2


def r2(x):
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _num_in(text):
    """从「8%」「年化 8 个点」里取第一个数字。"""
    m = re.search(r"-?\d+(?:\.\d+)?", text or "")
    return float(m.group()) if m else None


def parse_tiers(s: str) -> list[tuple[float, float]]:
    tiers = []
    for part in filter(None, (p.strip() for p in s.split(","))):
        if ":" not in part: raise ValueError(f"阶梯「{part}」格式应为 门槛金额:返点%")
        th, rate = map(float, part.split(":", 1))
        if th < 0 or not 0 <= rate <= 100: raise ValueError(f"阶梯「{part}」门槛需 >= 0，返点需在 0-100")
        tiers.append((th, rate))
    if not tiers: raise ValueError("至少一档阶梯")
    return sorted(tiers)


def calc_rebate(cost, volume, tiers, mode="全额") -> dict:
    if cost < 0 or volume <= 0: raise ValueError("成本不能为负，采购额必须大于 0")
    reached = [t for t in tiers if t[0] <= volume]
    tier_hit = reached[-1][0] if reached else None
    if mode == "全额":
        rate = reached[-1][1] if reached else 0.0
        rebate = volume * rate / 100
    elif mode == "累进":
        rebate = 0.0
        for i, (th, rt) in enumerate(reached):
            upper = tiers[i + 1][0] if i + 1 < len(tiers) else volume
            rebate += max(min(volume, upper) - th, 0) * rt / 100
        rate = rebate / volume * 100
    else: raise ValueError("mode 只能是 全额 或 累进")
    eff = rebate / volume * 100
    out = {"模式": mode, "采购额": r2(volume), "适用档门槛": tier_hit, "适用返点率%": r2(rate), "返点金额": r2(rebate),
           "有效返点率%": r2(eff), "单件成本": r2(cost), "到手单价": r2(cost * (1 - eff / 100))}
    nxt = next((t for t in tiers if t[0] > volume), None)
    if nxt:
        gap = nxt[0] - volume
        extra = nxt[0] * nxt[1] / 100 - rebate if mode == "全额" else gap * nxt[1] / 100
        out["下一档"] = {"门槛": nxt[0], "返点率%": nxt[1], "还差采购额": r2(gap), "补到下一档多得返点": r2(extra)}
    return out


def calc_payterm(amount, days, rate, alt_days=None, alt_discount=None) -> dict:
    if amount <= 0 or days < 0 or rate < 0: raise ValueError("采购额需 > 0，账期天数与资金成本不能为负")
    value = amount * rate / 100 * days / 365
    out = {"采购额": r2(amount), "账期天数": days, "年化资金成本%": rate, "账期价值": r2(value), "相当于降价%": r2(rate * days / 365)}
    if alt_days is not None or alt_discount is not None:
        ad, disc = alt_days or 0.0, alt_discount or 0.0
        alt = amount * disc / 100 + amount * rate / 100 * ad / 365
        out["备选方案"] = {"账期天数": ad, "折扣%": disc, "合计价值": r2(alt),
                       "更优": "备选方案" if alt > value else ("两者相当" if abs(alt - value) < 0.005 else "原方案"), "差额": r2(abs(alt - value))}
    return out


def calc_priceguard(old_price, new_price, stock, share) -> dict:
    if old_price <= 0 or new_price < 0 or stock < 0 or not 0 <= share <= 100: raise ValueError("价格需 > 0，库存不能为负，承担比例在 0-100")
    diff = old_price - new_price
    if diff <= 0: return {"结论": "供货价未下调，无需价保", "单件差价": r2(diff)}
    total, sup = diff * stock, diff * stock * share / 100
    return {"单件差价": r2(diff), "降幅%": r2(diff / old_price * 100), "库存（含在途）": stock, "总差价": r2(total),
            "供应商承担比例%": share, "供应商应补": r2(sup), "我方自担": r2(total - sup),
            "自担后库存实际单价": r2(old_price - sup / stock) if stock else None}


def render(title: str, d: dict) -> str:
    lines = [title, "-" * 40]
    for k, v in d.items():
        if isinstance(v, dict): lines += [f"{k}："] + [f"  {kk}：{vv}" for kk, vv in v.items()]
        else: lines.append(f"{k}：{'—' if v is None else v}")
    return "\n".join(lines)


def _self_test() -> int:
    fails = 0

    def check(name, ok, msg=""):
        nonlocal fails
        fails += not ok
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {msg}" if msg else ""))

    def raises(name, fn, *a):
        try:
            fn(*a)
            check(name, False)
        except ValueError: check(name, True)

    tiers = parse_tiers("100000:2,300000:3,500000:5")
    r = calc_rebate(100, 400000, tiers, "全额")
    check("全额：40 万落在 30 万档 3%", r["适用返点率%"] == 3.0 and r["返点金额"] == 12000.0)
    check("全额：到手单价 97", r["到手单价"] == 97.0, str(r["到手单价"]))
    check("全额：距下一档差 10 万", r["下一档"]["还差采购额"] == 100000.0)
    check("全额：补到 50 万多得 13000", r["下一档"]["补到下一档多得返点"] == 13000.0, str(r["下一档"]))
    r = calc_rebate(100, 400000, tiers, "累进")
    check("累进：20 万×2% + 10 万×3% = 7000", r["返点金额"] == 7000.0, str(r["返点金额"]))
    r = calc_rebate(100, 50000, tiers)
    check("未达首档返点为 0", r["返点金额"] == 0.0 and r["适用档门槛"] is None)
    raises("阶梯格式错报错", parse_tiers, "100000-2")
    p = calc_payterm(500000, 60, 8)
    check("账期价值 = 50 万×8%×60/365", p["账期价值"] == r2(500000 * 0.08 * 60 / 365), str(p["账期价值"]))
    check("相当于降价 1.32%", p["相当于降价%"] == 1.32, str(p["相当于降价%"]))
    p = calc_payterm(500000, 60, 8, alt_days=0, alt_discount=1.5)
    check("现结折 1.5% 优于 60 天账期", p["备选方案"]["更优"] == "备选方案", str(p["备选方案"]))
    raises("采购额 0 报错", calc_payterm, 0, 60, 8)
    g = calc_priceguard(120, 110, 1500, 100)
    check("价保总差价 15000 全由供应商承担", g["总差价"] == 15000.0 and g["供应商应补"] == 15000.0 and g["我方自担"] == 0.0)
    g = calc_priceguard(120, 110, 1500, 50)
    check("五五分摊", g["供应商应补"] == 7500.0 and g["自担后库存实际单价"] == 115.0, str(g))
    check("涨价无需价保", "无需价保" in calc_priceguard(110, 120, 1500, 100)["结论"])
    check("数字取值：「年化 8%」-> 8", _num_in("年化 8%") == 8.0)
    print("全部通过" if fails == 0 else f"{fails} 项失败"); return int(fails > 0)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--self-test", action="store_true", help="运行内置自检")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    sub = p.add_subparsers(dest="cmd")
    a1 = sub.add_parser("rebate", help="返点阶梯 -> 到手成本")
    a1.add_argument("--cost", type=float, required=True, help="单件采购成本（含税）")
    a1.add_argument("--volume", type=float, required=True, help="本期预计采购额（元）")
    a1.add_argument("--tiers", required=True, help='阶梯 "门槛金额:返点%%,..."，如 "100000:2,300000:3"')
    a1.add_argument("--mode", default="全额", choices=["全额", "累进"], help="全额（默认）或 累进")
    a2 = sub.add_parser("payterm", help="账期值多少钱")
    a2.add_argument("--amount", type=float, required=True, help="采购额（元）")
    a2.add_argument("--days", type=float, required=True, help="账期天数")
    a2.add_argument("--rate", type=float, help="年化资金成本%%；不填读口径记录「资金成本（年化%%）」")
    a2.add_argument("--alt-days", type=float, help="备选方案账期天数（如现结填 0）")
    a2.add_argument("--alt-discount", type=float, help="备选方案折扣%%（如现结让 1.5 个点）")
    a3 = sub.add_parser("priceguard", help="价保分摊")
    a3.add_argument("--old-price", type=float, required=True, help="调整前供货价")
    a3.add_argument("--new-price", type=float, required=True, help="调整后供货价")
    a3.add_argument("--stock", type=float, required=True, help="库存件数（含在途）")
    a3.add_argument("--share", type=float, help="供应商承担比例%%；不填读口径记录「价保条款（谁承担降价成本）」")
    a = p.parse_args(argv)
    if a.self_test: return _self_test()
    if not a.cmd:
        p.print_help()
        return 1
    try:
        if a.cmd == "rebate": title, res = "返点测算", calc_rebate(a.cost, a.volume, parse_tiers(a.tiers), a.mode)
        elif a.cmd == "payterm":
            rate = a.rate if a.rate is not None else _num_in(koujing_value("资金成本（年化%）"))
            if rate is None:
                print("[缺口径] 年化资金成本未确认：请加 --rate，或先 records.py koujing set 资金成本（年化%） \"8\" --source 使用者口述"); return EXIT_NEED_INPUT
            title, res = "账期测算", calc_payterm(a.amount, a.days, rate, a.alt_days, a.alt_discount)
        else:
            share = a.share if a.share is not None else _num_in(koujing_value("价保条款（谁承担降价成本）"))
            if share is None:
                print("[缺口径] 价保分摊比例未确认：请加 --share，或先 records.py koujing set 价保条款（谁承担降价成本） \"供应商 100%\" --source 使用者口述"); return EXIT_NEED_INPUT
            title, res = "价保测算", calc_priceguard(a.old_price, a.new_price, a.stock, share)
    except ValueError as e:
        print(f"[错误] {e}"); return EXIT_NEED_INPUT
    print(json.dumps(res, ensure_ascii=False, indent=2) if a.json else render(title, res)); return 0


if __name__ == "__main__": sys.exit(main())
