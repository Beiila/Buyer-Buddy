#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
外观验收器（HTML / Excel / Word）—— 设计模式第 4 步「搭」与第 5 步「验」的外观部分。

规则来源：VoltAgent/awesome-design-md 的 design-md/apple/DESIGN.md（MIT，原文见 references/Apple-DESIGN.md），
中文规则见 references/09-视觉设计.md。本 skill 做出来的任何产出（HTML 看板 / 一页报告 / 小工具页面、xlsx 模板、docx 稿）
交付前都要通过本脚本。规则是固定的一部分：脚本里的色板、字号、圆角、Office 映射不随项目改；改规则的条件见 SKILL.md §1 铁律 4。
零依赖：xlsx / docx 直接读 zip 里的样式 XML，不需要 openpyxl / python-docx。

用法:
  python design_check.py check 看板.html             退出码 0 通过；2 有违规（逐条列出）；1 文件读不到
  python design_check.py check 复盘表.xlsx           同上，按扩展名自动选 HTML / Excel / Word 规则（.docx 亦然）
  python design_check.py template --out 看板.html    写出一份已通过验收的看板模板（单文件、无外部依赖）
  python design_check.py tokens                       打印色板 / 字号 / 圆角 / 间距（CSS 变量写法）
  python design_check.py --self-test
"""
from __future__ import annotations
import argparse, os, re, shutil, sys, tempfile, zipfile

sys.stdout.reconfigure(encoding="utf-8")

# ---------------------------------------------------------------- 规则（固定）
PALETTE = {
    "#1d1d1f": "墨色：标题、正文，也是唯一动作色（主按钮、链接、当前目录项、「最佳」实底标签）",
    "#333333": "墨色 80%：页脚、次要正文、表头、主按钮悬停", "#7a7a7a": "墨色 48%：说明文字",
    "#ffffff": "白：板块、左侧目录底、深底上的文字、按钮文字", "#cccccc": "深底上的次要文字",
    "#f5f5f7": "浅灰：页面底色、表头底、目录项悬停底", "#fafafc": "珠光面（珠光按钮）",
    "#f0f0f0": "软分隔线", "#e0e0e0": "细线（表头下线）",
    "#272729": "深色瓦片 1", "#2a2a2c": "深色瓦片 2", "#252527": "深色瓦片 3",
    "#000000": "纯黑：只用在全局导航条（看板模板用左侧目录，没有顶栏）",
    "#d2d2d7": "银边：板块、卡片、表格框、目录竖线、页脚上线的 1px 边；次按钮边；「最弱」描边标签",
}
WEIGHTS = {"300", "400", "600", "700", "normal", "bold", "inherit"}
RADII = {"0", "0px", "5px", "8px", "11px", "18px", "9999px", "980px", "50%", "100%"}
TYPE_SCALE = [  # 名称, 字号, 字重, 行高, 字距, 用途
    ("hero", "56px", "600", "1.07", "-0.28px", "首屏大标题"), ("display-lg", "40px", "600", "1.1", "0", "板块顶部的标题（h1）"),
    ("display-md", "34px", "600", "1.47", "-0.374px", "区块标题（h2）"), ("lead", "28px", "400", "1.14", "0.196px", "标题下的一句话"),
    ("tagline", "21px", "600", "1.19", "0.231px", "小标题（h3）"), ("body", "17px", "400", "1.47", "-0.374px", "正文（不是 16px）"),
    ("body-strong", "17px", "600", "1.24", "-0.374px", "正文加粗"), ("caption", "14px", "400", "1.43", "-0.224px", "说明、按钮小字"),
    ("fine-print", "12px", "400", "1.0", "-0.12px", "页脚小字、导航链接"),
]
SPACING = ["4px", "8px", "12px", "17px", "24px", "32px", "48px", "80px（区块上下）"]
NAMED_COLORS = ("red|green|blue|orange|yellow|purple|pink|gold|navy|teal|crimson|tomato|lime|aqua|cyan|magenta|"
                "brown|silver|gray|grey|maroon|olive|violet|indigo|coral|salmon|khaki|beige|ivory|lavender|turquoise")
COLOR_PROPS = ("color", "background", "background-color", "border", "border-color", "outline", "border-top", "border-bottom", "border-left", "border-right", "fill", "stroke")
# Excel / Word 用同一套色值；字体 = 字体栈里的系统中文字体（Windows 微软雅黑 / macOS 苹方），Latin 回落 Arial / Helvetica
OFFICE_FONTS = {"microsoft yahei", "微软雅黑", "pingfang sc", "苹方-简", "sf pro text", "sf pro display", "helvetica neue", "helvetica", "arial"}
OFFICE = {
    "font": "Microsoft YaHei", "ink": "1D1D1F", "ink80": "333333", "ink48": "7A7A7A", "canvas": "F5F5F7", "soft": "F0F0F0", "line": "E0E0E0", "white": "FFFFFF",
    # Excel：正文 11pt 墨色；表头 浅灰底 + 加粗 + 细线下边；分区行 软分隔灰；数据区不填色；好坏 加粗 + 「最佳」/ 不加粗 + 「最弱」
    "xlsx": {"body_pt": 11, "header_fill": "F5F5F7", "section_fill": "F0F0F0", "header_line": "E0E0E0"},
    # Word：正文 12.5pt（≈17px）行距 18.5pt（1.47）；标题墨色加粗（600→bold）、字距 -0.3pt；说明 10.5pt（14px）；页脚 9pt（12px）
    "docx": {"body_pt": 12.5, "line_pt": 18.5, "h1_pt": 26, "h2_pt": 16, "h3_pt": 12.5, "caption_pt": 10.5, "fine_pt": 9, "heading_spacing": -6},
}
OFFICE_EXT = (".xlsx", ".xlsm", ".docx")
_PALETTE6 = {k[1:].upper() for k in PALETTE}
_THEME_OK_XLSX = {"0", "1"}                 # Excel 主题 0 = 背景白、1 = 文字黑，其余（Office 蓝 / 橙）不许
_THEME_OK_DOCX = {"text1", "background1"}


class _Lint(list):
    """违规清单：need(条件, 消息) 条件不成立就记一条。"""

    def need(self, ok, msg: str) -> None:
        if not ok: self.append(msg)


# ---------------------------------------------------------------- 解析
def _decls(body: str) -> list[tuple[str, str]]:
    return [(p.strip().lower(), " ".join(v.strip().lower().split())) for p, v in (part.split(":", 1) for part in body.split(";") if ":" in part)]


def _resolve(val: str, vars_: dict[str, str]) -> str:
    for _ in range(4):
        m = re.search(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^)]*))?\)", val)
        if not m: break
        val = val[:m.start()] + vars_.get(m.group(1), m.group(2) or "") + val[m.end():]
    return val


def parse_css(html: str):
    """返回 (全部 CSS 文本, [(选择器, [(属性, 已解析 var 的值)])])。内联 style 作为选择器「内联 style」。"""
    css = re.sub(r"/\*.*?\*/", "", "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S | re.I)), flags=re.S)
    raw = [(sel.strip(), _decls(body)) for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]
    raw += [("内联 style", _decls(m.group(1) or m.group(2) or "")) for m in re.finditer(r"""\sstyle\s*=\s*(?:"([^"]*)"|'([^']*)')""", html, re.I)]
    vars_ = {p: v for _, decls in raw for p, v in decls if p.startswith("--")}
    return css, [(sel, [(p, _resolve(v, vars_)) for p, v in decls]) for sel, decls in raw]


