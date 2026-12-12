#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
记录器 —— 落实 SKILL.md「使用设置」第 2、3 条和 §0.1 项目与文件管理：问过的口径、做过的重复工作记在 references/ 里，
项目文件夹按 总项目文件夹 / YYYY-MM / 项目文件夹 三层建，每个项目一份 memory.md。

两张表（都是 Markdown 表格，人能直接看、直接改）：
  references/口径记录.md       口径项 | 值 | 来源 | 确认日期 | 状态
  references/重复工作记录.md   任务类型 | 次数 | 最近日期 | 建 tool 询问 | 备注

用法:
  python records.py koujing list                      看全部口径
  python records.py koujing pending                   只看还没确认的
  python records.py koujing get 账期                  取一项（未确认时退出码 3）
  python records.py koujing set 账期 "60 天" --source 使用者口述
  python records.py koujing set 价保 "" --status 待查 --note "暂按不承担计算"
  python records.py koujing add 新口径项 [值]

  python records.py repeat log 活动复盘表              记一次；超过阈值且未问过时提示「该问要不要做 tool」（退出码 4）
  python records.py repeat count 活动复盘表
  python records.py repeat mark 活动复盘表 已建|暂不    记下询问结果，以后不再提示
  python records.py repeat list

  python records.py project base 桌面|skill|<路径>      首次：使用者答「桌面」或「本 skill 目录下」后记下总项目文件夹位置（写口径记录、建好文件夹，以后不再问）
  python records.py project new 项目名 [--month 2026-12]  建 <总项目文件夹>/<YYYY-MM>/<项目名>/ 和四段 memory.md（背景 / 决策 / 历史 / 待办；已有不覆盖）
  python records.py project path 项目名                   找老项目文件夹（跨月份，取最新）；找不到退出码 3
  python records.py project list                          列出所有月份下的项目及 memory.md 有无
  python records.py project log 项目名 "做了什么"           往该项目 memory.md「历史」段加一条带日期的记录
  python records.py --self-test