def _colors(val: str) -> list[str]:
    found = ["#" + ("".join(c * 2 for c in h[1:4]) if len(h) in (4, 5) else h[1:7]) for h in re.findall(r"#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b", val)]
    return found + ["#%02x%02x%02x" % tuple(min(int(x), 255) for x in rgb) for rgb in re.findall(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", val)]


def _merged(blocks, tag: str) -> dict[str, str]:
    """选择器命中某标签（可带 .class / :pseudo）的全部声明，后者覆盖前者。"""
    out: dict[str, str] = {}
    for sel, decls in blocks:
        if any(re.fullmatch(rf"{tag}(\.[\w-]+|:[\w-]+)*", s.strip()) for s in sel.split(",")): out.update(decls)
    return out


def _lh_ok(lh: str, font_px: float = 17.0) -> bool:
    try: return (float(lh[:-2]) / font_px if lh.endswith("px") else float(lh)) >= 1.47 - 1e-6
    except ValueError: return lh in ("normal", "inherit")


# ---------------------------------------------------------------- 检查
def check_html(html: str) -> tuple[list[str], list[str]]:
    """返回 (违规清单, 提示清单)。违规为空即通过。"""
    errs, tips = _Lint(), _Lint()
    css, blocks = parse_css(html)
    if not blocks: return ["没有 <style> 也没有内联样式：HTML 必须自带样式，单文件交付"], tips
    errs += [f"引用了外部资源 {m.group(2)}（<{m.group(1).lower()}>）：HTML 必须单文件、无外部依赖，字体用系统字体栈"
             for m in re.finditer(r"""<(link|script)\b[^>]*?(?:href|src)\s*=\s*["'](?:https?:)?//([^"'/]+)""", html, re.I)]
    errs.need(not re.search(r"(linear|radial|conic)-gradient\(", css), "用了渐变：不加装饰渐变，底色只用纯色（白 / #f5f5f7 / 深色瓦片）")
    bad_colors: dict[str, str] = {}
    for sel, decls in blocks:
        shot = "product-shot" in sel
        for prop, val in decls:
            if prop.startswith("--"): continue
            errs.need(prop not in ("box-shadow", "text-shadow") or val == "none" or shot, f"「{sel}」用了 {prop}：界面不加阴影，唯一的投影只给产品图（.product-shot）")
            errs.need(prop != "filter" or "drop-shadow" not in val or shot, f"「{sel}」用了 drop-shadow：界面不加阴影，唯一的投影只给产品图（.product-shot）")
            errs.need(prop != "font-weight" or val in WEIGHTS, f"「{sel}」font-weight {val}：字重只有 300 / 400 / 600 / 700，没有 500，标题用 600")
            if prop == "font":
                errs += [f"「{sel}」font 简写里的字重 {w}：字重只有 300 / 400 / 600 / 700" for w in re.findall(r"(?<![\d.#])(\d{3})(?![\d.%a-z])", val) if w not in WEIGHTS]
            if prop.startswith("border") and "radius" in prop:
                errs += [f"「{sel}」圆角 {tok}：只用 0 / 5px / 8px / 11px / 18px / 9999px（胶囊），不混用" for tok in val.split() if tok not in RADII]
            for c in _colors(val):
                if c not in PALETTE: bad_colors.setdefault(c, sel)
            m = re.search(rf"(?:^|[\s,:(])({NAMED_COLORS})\b", val)
            errs.need(not (m and prop in COLOR_PROPS), f"「{sel}」用了颜色名 {m.group(1) if m else ''}：只能用 Apple 色板里的色值（09 §1）")
    errs += [f"颜色 {c}（「{sel}」）不在色板：白银配色只有墨色 / 灰 / 白 / 银边 #d2d2d7 / 深色瓦片，没有蓝、没有红绿（09 §1）" for c, sel in bad_colors.items()]

    body = _merged(blocks, "body")
    if not body: errs.append("没有 body 样式：正文要 17px、行高 1.47、系统字体栈")
    else:
        errs.need(body.get("font-size") == "17px", f"正文字号 {body.get('font-size', '未设置')}：正文固定 17px（不是 16px）")
        lh = body.get("line-height")
        errs.need(lh is not None, "正文没设行高：正文行高 1.47")
        errs.need(lh is None or _lh_ok(lh), f"正文行高 {lh}：正文行高不低于 1.47")
        errs.need(any(k in body.get("font-family", "") for k in ("-apple-system", "sf pro", "system-ui")), "正文字体栈缺 system-ui / -apple-system / SF Pro：按 09 §2 的字体栈写，不引外部字体")
    for tag in ("p", "li", "td"):
        lh = _merged(blocks, tag).get("line-height")
        errs.need(lh is None or _lh_ok(lh), f"「{tag}」行高 {lh}：正文行高不低于 1.47")
    if re.search(r"<h1\b", html, re.I):
        h1 = _merged(blocks, "h1")
        errs.need(h1.get("font-weight") == "600", f"h1 字重 {h1.get('font-weight', '未设置')}：标题固定 600")
        errs.need(h1.get("letter-spacing", "").startswith("-"), f"h1 字距 {h1.get('letter-spacing', '未设置')}：标题收紧字距（负值，如 -0.28px）")
    if re.search(r"<h2\b", html, re.I):
        h2 = _merged(blocks, "h2")
        errs.need(h2.get("font-weight", "600") == "600", f"h2 字重 {h2.get('font-weight')}：标题固定 600")
        ls = h2.get("letter-spacing", "0")
        errs.need(ls in ("0", "0px", "normal") or ls.startswith("-"), f"h2 字距 {ls}：标题字距只能为 0 或负值")
    errs.need(not re.search(r"<a\b", html, re.I) or "color" in _merged(blocks, "a"), "链接没设颜色，会显示浏览器默认蓝：可点的东西只用墨色 #1d1d1f（深底上白），a 要显式写 color（09 §1）")
    errs += [f"「{sel}」按钮圆角 {v}：主按钮是胶囊（9999px），工具按钮 8px" for sel, decls in blocks if re.search(r"\.btn|button", sel)
             for p, v in decls if p == "border-radius" and v not in ("9999px", "980px", "8px", "50%")]

    markup = re.sub(r"<(style|script)[^>]*>.*?</\1>", "", html, flags=re.S | re.I)
    sections = len(re.findall(r"<section\b", markup, re.I))
    if sections >= 2:
        errs.need(re.search(r"<aside\b", markup, re.I), f"页面有 {sections} 个区块却没有左侧目录（<aside class=\"toc\">）：HTML 版式固定为左侧目录 + 右侧圆角板块（09 §5）")
        errs.need(any(p == "border-radius" and v == "18px" for sel, decls in blocks if re.search(r"\.panel\b|(^|[\s,>])section\b", sel) for p, v in decls),
                  "右侧板块没有 18px 圆角：每个区块（<section class=\"panel\">）是一张 18px 圆角卡（09 §3、§5）")

    tips.need("@media" in css, "没有 @media 断点：建议至少 1068px / 833px / 640px 三档")
    wide = [m for m in re.findall(r"max-width\s*:\s*(\d+)px", css) if int(m) > 1440]
    tips.need(not wide, f"max-width {wide[0] if wide else ''}px 超过 1440px：内容宽度文字 980px、网格 1440px 锁定")
    tips.need(":active" in css and "scale(0.95)" in css, "按钮没有按下态 transform: scale(0.95)：这是全站统一的微交互")
    tips.need("transition" in css, "状态切换没有过渡：按钮、链接、表格行加 transition 0.3s cubic-bezier(0.4, 0, 0.6, 1)，切换要平滑（09 §3）")
    tips.need(not re.search(r"""href\s*=\s*["']#""", html) or "scroll-behavior: smooth" in css, "有锚点链接但没有 scroll-behavior: smooth：锚点跳转要平滑滚动（09 §3）")
    return list(errs), list(tips)


def report(path: str, errs: list[str], tips: list[str]) -> None:
    print(f"外观验收：{path}")
    for line in [f"  [FAIL] {e}" for e in errs] + [f"  [提示] {t}" for t in tips]: print(line)
    print(f"结论：{len(errs)} 处违规。规则见 references/09-视觉设计.md；规则固定，改规则的条件见 SKILL.md §1 铁律 4" if errs else "结论：通过（外观符合 Apple DESIGN.md）")


# ---------------------------------------------------------------- Excel / Word 检查（读 zip 里的 XML，零依赖）
def _hex_err(label: str, hexes: list[str], errs: list, where: str) -> None:
    errs += [f"{label}用了色板外颜色 #{c.lower()}（{where}）" for c in sorted({h[-6:].upper() for h in hexes} - _PALETTE6)]


def _check_xlsx(styles: str, errs: _Lint) -> None:
    # <colors><indexedColors> 是 Excel 的旧版 56 色定义表（openpyxl 有时整块写出），不是用色；用色走 indexed="N" 属性，另行拦
    styles = re.sub(r"<colors>.*?</colors>", "", styles, flags=re.S)
    fonts = re.search(r"<fonts\b[^>]*>(.*?)</fonts>", styles, re.S)
    errs += [f"Excel 字体「{n}」不是系统字体（用 {OFFICE['font']}）" for n in sorted(set(re.findall(r'<name val="([^"]+)"', fonts.group(1) if fonts else ""))) if n.lower() not in OFFICE_FONTS]
    _hex_err("Excel ", re.findall(r'rgb="([0-9A-Fa-f]{6,8})"', styles), errs, "填充 / 字色 / 边框")
    errs += [f"Excel 用了 Office 主题色 theme={t}（主题蓝 / 橙），应写色板里的色值" for t in sorted(set(re.findall(r'theme="(\d+)"', styles)) - _THEME_OK_XLSX)]
    errs.need(not re.search(r'indexed="\d+"', styles), "Excel 用了索引色，应写色板里的色值")
    errs.need("<gradientFill" not in styles, "Excel 用了渐变填充")


def _docx_scopes(document: str, styles: str) -> list[tuple[str, str, bool]]:
    """返回 (名字, XML, 是否默认正文样式)。只看文档正文 + 实际用到的样式（含 basedOn 链）+ docDefaults。"""
    blocks, default_para = {}, ""
    for m in re.finditer(r"<w:style\b([^>]*)>(.*?)</w:style>", styles, re.S):
        sid = re.search(r'w:styleId="([^"]+)"', m.group(1))
        if sid:
            blocks[sid.group(1)] = m.group(2)
            if 'w:default="1"' in m.group(1) and 'w:type="paragraph"' in m.group(1): default_para = sid.group(1)
    queue = set(re.findall(r'<w:(?:pStyle|rStyle|tblStyle) w:val="([^"]+)"', document)) | ({default_para} - {""})
    seen: set[str] = set()
    while queue:
        sid = queue.pop()
        if sid in seen or sid not in blocks: continue
        seen.add(sid)
        based = re.search(r'<w:basedOn w:val="([^"]+)"', blocks[sid])
        if based: queue.add(based.group(1))
    scopes = [("Word 正文", document, False)]
    for sid in sorted(seen):
        name = re.search(r'<w:name w:val="([^"]+)"', blocks[sid])
        scopes.append((f"Word 样式「{name.group(1) if name else sid}」", blocks[sid], sid == default_para))
    dd = re.search(r"<w:docDefaults>(.*?)</w:docDefaults>", styles, re.S)
    return scopes + ([("Word docDefaults", dd.group(1), False)] if dd else [])


def _check_docx(document: str, styles: str, errs: _Lint) -> None:
    body_pt, font = OFFICE["docx"]["body_pt"], OFFICE["font"]
    for label, xml, is_default in _docx_scopes(document, styles):
        _hex_err(label, re.findall(r'<w:color\b[^>]*w:val="([0-9A-Fa-f]{6})"', xml), errs, "字色")
        _hex_err(label, re.findall(r'<w:shd\b[^>]*w:fill="([0-9A-Fa-f]{6})"', xml), errs, "底纹")
        _hex_err(label, re.findall(r'<w:(?:top|left|bottom|right|insideH|insideV|bar|between|bdr)\b[^>]*w:color="([0-9A-Fa-f]{6})"', xml), errs, "边框")
        errs += [f"{label}用了 Office 主题色 {t}（主题蓝 / 橙），应写色板里的色值" for t in sorted(set(re.findall(r'w:themeColor="([^"]+)"', xml)) - _THEME_OK_DOCX)]
        errs.need(not re.search(r'w:themeFill="', xml), f"{label}用了主题底纹，应写色板里的色值")
        errs.need("<w:highlight" not in xml, f"{label}用了荧光笔，不许")
        if label == "Word docDefaults": continue
        errs += [f"{label}字体「{n}」不是系统字体（用 {font}）" for n in sorted(set(re.findall(r'w:(?:ascii|hAnsi)="([^"]+)"', xml))) if n.lower() not in OFFICE_FONTS]
        errs.need(not re.search(r'w:(?:ascii|hAnsi|eastAsia)Theme="', xml), f"{label}字体走 Office 主题（Calibri），应显式写 {font}")
        if is_default:
            errs.need(re.search(r'w:ascii="', xml), f"{label}未显式设字体（应为 {font}）")
            errs.need(re.search(r'w:eastAsia="', xml), f"{label}未设中文字体 eastAsia（应为 {font}）")
            sz = re.search(r'<w:sz w:val="(\d+)"', xml)
            errs.need(sz, f"{label}未设字号（正文应 {body_pt}pt ≈ 17px）")
            errs.need(not sz or int(sz.group(1)) == int(body_pt * 2), f"{label}正文 {int(sz.group(1)) / 2 if sz else 0:g}pt，应 {body_pt}pt（≈17px）")


def check_office(path: str) -> tuple[list[str], list[str]]:
    """xlsx / docx 外观：色值只在色板内、不走 Office 主题色、字体为系统字体、Word 正文 12.5pt。"""
    errs = _Lint()
    try: zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e: return [f"不是合法的 xlsx / docx（zip 打不开）：{e}"], []
    with zf:
        names = set(zf.namelist())
        read = lambda n: zf.read(n).decode("utf-8", "replace") if n in names else ""  # noqa: E731
        if "xl/styles.xml" in names: _check_xlsx(read("xl/styles.xml"), errs)
        elif "word/document.xml" in names: _check_docx(read("word/document.xml"), read("word/styles.xml"), errs)
        else: errs.append("既不是 xlsx 也不是 docx（zip 里没有 xl/styles.xml 或 word/document.xml）")
    return list(errs), []


def check_file(path: str) -> tuple[list[str], list[str]]:
    """按扩展名选规则：.html/.htm 走 check_html，.xlsx/.docx 走 check_office。"""
    if os.path.splitext(path)[1].lower() in OFFICE_EXT: return check_office(path)
    with open(path, encoding="utf-8") as fh: return check_html(fh.read())


# ---------------------------------------------------------------- 看板模板
TEMPLATE_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>看板模板</title>
<style>
/* 外观铁规：Apple DESIGN.md（references/09-视觉设计.md）。白银配色（白卡、银边、墨色为唯一动作色，没有蓝）；版式固定：左侧目录 + 右侧圆角板块。
   只改 <aside> 里的目录文字与 <main> 里的文字与数字，不改本段样式；交付前跑 python scripts/design_check.py check 本文件 */
:root {
  --silver: #d2d2d7; --ink: #1d1d1f; --ink-80: #333333; --ink-48: #7a7a7a; --muted-on-dark: #cccccc;
  --hairline: #e0e0e0; --divider: #f0f0f0; --canvas: #ffffff; --parchment: #f5f5f7; --pearl: #fafafc;
  --tile: #272729; --tile-2: #2a2a2c; --black: #000000; --chip: #d2d2d7;
  --r-sm: 8px; --r-md: 11px; --r-lg: 18px; --pill: 9999px; --ease: cubic-bezier(0.4, 0, 0.6, 1); --dur: 0.3s;
  --s-1: 8px; --s-2: 12px; --s-3: 17px; --s-4: 24px; --s-5: 32px; --s-6: 48px; --toc: 260px;
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
html { scroll-behavior: smooth; }
body {
  font-family: "SF Pro Text", "SF Pro Display", system-ui, -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", Inter, "Helvetica Neue", Arial, sans-serif;
  font-size: 17px; font-weight: 400; line-height: 1.47; letter-spacing: -0.374px; color: var(--ink); background: var(--parchment); -webkit-font-smoothing: antialiased;
}
h1, h2, h3 { margin: 0; }
h1 { font-size: 40px; font-weight: 600; line-height: 1.1; letter-spacing: -0.28px; }
h2 { font-size: 34px; font-weight: 600; line-height: 1.47; letter-spacing: -0.374px; }
h3 { font-size: 21px; font-weight: 600; line-height: 1.19; letter-spacing: 0.231px; }
p { margin: 0 0 var(--s-3); }
ol, ul { margin: 0; padding-left: var(--s-4); }
li { margin: 0 0 var(--s-1); }
.lead { font-size: 28px; font-weight: 400; line-height: 1.14; letter-spacing: 0.196px; color: var(--ink-80); }
.caption { font-size: 14px; line-height: 1.43; letter-spacing: -0.224px; color: var(--ink-48); }
.fine { font-size: 12px; line-height: 1.43; letter-spacing: -0.12px; color: var(--ink-80); }
a { color: var(--ink); text-decoration: none; transition: color var(--dur) var(--ease), opacity var(--dur) var(--ease); }
a:hover { text-decoration: underline; }
.mt-4 { margin-top: var(--s-4); }
.mt-5 { margin-top: var(--s-5); }
.center { text-align: center; }
/* 版式：左侧目录吸顶满高；右侧每个区块一张白底、1px 银边、18px 圆角、无投影的卡；页面底色 #f5f5f7 通到两边 */
.layout { display: grid; grid-template-columns: var(--toc) minmax(0, 1fr); min-height: 100vh; }
.toc { position: sticky; top: 0; height: 100vh; overflow-y: auto; background: var(--canvas); border-right: 1px solid var(--silver); padding: var(--s-5) var(--s-4); display: flex; flex-direction: column; gap: var(--s-4); }
.toc .brand { display: block; font-size: 17px; font-weight: 600; line-height: 1.24; letter-spacing: -0.374px; color: var(--ink); }
.toc .brand:hover { text-decoration: none; color: var(--ink-80); }
.toc .caption { margin: calc(-1 * var(--s-3)) 0 0; }
.toc nav ol { list-style: none; padding: 0; margin: 0; }
.toc nav li { margin: 0; }
.toc nav a { display: block; padding: var(--s-1) var(--s-2); border-radius: var(--r-sm); font-size: 14px; line-height: 1.43; letter-spacing: -0.224px; color: var(--ink-80); transition: color var(--dur) var(--ease), background-color var(--dur) var(--ease); }
.toc nav a:hover { background: var(--parchment); text-decoration: none; }
.toc nav a.current { color: var(--ink); font-weight: 600; background: var(--divider); }
.toc .foot { margin-top: auto; }
.content { padding: var(--s-5) var(--s-6); max-width: 1076px; }
.panel { background: var(--canvas); border: 1px solid var(--silver); border-radius: var(--r-lg); padding: var(--s-5); }
.panel + .panel { margin-top: var(--s-4); }
.panel-dark { background: var(--tile); border-color: var(--tile); color: var(--canvas); }
.panel-dark .caption, .panel-dark .lead { color: var(--muted-on-dark); }
.panel-dark a { color: var(--canvas); }
/* 按钮：主按钮 = 墨色胶囊；次按钮 = 透明胶囊银边；工具按钮 = 墨色 8px。按下 scale(0.95)；所有状态切换 0.3s 平滑过渡 */
.btn { display: inline-block; background: var(--ink); color: var(--canvas); font-size: 17px; line-height: 1.47; padding: 11px 22px; border-radius: var(--pill); border: 1px solid var(--ink); min-height: 44px;
  transition: background-color var(--dur) var(--ease), color var(--dur) var(--ease), border-color var(--dur) var(--ease), transform var(--dur) var(--ease); }
.btn:hover { background: var(--ink-80); border-color: var(--ink-80); text-decoration: none; }
.btn:active { transform: scale(0.95); }
.btn-ghost { background: transparent; color: var(--ink); border-color: var(--silver); }
.btn-ghost:hover { background: var(--parchment); border-color: var(--silver); color: var(--ink); }
.btn-utility { display: inline-block; background: var(--ink); color: var(--canvas); font-size: 14px; line-height: 1.29; letter-spacing: -0.224px; padding: 8px 15px; border-radius: var(--r-sm); transition: background-color var(--dur) var(--ease), transform var(--dur) var(--ease); }
.btn-utility:hover { background: var(--ink-80); text-decoration: none; }
.btn-utility:active { transform: scale(0.95); }
.actions { display: flex; gap: var(--s-2); justify-content: center; flex-wrap: wrap; margin-top: var(--s-4); }
/* KPI 卡：白底银边 18px 圆角无投影；深色板块里用 #2a2a2c */
.cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: var(--s-4); }
.card { background: var(--canvas); border: 1px solid var(--silver); border-radius: var(--r-lg); padding: var(--s-4); }
.panel-dark .card { background: var(--tile-2); border-color: var(--tile-2); }
.card .kpi { font-size: 40px; font-weight: 600; line-height: 1.1; letter-spacing: -0.28px; font-variant-numeric: tabular-nums; }
.card .delta { font-size: 17px; font-weight: 600; line-height: 1.24; letter-spacing: -0.374px; margin-top: var(--s-1); }
.card .label { font-size: 14px; line-height: 1.43; letter-spacing: -0.224px; color: var(--ink-48); margin-top: var(--s-1); }
.panel-dark .card .label { color: var(--muted-on-dark); }
/* 表：18px 圆角细线框、表头浅灰、细线分行、数字右对齐。好坏不用红绿也不用蓝：最好的一行加粗 + 实底墨色胶囊「最佳」，最差的一行描边胶囊「最弱」 */
.table-card { margin-top: var(--s-4); background: var(--canvas); border: 1px solid var(--silver); border-radius: var(--r-lg); overflow: hidden; }
table { width: 100%; border-collapse: collapse; }
th, td { padding: var(--s-2) var(--s-3); text-align: left; vertical-align: top; }
th { font-weight: 600; letter-spacing: -0.374px; background: var(--parchment); border-bottom: 1px solid var(--hairline); color: var(--ink-80); }
td { border-bottom: 1px solid var(--divider); }
tbody tr { transition: background-color var(--dur) var(--ease); }
tbody tr:hover { background: var(--pearl); }
tbody tr:last-child td { border-bottom: 0; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
tr.best td { font-weight: 600; }
tr.worst td { font-weight: 400; }
.tag { display: inline-block; font-size: 12px; line-height: 1.0; letter-spacing: -0.12px; padding: 4px 9px; border-radius: var(--pill); border: 1px solid var(--ink); margin-left: var(--s-1); vertical-align: middle; }
.tag-best { background: var(--ink); color: var(--canvas); }
.tag-worst { background: var(--canvas); color: var(--ink); border-color: var(--silver); }
.product-shot img { display: block; max-width: 100%; border-radius: var(--r-sm); box-shadow: rgba(0, 0, 0, 0.22) 3px 5px 30px 0; } /* 唯一允许的投影：产品图 */
.footer { margin-top: var(--s-4); padding-top: var(--s-4); border-top: 1px solid var(--silver); }
.footer p { margin: 0; }
/* 切换动效：首屏以下的板块进入视口时淡入上移 12px（脚本加 .in）；无脚本、打印、系统关闭动效时直接显示 */
.js .reveal { opacity: 0; transform: translateY(12px); transition: opacity 0.6s var(--ease), transform 0.6s var(--ease); }
.js .reveal.in { opacity: 1; transform: none; }
@media print { .js .reveal { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) { html { scroll-behavior: auto; } *, *::before, *::after { transition-duration: 0.01ms !important; } .js .reveal { opacity: 1; transform: none; } }
@media (max-width: 1068px) { :root { --toc: 220px; } .content { padding: var(--s-4); } h1, .card .kpi { font-size: 34px; } .cards { grid-template-columns: repeat(2, 1fr); } }
@media (max-width: 833px) {
  .layout { grid-template-columns: 1fr; }
  .toc { position: static; height: auto; border-right: 0; border-bottom: 1px solid var(--silver); flex-direction: row; flex-wrap: wrap; align-items: center; gap: var(--s-2) var(--s-4); padding: var(--s-3) var(--s-4); }
  .toc .caption, .toc .foot { display: none; }
  .toc nav ol { display: flex; flex-wrap: wrap; gap: var(--s-1); }
  .panel { padding: var(--s-4); } h2 { font-size: 28px; } .lead { font-size: 24px; }
}
@media (max-width: 640px) { h1 { font-size: 28px; } .cards { grid-template-columns: 1fr; } .lead { font-size: 21px; } }
</style>
</head>
<body>
<div class="layout">
<aside class="toc">
  <a class="brand" href="#top">品类周看板</a>
  <p class="caption">2026 年第 50 周 · 自营</p>
  <nav aria-label="目录"><ol>
    <li><a class="current" href="#top">本周结论</a></li>
    <li><a href="#kpi">三个数</a></li>
    <li><a href="#detail">环比明细</a></li>
    <li><a href="#next">下一步三条</a></li>
  </ol></nav>
  <p class="fine foot">数据来源：商家后台导出</p>
</aside>
<main class="content">
  <section class="panel center" id="top">
    <p class="caption">2026 年第 50 周 · 自营 · 数据来源：商家后台导出</p>
    <h1>本周 GMV 12.8 万，环比 +11.3%</h1>
    <p class="lead mt-4">支付率拉动，退款率回落 1.1 pp；周转 38 天，高于 30 天目标。</p>
    <div class="actions"><a class="btn" href="#detail">看明细</a><a class="btn btn-ghost" href="#next">下一步</a></div>
  </section>
  <section class="panel panel-dark reveal" id="kpi">
    <h2 class="center">三个数</h2>
    <div class="cards mt-5">
      <div class="card"><div class="kpi">12.8 万</div><div class="delta">+11.3%</div><div class="label">GMV（实付口径）</div></div>
      <div class="card"><div class="kpi">5.1%</div><div class="delta">−1.1 pp</div><div class="label">退款率（含仅退款）</div></div>
      <div class="card"><div class="kpi">38 天</div><div class="delta">目标 30 天</div><div class="label">库存周转</div></div>
    </div>
  </section>
  <section class="panel reveal" id="detail">
    <h2>环比：支付率最强，周转最弱</h2>
    <div class="table-card"><table>
      <thead><tr><th>指标</th><th class="num">本周</th><th class="num">上周</th><th class="num">环比</th><th>判断</th></tr></thead>
      <tbody>
        <tr><td>GMV（万）</td><td class="num">12.8</td><td class="num">11.5</td><td class="num">+11.3%</td><td>达标</td></tr>
        <tr class="best"><td>支付率</td><td class="num">78.0%</td><td class="num">71.5%</td><td class="num">+6.5 pp</td><td>最强一环<span class="tag tag-best">最佳</span></td></tr>
        <tr><td>退款率</td><td class="num">5.1%</td><td class="num">6.2%</td><td class="num">−1.1 pp</td><td>回落</td></tr>
        <tr class="worst"><td>周转天数</td><td class="num">38</td><td class="num">35</td><td class="num">+3 天</td><td>高于目标<span class="tag tag-worst">最弱</span></td></tr>
      </tbody>
    </table></div>
    <p class="caption mt-4">率类指标的环比按百分点（pp）；只标最好与最差各一行（加粗 + 「最佳」/「最弱」），不着色。</p>
  </section>
  <section class="panel reveal" id="next">
    <h2>下一步三条</h2>
    <ol class="mt-4">
      <li>周转：对 3 个 SKU 做清仓价测算（scripts/pricing.py），本周内给出保本价。</li>
      <li>支付率：把本周的支付页改动固化进活动模板。</li>
      <li>退款：复查退款原因前三，下周复盘表单列。</li>
    </ol>
    <div class="actions"><a class="btn-utility" href="#top">回到顶部</a></div>
  </section>
  <footer class="footer">
    <p class="fine">口径：GMV 为实付口径，退款含仅退款（references/口径记录.md）。本页外观按 Apple DESIGN.md；验收：python scripts/design_check.py check 本文件。</p>
  </footer>
</main>
</div>
<script>
/* 切换动效：板块进入视口时淡入上移；左侧目录随滚动高亮当前板块。不支持 IntersectionObserver 或系统关闭动效时直接显示 */
document.documentElement.classList.add('js');
(function () {
  var items = document.querySelectorAll('.reveal'), byId = {};
  var links = document.querySelectorAll('.toc nav a[href^="#"]');
  links.forEach(function (l) { byId[l.getAttribute('href').slice(1)] = l; });
  function setCurrent(id) {
    if (!byId[id]) { return; }
    links.forEach(function (l) { l.classList.remove('current'); });
    byId[id].classList.add('current');
  }
  if (!('IntersectionObserver' in window) || matchMedia('(prefers-reduced-motion: reduce)').matches) {
    items.forEach(function (el) { el.classList.add('in'); }); return;
  }
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
  }, { threshold: 0.15 });
  items.forEach(function (el) {
    var r = el.getBoundingClientRect();
    if (r.top < window.innerHeight && r.bottom > 0) { el.classList.add('in'); } else { io.observe(el); }
  });
  var spy = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) { if (e.isIntersecting) { setCurrent(e.target.id); } });
  }, { rootMargin: '-40% 0px -55% 0px' });
  document.querySelectorAll('main section[id]').forEach(function (s) { spy.observe(s); });
})();
</script>
</body>
</html>
"""


def write_template(out: str, force: bool = False) -> str:
    if os.path.exists(out) and not force: raise FileExistsError(f"已存在：{out}（加 --force 覆盖）")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh: fh.write(TEMPLATE_HTML)
    return out


def print_tokens() -> None:
    x, d, ink = OFFICE["xlsx"], OFFICE["docx"], OFFICE["ink"].lower()
    print("/* Apple DESIGN.md 色板（只用这些） */", *[f"  {k}   {v}" for k, v in PALETTE.items()], sep="\n")
    print("\n/* 字号梯子：字号 / 字重 / 行高 / 字距 */", *[f"  {n:<12} {s:>5} / {w} / {lh:<5} / {ls:<9} {use}" for n, s, w, lh, ls, use in TYPE_SCALE], sep="\n")
    print("\n/* 圆角：0（页面底色）、5px、8px（工具按钮、目录项、图片内圆角）、11px（珠光按钮）、18px（板块、卡片、表格框）、9999px（胶囊按钮、chip、搜索框） */")
    print("/* 间距：" + " ".join(SPACING) + " */")
    print("/* 投影：只有 .product-shot img 的 rgba(0,0,0,0.22) 3px 5px 30px；其余一律无阴影、无渐变 */")
    print("\n/* Excel / Word 映射（同一套色值；design_check check 文件.xlsx|.docx 验） */")
    print(f"  字体 {OFFICE['font']}（系统中文字体；Latin 回落 Arial / Helvetica）；不走 Office 主题色、主题字体")
    print(f"  Excel：正文 {x['body_pt']}pt #{ink}；表头 #{x['header_fill'].lower()} 底 + 加粗 + 下线 #{x['header_line'].lower()}；"
          f"分区行 #{x['section_fill'].lower()}；数据区不填色；好坏 加粗 + 「最佳」/ 不加粗 + 「最弱」，不用红绿、不用蓝")
    print(f"  Word：正文 {d['body_pt']}pt（≈17px）行距 {d['line_pt']}pt；H1 {d['h1_pt']}pt / H2 {d['h2_pt']}pt / H3 {d['h3_pt']}pt 墨色加粗 字距 -0.3pt；"
          f"说明 {d['caption_pt']}pt #{OFFICE['ink48'].lower()}；页脚 {d['fine_pt']}pt #{OFFICE['ink80'].lower()}")


# ---------------------------------------------------------------- 自检
_BASE = ('<style>body{font-family:system-ui,-apple-system,sans-serif;font-size:17px;line-height:1.47}'
         'h1{font-weight:600;letter-spacing:-0.28px}a{color:#1d1d1f}%s</style><h1>x</h1><a href="#">y</a>%s')
# (名称, 追加的 CSS, 追加的 HTML, 期望出现的违规关键字；None = 应通过)
_HTML_CASES = [
    ("卡片投影", ".card{box-shadow:0 2px 8px rgba(0,0,0,.1)}", "", "阴影"), ("产品图投影放行", ".product-shot img{box-shadow:rgba(0,0,0,0.22) 3px 5px 30px}", "", None),
    ("渐变", ".hero{background:linear-gradient(#fff,#f5f5f7)}", "", "渐变"), ("字重 500", "p{font-weight:500}", "", "500"),
    ("色板外颜色", ".x{color:#ff9900}", "", "#ff9900"), ("蓝色被拦", ".x{color:#0066cc}", "", "#0066cc"),
    ("var 里的色板外颜色", ":root{--c:#c45500}.x{color:var(--c)}", "", "#c45500"), ("颜色名", ".x{color:red}", "", "颜色名"),
    ("圆角 12px", ".card{border-radius:12px}", "", "圆角"), ("rgb 色板外", ".x{background:rgb(35,47,62)}", "", "#232f3e"),
    ("外部字体被拦", "", '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter">', "外部资源"),
    ("内联阴影被拦", "", '<div style="box-shadow:0 0 4px #000"></div>', "内联 style"),
]
# (名称, 把最小合规页里的这段, 换成这段, 期望出现的违规关键字)
_EDIT_CASES = [
    ("链接未设色被拦", "a{color:#1d1d1f}", "", "默认蓝"), ("正文 16px 被拦", "font-size:17px", "font-size:16px", "17px"),
    ("行高 1.3 被拦", "line-height:1.47", "line-height:1.3", "1.47"), ("h1 700 被拦", "font-weight:600", "font-weight:700", "h1 字重"),
]
_XLSX_OK = ('<styleSheet><fonts><font><name val="Microsoft YaHei"/><sz val="11"/><color rgb="FF1D1D1F"/></font></fonts>'
            '<fills><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="solid"><fgColor rgb="00F5F5F7"/></patternFill></fill></fills>%s</styleSheet>')
_XLSX_CASES = [  # (名称, styles.xml 追加 / 替换, 期望关键字)
    ("Excel 黄底 #fff2cc 被拦", _XLSX_OK % '<dxfs><dxf><fill><patternFill><bgColor rgb="FFFFF2CC"/></patternFill></fill></dxf></dxfs>', "#fff2cc"),
    ("Excel Calibri 被拦", _XLSX_OK.replace("Microsoft YaHei", "Calibri") % "", "字体"),
    ("Excel 主题色被拦", _XLSX_OK % '<borders><border><top><color theme="4"/></top></border></borders>', "主题色"),
    ("Excel 渐变被拦", _XLSX_OK % '<fills><fill><gradientFill/></fill></fills>', "渐变"),
]
_DOC = '<w:document><w:body><w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>x</w:t></w:r></w:p>%s</w:body></w:document>'
_STY = ('<w:styles><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:asciiTheme="minorHAnsi"/></w:rPr></w:rPrDefault></w:docDefaults>'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:rPr>'
        '<w:rFonts w:ascii="Microsoft YaHei" w:hAnsi="Microsoft YaHei" w:eastAsia="Microsoft YaHei"/><w:color w:val="1D1D1F"/><w:sz w:val="%s"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:rPr>%s</w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Unused"><w:name w:val="Intense Quote"/><w:rPr><w:color w:val="4F81BD" w:themeColor="accent1"/></w:rPr></w:style></w:styles>')
_GOOD_H = '<w:b/><w:color w:val="1D1D1F"/><w:sz w:val="52"/><w:spacing w:val="-6"/>'
_DOCX_CASES = [  # (名称, document.xml 追加, 正文字号 half-pt, Heading1 rPr, 期望关键字们)
    ("Word 标题主题蓝被拦", "", "25", '<w:color w:val="2F5496" w:themeColor="accent1"/>', ("主题色", "#2f5496")),
    ("Word 正文 10.5pt 被拦", "", "21", _GOOD_H, ("12.5pt",)),
    ("Word 主题字体被拦", "", "25", _GOOD_H + '<w:rFonts w:asciiTheme="majorHAnsi"/>', ("主题（Calibri）",)),
    ("Word 正文里的橙字被拦", '<w:p><w:r><w:rPr><w:color w:val="C45500"/></w:rPr><w:t>y</w:t></w:r></w:p>', "25", _GOOD_H, ("#c45500",)),
    ("Word 表格主题底纹被拦", '<w:tbl><w:tblPr><w:tblStyle w:val="Unused"/></w:tblPr></w:tbl>', "25", _GOOD_H, ("#4f81bd",)),
]


def self_test() -> int:
    fails = 0

    def check(name, ok, msg=""):
        nonlocal fails
        fails += not ok
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {msg}" if msg else ""))

    def expect(name, errs, want):
        check(name, not errs if want is None else any(want in e for e in errs), "；".join(errs) or ("" if want is None else "未报错"))

    errs, tips = check_html(TEMPLATE_HTML)
    check("看板模板通过验收", not errs, "；".join(errs))
    check("看板模板无提示", not tips, "；".join(tips))
    expect("最小合规页通过", check_html(_BASE % ("", ""))[0], None)
    for name, css, extra, want in _HTML_CASES: expect(name, check_html(_BASE % (css, extra))[0], want)
    for name, old, new, want in _EDIT_CASES: expect(name, check_html(_BASE.replace(old, new) % ("", ""))[0], want)
    expect("无样式被拦", check_html("<p>没有样式</p>")[0], "单文件")
    no_toc = re.sub(r"<aside class=\"toc\">[\s\S]*?</aside>", "", TEMPLATE_HTML)
    flat = TEMPLATE_HTML.replace("border-radius: var(--r-lg); padding: var(--s-5); }", "border-radius: 0; padding: var(--s-5); }")
    assert no_toc != TEMPLATE_HTML and "<style>" in no_toc and flat != TEMPLATE_HTML
    expect("没有左侧目录被拦", check_html(no_toc)[0], "左侧目录")
    expect("板块无圆角被拦", check_html(flat)[0], "板块")

    tmp = tempfile.mkdtemp(prefix="design_check_")
    try:
        out = write_template(os.path.join(tmp, "看板.html"))
        check("template 写出后可再次通过", not check_html(open(out, encoding="utf-8").read())[0])
        try:
            write_template(out)
            check("已存在时不覆盖", False)
        except FileExistsError: check("已存在时不覆盖", True)

        def zipf(name, files):
            path = os.path.join(tmp, name)
            with zipfile.ZipFile(path, "w") as z:
                for n, t in files.items(): z.writestr(n, t)
            return path

        xlsx = lambda sty, name="ok.xlsx": check_office(zipf(name, {"xl/styles.xml": sty}))[0]  # noqa: E731
        docx = lambda dx, sz, h: check_office(zipf("bad.docx", {"word/document.xml": _DOC % dx, "word/styles.xml": _STY % (sz, h)}))[0]  # noqa: E731
        expect("Excel 合规样式通过", xlsx(_XLSX_OK % ""), None)
        expect("Excel 旧版索引色定义表不算用色", xlsx(_XLSX_OK % '<colors><indexedColors><rgbColor rgb="00FF0000"/></indexedColors></colors>'), None)
        for name, sty, want in _XLSX_CASES: expect(name, xlsx(sty), want)
        expect("Word 合规样式通过（未用到的主题色样式不计）", docx("", "25", _GOOD_H), None)
        for name, dx, sz, h, wants in _DOCX_CASES:
            errs = docx(dx, sz, h)
            check(name, all(any(w in e for e in errs) for w in wants), "；".join(errs) or "未报错")
        expect("非 zip 文件报「不是合法」", check_office(out)[0], "不是合法")
        check("check_file 按扩展名分流", check_file(out)[0] == [] and check_file(zipf("ok2.xlsx", {"xl/styles.xml": _XLSX_OK % ""}))[0] == [])
    finally: shutil.rmtree(tmp, ignore_errors=True)
    print("全部通过" if fails == 0 else f"{fails} 项失败"); return int(fails > 0)


# ---------------------------------------------------------------- 入口
def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--self-test" in argv: return self_test()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("check", help="验收一份 HTML / xlsx / docx 的外观").add_argument("file")
    t = sub.add_parser("template", help="写出已通过验收的看板模板")
    t.add_argument("--out", default="看板模板.html")
    t.add_argument("--force", action="store_true")
    sub.add_parser("tokens", help="打印色板 / 字号 / 圆角 / 间距")
    p.add_argument("--self-test", action="store_true", help="运行内置自检")
    a = p.parse_args(argv)
    if a.cmd == "check":
        try: errs, tips = check_file(a.file)
        except (OSError, UnicodeDecodeError) as e:
            print(f"读不到文件：{a.file if isinstance(e, FileNotFoundError) else e}"); return 1
        report(a.file, errs, tips)
        return 2 if errs else 0
    if a.cmd == "template":
        try: out = write_template(a.out, a.force)
        except FileExistsError as e:
            print(str(e)); return 1
        print(f"已写出：{out}（左侧目录 + 右侧圆角板块；只改 <aside> 目录文字与 <main> 里的内容，不改 <style>；交付前 python design_check.py check {out}）"); return 0
    if a.cmd == "tokens":
        print_tokens()
        return 0
    p.print_help()
    return 2


if __name__ == "__main__": sys.exit(main())