通用参数: --root <skill 根目录>（默认按脚本位置推断）  --threshold N（默认 3，「超过 3 次」即第 4 次起提示）
其他脚本取已确认口径: from records import koujing_value; koujing_value("资金成本（年化%）") -> 值或 None
其他脚本取总项目文件夹: from records import project_base, find_project
没有命令行可用时（如网页版 AI），直接按同样格式改两份 .md、手工建文件夹和 memory.md 即可。
project new / path / list / log 在「总项目文件夹位置」未确认时退出码 3 并提示先问使用者；新建项目、写 memory 前按 SKILL.md §0.1「决策先询问」得到使用者肯定再跑。
"""
from __future__ import annotations
import argparse, contextlib, datetime as dt, io, os, re, shutil, sys, tempfile

sys.stdout.reconfigure(encoding="utf-8")
KJ_FILE, RP_FILE = "口径记录.md", "重复工作记录.md"
KJ_HEAD = ["口径项", "值", "来源", "确认日期", "状态"]
RP_HEAD = ["任务类型", "次数", "最近日期", "建 tool 询问", "备注"]
EXIT_MISSING, EXIT_ASK = 3, 4
BASE_KEY = "总项目文件夹位置"
DESKTOP_DIR = "采销项目"      # 使用者答「桌面」时总项目文件夹的名字
SKILL_DIR = "项目"            # 使用者答「本 skill 目录下」时的名字（已在 .gitignore，不随仓库上传）
MEMORY_FILE = "memory.md"
MEMORY_SECTIONS = ["背景", "决策", "历史", "待办"]
MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
ASK_BASE = ("口径「总项目文件夹位置」未确认 —— 先问使用者一次「放在桌面，还是本 skill 目录下？」："
            "答桌面 → python records.py project base 桌面；答 skill 目录下 → python records.py project base skill。记下后不再问。")
_DEFAULT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_today = lambda: dt.date.today().isoformat()
_slash = lambda p: p.replace("\\", "/")
_path = lambda root, name: os.path.join(root, "references", name)


# ---------------------------------------------------------------- 表格读写
def _split(line: str) -> list[str]:
    s = line.strip()
    if not s.startswith("|"): return []
    parts = [c.strip() for c in s.strip("|").split("|")]
    return [] if all(set(p) <= set("-: ") for p in parts) else parts


def read_table(path: str, head: list[str]):
    """返回 (全文行列表, 表头行号, 表尾行号, 数据行列表[list[str]])。找不到表则抛错。"""
    if not os.path.exists(path): raise FileNotFoundError(f"找不到 {path}")
    lines = open(path, encoding="utf-8").read().split("\n")
    start = next((i for i, line in enumerate(lines) if (_split(line) or [""])[0] == head[0]), None)
    if start is None: raise ValueError(f"{os.path.basename(path)} 里没有以「{head[0]}」开头的表")
    end = start + 2
    rows = []
    while end < len(lines) and lines[end].strip().startswith("|"):
        rows.append((_split(lines[end]) + [""] * len(head))[:len(head)])
        end += 1
    return lines, start, end, rows


def write_table(path: str, lines: list[str], start: int, end: int, head: list[str], rows: list[list[str]]) -> None:
    block = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    block += ["| " + " | ".join(c.replace("|", "／") for c in r) + " |" for r in rows]
    _write(path, "\n".join(lines[:start] + block + lines[end:]))


def _write(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _print_rows(head, rows) -> None:
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(head)]
    for r in [head] + rows: print("  ".join(c.ljust(w) for c, w in zip(r, widths)))


def _table(args, name, head):
    """读一张表，返回 (路径, 全文行, 起, 止, 数据行, 名称→行号)。"""
    path = _path(args.root or _DEFAULT_ROOT, name)
    lines, s, e, rows = read_table(path, head)
    return path, lines, s, e, rows, {r[0]: i for i, r in enumerate(rows)}


# ---------------------------------------------------------------- 口径
def koujing_value(key: str, root: str | None = None) -> str | None:
    """供其他脚本调用：口径「已确认」时返回值字符串，否则返回 None（表或项不存在也返回 None）。"""
    try: rows = read_table(_path(root or _DEFAULT_ROOT, KJ_FILE), KJ_HEAD)[3]
    except (FileNotFoundError, ValueError): return None
    return next((r[1] if r[4] == "已确认" and r[1] else None for r in rows if r[0] == key), None)


def kj_cmd(args) -> int:
    path, lines, s, e, rows, idx = _table(args, KJ_FILE, KJ_HEAD)
    if args.action == "list": return _print_rows(KJ_HEAD, rows) or 0
    if args.action == "pending":
        pend = [r for r in rows if r[4] != "已确认"]
        return (_print_rows(KJ_HEAD, pend) if pend else print("全部口径已确认")) or 0
    if args.action == "get":
        if args.key not in idx:
            print(f"口径「{args.key}」不在表里（用 add 加上，再问使用者）"); return EXIT_MISSING
        r = rows[idx[args.key]]
        if r[4] != "已确认":
            print(f"口径「{args.key}」状态 {r[4] or '待确认'}" + (f"，备注：{r[2]}" if r[2] else "") + " —— 第一次用到请询问使用者"); return EXIT_MISSING
        return print(r[1]) or 0
    value = args.value or ""
    status = args.status or ("已确认" if value else "待确认")
    source = "；".join(x for x in (args.source or "", args.note or "") if x)
    row = [args.key, value, source, _today() if value or args.status else "", status]
    if args.key in idx and args.action == "add":
        print(f"口径「{args.key}」已存在，改用 set"); return 1
    _upsert(rows, idx, args.key, row)
    write_table(path, lines, s, e, KJ_HEAD, rows)
    print(f"已记录：{args.key} = {value or '（空）'}  状态 {status}  {row[3]}"); return 0


def _upsert(rows, idx, key, row):
    if key in idx: rows[idx[key]] = row
    else: rows.append(row)


# ---------------------------------------------------------------- 重复工作
def rp_cmd(args) -> int:
    path, lines, s, e, rows, idx = _table(args, RP_FILE, RP_HEAD)
    if args.action == "list": return _print_rows(RP_HEAD, rows) or 0
    if args.action == "count": return print(rows[idx[args.key]][1] if args.key in idx else "0") or 0
    if args.action == "mark":
        if args.key not in idx:
            print(f"没有「{args.key}」的记录"); return 1
        rows[idx[args.key]][3] = args.value
        if args.note: rows[idx[args.key]][4] = args.note
        write_table(path, lines, s, e, RP_HEAD, rows)
        return print(f"已记录：{args.key} 建 tool 询问 = {args.value}") or 0
    if args.key in idx:
        r = rows[idx[args.key]]
        n = int(r[1] or 0) + 1
        r[1], r[2] = str(n), _today()
        if args.note: r[4] = args.note
    else:
        n, r = 1, [args.key, "1", _today(), "未问", args.note or ""]
        rows.append(r)
    write_table(path, lines, s, e, RP_HEAD, rows)
    print(f"「{args.key}」第 {n} 次")
    if n > args.threshold and r[3] == "未问":
        print(f"已超过 {args.threshold} 次且未问过 —— 请询问使用者：要不要做一个 tool 来辅助「{args.key}」？"
              f"肯定 → 进入设计模式后 mark 已建；不确定或否 → mark 暂不，不再问。")
        return EXIT_ASK
    return 0


# ---------------------------------------------------------------- 项目文件夹与 memory.md（SKILL.md §0.1）
def _desktop() -> str:
    home = os.path.expanduser("~")
    cands = [os.path.join(home, "Desktop"), os.path.join(home, "OneDrive", "Desktop")]
    return next((c for c in cands if os.path.isdir(c)), cands[0])


def resolve_base(value: str, root: str) -> str:
    """把口径值（桌面 / skill / 带占位符的路径 / 相对路径）换成绝对路径。"""
    v = value.strip().strip('"').replace("\\", "/")
    if v in ("桌面", "放在桌面", "Desktop", "desktop"): return os.path.normpath(os.path.join(_desktop(), DESKTOP_DIR))
    if v in ("skill", "本 skill 目录下", "本skill目录下", "skill 目录下", "skill目录下", "本 skill 目录"): return os.path.normpath(os.path.join(root, SKILL_DIR))
    v = v.replace("<skill 根目录>", root).replace("<skill根目录>", root).replace("<桌面>", _desktop())
    return os.path.normpath(v if os.path.isabs(v) else os.path.join(root, v))


def project_base(root: str | None = None) -> str | None:
    """供其他脚本调用：口径「总项目文件夹位置」已确认时返回绝对路径，否则 None。"""
    root = root or _DEFAULT_ROOT
    v = koujing_value(BASE_KEY, root)
    return resolve_base(v, root) if v else None


def _month_dirs(base: str) -> list[str]:
    if not os.path.isdir(base): return []
    return sorted((d for d in os.listdir(base) if MONTH_RE.match(d) and os.path.isdir(os.path.join(base, d))), reverse=True)


def find_project(base: str, name: str) -> str | None:
    """跨月份找项目文件夹，同名取最新月份；找不到返回 None。"""
    return next((p for m in _month_dirs(base) if os.path.isdir(p := os.path.join(base, m, name))), None)


def memory_template(name: str, folder: str) -> str:
    today = _today()
    return (f"# {name} · memory\n\n项目文件夹：{folder}\n建立日期：{today}\n\n"
            "## 背景\n（项目是什么、为谁做、要达到什么；只写上下文，不写报价与客户明细）\n\n"
            "## 决策\n（结论 + 依据，一条一行；金额与对手方名称脱敏，如「选定 A 供应商，账期优于 B」）\n\n"
            f"## 历史\n- {today} 建立项目文件夹\n\n"
            "## 待办\n- \n\n"
            "> 写入前自检（SKILL.md §0.1）：不记原始报价明细、成本价、供应商底价、客户与订单明细、对手方名称、具体金额；"
            "数据出处只记文件名或引用编号；无法脱敏则不写。\n")


def pj_cmd(args) -> int:
    root = args.root or _DEFAULT_ROOT
    if args.action == "base":
        base = resolve_base(args.key, root)
        path, lines, s, e, rows, idx = _table(args, KJ_FILE, KJ_HEAD)
        row = [BASE_KEY, _slash(base), args.source or "使用者口述", _today(), "已确认"]
        _upsert(rows, idx, BASE_KEY, row)
        write_table(path, lines, s, e, KJ_HEAD, rows)
        os.makedirs(base, exist_ok=True)
        return print(f"已记录：{BASE_KEY} = {row[1]}  状态 已确认  {row[3]}（文件夹已建，以后不再问）") or 0
    base = project_base(root)
    if base is None: return print(ASK_BASE) or EXIT_MISSING
    if args.action == "list":
        rows = [[m, d, "有" if os.path.exists(os.path.join(base, m, d, MEMORY_FILE)) else "无"]
                for m in _month_dirs(base) for d in sorted(os.listdir(os.path.join(base, m))) if os.path.isdir(os.path.join(base, m, d))]
        print(f"总项目文件夹：{_slash(base)}"); return (_print_rows(["月份", "项目文件夹", MEMORY_FILE], rows) if rows else print("（还没有项目）")) or 0
    name = (args.key or "").strip()
    if not name or name in (".", "..") or any(ch in name for ch in '/\\:*?"<>|'): return print("项目文件夹名不能为空，也不能含 / \\ : * ? \" < > |") or 1
    if args.action == "new":
        month = args.month or dt.date.today().strftime("%Y-%m")
        if not MONTH_RE.match(month): return print("--month 格式应为 YYYY-MM") or 1
        folder = os.path.join(base, month, name)
        existed = os.path.isdir(folder)
        os.makedirs(folder, exist_ok=True)
        mem = os.path.join(folder, MEMORY_FILE)
        made = not os.path.exists(mem)
        if made: _write(mem, memory_template(name, _slash(folder)))
        print(_slash(folder))
        print(("项目文件夹已存在" if existed else "已建三层目录")
              + ("，memory.md 已新建（四段：背景 / 决策 / 历史 / 待办）" if made else "，memory.md 已有、未改动 —— 开工前先读"))
        return 0
    folder = find_project(base, name)
    if folder is None:
        print(f"没有项目「{name}」—— 新项目先问使用者文件夹叫什么，再 python records.py project new <名字>"); return EXIT_MISSING
    if args.action == "path": return print(_slash(folder)) or 0
    mem = os.path.join(folder, MEMORY_FILE)
    text = open(mem, encoding="utf-8").read() if os.path.exists(mem) else memory_template(name, _slash(folder))
    entry = f"- {_today()} {args.value}"
    lines = text.split("\n")
    heads = [i for i, l in enumerate(lines) if l.strip() == "## 历史"]
    if heads:
        i = heads[0] + 1
        while i < len(lines) and not lines[i].startswith("## "): i += 1
        while i > heads[0] + 1 and lines[i - 1].strip() == "": i -= 1
        lines.insert(i, entry)
    else: lines += ["", "## 历史", entry]
    _write(mem, "\n".join(lines))
    return print(f"已写入 {name}/{MEMORY_FILE} 历史：{entry}") or 0


# ---------------------------------------------------------------- 自检
def self_test() -> int:
    res = []

    def check(name, ok, msg=""):
        res.append(bool(ok))
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {msg}" if msg else ""))

    tmp = tempfile.mkdtemp(prefix="records_selftest_")
    try:
        os.makedirs(os.path.join(tmp, "references"))
        _write(os.path.join(tmp, "references", KJ_FILE), "# 口径记录\n\n说明段落。\n\n| 口径项 | 值 | 来源 | 确认日期 | 状态 |\n|---|---|---|---|---|\n"
               "| 账期 |  |  |  | 待确认 |\n| 返点 |  |  |  | 待确认 |\n\n结尾段落。\n")
        _write(os.path.join(tmp, "references", RP_FILE), "# 重复工作记录\n\n| 任务类型 | 次数 | 最近日期 | 建 tool 询问 | 备注 |\n|---|---|---|---|---|\n")

        def run(*argv):
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                code = main(list(argv) + ["--root", tmp])
            return code, buf.getvalue()

        code, out = run("koujing", "get", "账期")
        check("未确认口径 get 退出码 3", code == EXIT_MISSING, f"实际 {code}")
        code, out = run("koujing", "set", "账期", "60 天", "--source", "使用者口述")
        check("set 成功", code == 0 and "已记录" in out)
        code, out = run("koujing", "get", "账期")
        check("set 后 get 返回值", code == 0 and out.strip() == "60 天", out.strip())
        check("pending 只剩返点", "返点" in (out := run("koujing", "pending")[1]) and "账期" not in out)
        check("待查状态可记", run("koujing", "set", "价保", "", "--status", "待查", "--note", "暂按不承担")[0] == 0)
        code, out = run("koujing", "get", "价保")
        check("待查口径仍提示询问", code == EXIT_MISSING and "待查" in out)
        check("add 已存在项报错", run("koujing", "add", "账期", "x")[0] == 1)
        check("koujing_value 已确认项返回值", koujing_value("账期", tmp) == "60 天")
        check("koujing_value 未确认项返回 None", koujing_value("返点", tmp) is None and koujing_value("不存在", tmp) is None)
        text = open(os.path.join(tmp, "references", KJ_FILE), encoding="utf-8").read()
        check("表外段落保留", "说明段落。" in text and "结尾段落。" in text)
        check("值中竖线被替换", "|" not in "60 天")
        codes = [run("repeat", "log", "活动复盘表")[0] for _ in range(3)]
        check("前 3 次不提示", codes == [0, 0, 0], str(codes))
        code, out = run("repeat", "log", "活动复盘表")
        check("第 4 次提示询问（退出码 4）", code == EXIT_ASK and "要不要做一个 tool" in out)
        check("mark 暂不", run("repeat", "mark", "活动复盘表", "暂不")[0] == 0)
        check("mark 后不再提示", run("repeat", "log", "活动复盘表")[0] == 0)
        out = run("repeat", "count", "活动复盘表")[1]
        check("count = 5", out.strip() == "5", out.strip())
        run("repeat", "log", "周报", "--threshold", "1")
        check("阈值可调", run("repeat", "log", "周报", "--threshold", "1")[0] == EXIT_ASK)
        code, out = run("project", "new", "测试项目")
        check("未定总项目文件夹时 project new 退出码 3 并提示问", code == EXIT_MISSING and "放在桌面" in out, f"实际 {code}")
        code = run("project", "base", "skill")[0]
        want = _slash(os.path.join(tmp, SKILL_DIR))
        check("project base skill 写口径记录并建文件夹", code == 0 and koujing_value(BASE_KEY, tmp) == want and os.path.isdir(want), str(koujing_value(BASE_KEY, tmp)))
        check("resolve_base 桌面 → <桌面>/采销项目", resolve_base("桌面", tmp).endswith(DESKTOP_DIR))
        check("resolve_base 占位符路径", resolve_base("<skill 根目录>/项目", tmp) == os.path.normpath(os.path.join(tmp, "项目")))
        code, out = run("project", "new", "测试项目", "--month", "2026-12")
        folder = os.path.join(tmp, SKILL_DIR, "2026-12", "测试项目")
        mem = os.path.join(folder, MEMORY_FILE)
        check("project new 建三层目录 + memory.md", code == 0 and os.path.isdir(folder) and os.path.exists(mem), out.strip())
        text = open(mem, encoding="utf-8").read()
        check("memory.md 四段齐", all(f"## {sct}" in text for sct in MEMORY_SECTIONS))
        with open(mem, "a", encoding="utf-8") as fh:
            fh.write("\n标记行\n")
        code, out = run("project", "new", "测试项目", "--month", "2026-12")
        check("再 new 不覆盖 memory.md", code == 0 and "标记行" in open(mem, encoding="utf-8").read() and "未改动" in out)
        check("非法项目名拒绝", run("project", "new", "a/b")[0] == 1)
        check("月份格式校验", run("project", "new", "x", "--month", "2026-1")[0] == 1)
        code, out = run("project", "path", "测试项目")
        check("project path 跨月份找到", code == 0 and out.strip() == _slash(folder), out.strip())
        check("project path 找不到退出码 3", run("project", "path", "不存在的项目")[0] == EXIT_MISSING)
        code = run("project", "log", "测试项目", "对比三家报价，选定账期更优的一家")[0]
        text = open(mem, encoding="utf-8").read()
        check("project log 写进历史段（待办之前）", code == 0 and f"- {_today()} 对比三家报价" in text and text.index("对比三家报价") < text.index("## 待办"))
        code, out = run("project", "list")
        check("project list 列出项目", code == 0 and "测试项目" in out and "2026-12" in out)
    finally: shutil.rmtree(tmp, ignore_errors=True)
    fails = res.count(False)
    print("全部通过" if fails == 0 else f"{fails} 项失败"); return 0 if fails == 0 else 1


# ---------------------------------------------------------------- 入口
def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--self-test", action="store_true", help="运行内置自检")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", help="skill 根目录（默认按脚本位置推断）")
    common.add_argument("--threshold", type=int, default=3, help="重复次数阈值，超过即提示（默认 3）")
    sub = p.add_subparsers(dest="table")
    kj = sub.add_parser("koujing", help="口径记录", parents=[common])
    kj.add_argument("action", choices=["list", "pending", "get", "set", "add"])
    kj.add_argument("key", nargs="?")
    kj.add_argument("value", nargs="?")
    kj.add_argument("--source", help="来源：使用者口述 / 后台截图 / 内部文件")
    kj.add_argument("--status", choices=["已确认", "待确认", "待查"], help="状态（默认有值即 已确认）")
    kj.add_argument("--note", help="备注，如当次采用的假设")
    rp = sub.add_parser("repeat", help="重复工作记录", parents=[common])
    rp.add_argument("action", choices=["log", "count", "mark", "list"])
    rp.add_argument("key", nargs="?")
    rp.add_argument("value", nargs="?", help="mark 用：已建 / 暂不")
    rp.add_argument("--note")
    pj = sub.add_parser("project", help="项目文件夹与 memory.md（SKILL.md §0.1）", parents=[common])
    pj.add_argument("action", choices=["base", "new", "path", "list", "log"])
    pj.add_argument("key", nargs="?", help="base：桌面 / skill / 路径；其余：项目文件夹名（问使用者）")
    pj.add_argument("value", nargs="?", help="log 用：做了什么（一句话，已脱敏）")
    pj.add_argument("--month", help="new 用：月份 YYYY-MM（默认当月）")
    pj.add_argument("--source", help="base 用：来源（默认 使用者口述）")
    a = p.parse_args(argv)
    if a.self_test: return self_test()
    if a.table is None: return p.print_help() or 1
    if a.action not in ("list", "pending") and not a.key: return print("缺少名称参数") or 1
    if a.table == "repeat" and a.action == "mark" and a.value not in ("已建", "暂不"): return print("mark 的值只能是 已建 或 暂不") or 1
    if a.table == "project" and a.action == "log" and not a.value: return print("log 需要一句话：做了什么（已脱敏）") or 1
    try: return {"koujing": kj_cmd, "repeat": rp_cmd, "project": pj_cmd}[a.table](a)
    except (FileNotFoundError, ValueError) as e: return print(str(e)) or 1


if __name__ == "__main__": sys.exit(main())
