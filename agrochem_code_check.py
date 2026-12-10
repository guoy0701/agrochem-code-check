#!/usr/bin/env python3
"""agrochem-code-check: 农药标签二维码（农业农村部公告第1049号）/兽药追溯码（第174号）离线自检。

只用 Python 3.8+ 标准库。默认只读本地文件、不联网；`page --fetch` 才会去访问你给的追溯网址。

用法：
  python agrochem_code_check.py codes 扫码结果.csv [--kind pesticide|vet] [-o 报告.md|.csv]
  python agrochem_code_check.py page 追溯页.html [--label-date 2026-11-03] [--batch 20261103A]
  python agrochem_code_check.py page https://trace.example.com/?c=... --fetch --label-date 2026-11-03
"""
import argparse
import csv
import datetime as _dt
import html
import io
import re
import sys
import urllib.parse
import urllib.request

ERR, WARN, INFO = "错误", "提醒", "说明"

# ---------- 通用 ----------

def _digits_runs(text):
    return re.findall(r"\d+", text or "")


def extract_code(content, kind):
    """从扫码得到的整串内容里取出单元识别代码/追溯码。

    返回 (code, url)。农药取最长的、长度≥24 的纯数字串（≥32 才合规，留给后面判）；
    兽药取 24 位左右的数字串。URL 是内容里第一个 http(s) 地址（可能为空）。
    """
    content = (content or "").strip()
    m = re.search(r"https?://[^\s\"'<>]+", content)
    url = m.group(0) if m else ""
    # 先看 URL 查询参数里的值，再看整串
    candidates = []
    if url:
        q = urllib.parse.urlparse(url)
        for _, vals in urllib.parse.parse_qs(q.query).items():
            for v in vals:
                candidates += _digits_runs(v)
        candidates += _digits_runs(q.path)
    rest = content.replace(url, " ") if url else content
    candidates += _digits_runs(rest)
    if not candidates:
        return "", url
    best = max(candidates, key=len)
    return best, url


def reg_last6(reg_no):
    """登记证号 → 后六位数字。PD20181234 → 181234。

    返回 (last6 或 '', 是否需要人工核对)。老证号如 PD84104-13、不足六位的，按公告要到
    中国农药信息网查询，工具只给提示不下结论。
    """
    s = (reg_no or "").strip().upper().replace(" ", "")
    m = re.fullmatch(r"(PD|WP|LS)(\d{8})", s)
    if m:
        return m.group(2)[-6:], False
    digits = "".join(re.findall(r"\d", s))
    if len(digits) >= 6:
        return digits[-6:], True
    return "", True


def reg_category(reg_no):
    s = (reg_no or "").strip().upper()
    for p in ("PD", "WP", "LS"):
        if s.startswith(p):
            return p
    return ""


def parse_date(s):
    s = (s or "").strip()
    if not s:
        return None
    s2 = re.sub(r"[年月/.]", "-", s).replace("日", "")
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return _dt.datetime.strptime(s2, fmt).date()
        except ValueError:
            pass
    return None


# ---------- 农药：第1049号公告第三条 ----------

def check_pesticide(code, url, reg_no="", spec=""):
    """返回问题列表 [(级别, 说明)]。"""
    out = []
    if not code:
        return [(ERR, "没找到单元识别代码（扫码内容里没有数字串）")]
    if not url:
        out.append((ERR, "扫码内容里没有追溯网址（第二条：二维码内容由追溯网址、单元识别代码等组成）"))
    elif not url.lower().startswith("https://"):
        out.append((WARN, "追溯网址是 http，不是 https：部分手机扫码软件会拦或提示不安全，公告要求电脑端和手机端都能浏览"))
    if len(code) < 32:
        out.append((ERR, f"单元识别代码只有 {len(code)} 位，公告要求至少 32 位阿拉伯数字"))
        return out
    d1, d27, d8, d911 = code[0], code[1:7], code[7], code[8:11]
    if d1 == "3":
        out.append((ERR, "第1位是 3（临时登记 LS）：第1049号只保留 1=PD、2=WP，临时登记代码已取消"))
    elif d1 not in "12":
        out.append((ERR, f"第1位登记类别代码是 {d1}，只能是 1（PD）或 2（WP）"))
    cat = reg_category(reg_no)
    if cat and d1 in "12" and {"PD": "1", "WP": "2"}.get(cat) not in (None, d1):
        out.append((ERR, f"第1位是 {d1}，但登记证号 {reg_no} 是 {cat}"))
    if reg_no:
        last6, manual = reg_last6(reg_no)
        if last6 and d27 != last6:
            lvl = WARN if manual else ERR
            out.append((lvl, f"第2～7位是 {d27}，登记证号 {reg_no} 的后六位是 {last6}"
                        + ("（老证号格式，按公告到中国农药信息网核对）" if manual else "")))
        elif last6 and manual:
            out.append((INFO, f"登记证号 {reg_no} 不是 PD/WP+8 位的新格式，第2～7位按数字后六位 {last6} 算对上了；公告写的是到中国农药信息网查询，建议抽一个核对"))
        elif not last6:
            out.append((WARN, f"登记证号 {reg_no} 不足六位数字，公告要求到中国农药信息网查询后填写，请人工核对第2～7位 {d27}"))
    if d8 not in "123":
        out.append((ERR, f"第8位生产类型是 {d8}，只能是 1（登记证持有人生产）、2（委托加工）、3（委托分装）"))
    if spec and spec != d911:
        out.append((WARN, f"第9～11位规格码是 {d911}，你表里这个规格填的是 {spec}"))
    return out


# ---------- 兽药：第174号公告 ----------

def check_vet(code, url=""):
    out = []
    if not code:
        return [(ERR, "没找到追溯码（扫码内容里没有数字串）")]
    if len(code) != 24:
        out.append((ERR, f"追溯码 {len(code)} 位，第174号公告规定由 24 位数字构成"))
        return out
    try:
        d = _dt.datetime.strptime(code[:8], "%Y%m%d").date()
        if d.year < 2015 or d > _dt.date.today() + _dt.timedelta(days=1):
            out.append((WARN, f"第1～8位申请日期 {d} 不太合理，核对一下赋码系统的日期"))
    except ValueError:
        out.append((ERR, f"第1～8位应为追溯码申请日期（年月日），{code[:8]} 不是有效日期"))
    return out


# ---------- 批量 ----------

COLS = {
    "content": ("扫码内容", "二维码内容", "content", "code", "追溯码", "单元识别代码"),
    "reg_no": ("登记证号", "批准文号", "reg_no"),
    "spec": ("规格码", "spec"),
    "label_date": ("标签生产日期", "生产日期", "label_date"),
    "page_date": ("追溯页生产日期", "page_date"),
    "batch": ("批号", "生产批次", "batch"),
    "page_batch": ("追溯页批号", "page_batch"),
}


def read_rows(path):
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "gb18030"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        return []
    first = lines[0]
    has_header = any(n in first for names in COLS.values() for n in names) and "," in first
    if not has_header:
        return [{"content": l.strip(), "_line": n} for n, l in enumerate(lines, 1)]
    rdr = csv.DictReader(io.StringIO("\n".join(lines)))
    rows = []
    for n, r in enumerate(rdr, 2):
        row = {"_line": n}
        for key, names in COLS.items():
            for n in names:
                if n in r and r[n] is not None:
                    row[key] = r[n].strip()
                    break
        rows.append(row)
    return rows


def check_rows(rows, kind):
    findings = []  # (行号, 级别, 码, 说明)
    seen = {}
    ent_ids = {}
    for k, r in enumerate(rows, 1):
        i = r.get("_line", k)
        code, url = extract_code(r.get("content", ""), kind)
        if kind == "vet":
            probs = check_vet(code, url)
            if len(code) == 24:
                ent_ids.setdefault(code[8:13], []).append(i)
        else:
            probs = check_pesticide(code, url, r.get("reg_no", ""), r.get("spec", ""))
        if code:
            if code in seen:
                why = "一个标签二维码只能对应一个销售包装单位（第1049号第四条）" if kind == "pesticide" else "追溯码应一物一码"
                probs.append((ERR, f"和第 {seen[code]} 行重复：{why}"))
            else:
                seen[code] = i
        ld, pd = parse_date(r.get("label_date")), parse_date(r.get("page_date"))
        if r.get("label_date") and ld is None:
            probs.append((WARN, f"标签生产日期“{r.get('label_date')}”认不出来"))
        if ld and pd and ld != pd:
            probs.append((ERR, f"追溯页生产日期 {pd} 和标签 {ld} 不一致（第五条：应当一致）"))
        b, pb = r.get("batch"), r.get("page_batch")
        if b and pb and b != pb:
            probs.append((ERR, f"追溯页批号 {pb} 和标签批号 {b} 不一致"))
        for lvl, msg in probs:
            findings.append((i, lvl, code or r.get("content", "")[:40], msg))
    if kind == "vet" and len(ent_ids) > 1:
        detail = "；".join(f"{k}（{len(v)} 条）" for k, v in sorted(ent_ids.items()))
        findings.append((0, WARN, "", f"第9～13位企业标识出现了 {len(ent_ids)} 种：{detail}。同一家企业应只有一个，混了别家的码或系统配错"))
    return findings


def report_md(findings, n, kind, path):
    title = "农药标签二维码（第1049号公告）" if kind == "pesticide" else "兽药追溯码（第174号公告）"
    errs = sum(1 for f in findings if f[1] == ERR)
    warns = sum(1 for f in findings if f[1] == WARN)
    lines = [f"# {title}自检报告", "", f"- 文件：`{path}`", f"- 共 {n} 条，错误 {errs} 处，提醒 {warns} 处", ""]
    if not findings:
        lines.append("没发现问题。")
    else:
        lines += ["| 行 | 级别 | 码 | 问题 |", "|---|---|---|---|"]
        for i, lvl, code, msg in findings:
            lines.append(f"| {i or '全表'} | {lvl} | `{code}` | {msg.replace('|', '/')} |")
    lines += ["", "> 本工具只按公告条文做格式和一致性检查，不代替监管部门的抽检结论。"]
    return "\n".join(lines) + "\n"


def report_csv(findings):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["行", "级别", "码", "问题"])
    for f in findings:
        w.writerow([f[0] or "全表", f[1], f[2], f[3]])
    return buf.getvalue()


# ---------- 追溯页 ----------

FIELD_PATTERNS = {
    "生产日期": r"生产日期|生产时间|制造日期",
    "生产批次": r"生产批次|批\s*号|批次号",
    "质量检验": r"质量检验|质检|检验结果|检验报告|合格证|检验员",
    "农药名称": r"农药名称|产品名称|通用名",
    "登记证持有人": r"登记证持有人|持有人|生产企业|企业名称",
}


def html_to_text(s):
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s))


def check_page(raw_html, label_date=None, batch=None, kind="pesticide"):
    out = []
    text = html_to_text(raw_html)
    if len(text.strip()) < 30:
        has_script = bool(re.search(r"(?i)<script", raw_html))
        out.append((WARN, "页面几乎没有文字" + ("，内容是脚本渲染的：工具看不到，请在手机上打开后另存或复制文字再查" if has_script else "")))
        return out, {}
    found = {}
    for name, pat in FIELD_PATTERNS.items():
        m = re.search(pat, text)
        found[name] = bool(m)
        need = name in ("生产日期", "生产批次", "质量检验") or (kind == "pesticide" and name in ("农药名称", "登记证持有人"))
        if not m and need:
            out.append((ERR if name in ("生产日期", "生产批次", "质量检验") else WARN,
                        f"页面上没找到“{name}”（第五条要求可查询生产日期、生产批次、质量检验等信息）"
                        if name in ("生产日期", "生产批次", "质量检验") else
                        f"页面上没找到“{name}”（第二条要求扫码能显示农药名称和登记证持有人名称）"))
    if kind == "pesticide" and not re.search(r"(PD|WP)\s*\d{8}", text):
        out.append((INFO, "页面上没看到登记证号。如果标签没标原药（母药）信息，扫码还应显示原药登记证号和生产企业名称"))
    page_date = None
    m = re.search(r"(?:生产日期|生产时间|制造日期)\s*[:：]?\s*(\d{4}\s*[-/.年]\s*\d{1,2}\s*[-/.月]\s*\d{1,2}|\d{8})", text)
    if m:
        page_date = parse_date(re.sub(r"\s", "", m.group(1)))
    if label_date:
        ld = parse_date(label_date)
        if page_date is None:
            out.append((WARN, "认不出页面上的生产日期，没法和标签比对"))
        elif ld and ld != page_date:
            out.append((ERR, f"页面生产日期 {page_date} 和标签 {ld} 不一致（第五条：应当与标签和说明书标注一致）"))
    if batch and batch not in text:
        out.append((ERR, f"页面上找不到标签批号 {batch}"))
    if not re.search(r'(?i)<meta[^>]+name=["\']viewport', raw_html):
        out.append((WARN, "页面没有 viewport 设置，手机上可能缩成一小块（公告要求电脑端和手机端都能浏览）"))
    found["页面生产日期"] = str(page_date) if page_date else ""
    return out, found


def fetch(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Linux; Android 13) agrochem-code-check"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(2_000_000)
        cs = r.headers.get_content_charset() or "utf-8"
    try:
        return data.decode(cs, "replace")
    except LookupError:
        return data.decode("utf-8", "replace")


def main(argv=None):
    ap = argparse.ArgumentParser(description="农药标签二维码（第1049号）/兽药追溯码（第174号）离线自检")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("codes", help="批量检查扫码结果（txt 一行一个，或 CSV）")
    a.add_argument("file")
    a.add_argument("--kind", choices=["pesticide", "vet"], default="pesticide")
    a.add_argument("-o", "--out")
    b = sub.add_parser("page", help="检查追溯网页（本地 html 文件，或加 --fetch 访问网址）")
    b.add_argument("target")
    b.add_argument("--fetch", action="store_true", help="允许联网访问 target 网址")
    b.add_argument("--label-date")
    b.add_argument("--batch")
    b.add_argument("--kind", choices=["pesticide", "vet"], default="pesticide")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.cmd == "codes":
        rows = read_rows(args.file)
        findings = check_rows(rows, args.kind)
        if args.out and args.out.lower().endswith(".csv"):
            with open(args.out, "w", encoding="utf-8-sig", newline="") as f:
                f.write(report_csv(findings))
        else:
            md = report_md(findings, len(rows), args.kind, args.file)
            if args.out:
                with open(args.out, "w", encoding="utf-8") as f:
                    f.write(md)
            else:
                print(md)
        return 1 if any(f[1] == ERR for f in findings) else 0

    if args.target.lower().startswith(("http://", "https://")):
        if not args.fetch:
            print("给的是网址：加 --fetch 才会联网访问（默认不联网）。", file=sys.stderr)
            return 2
        raw = fetch(args.target)
    else:
        with open(args.target, "rb") as f:
            data = f.read()
        raw = data.decode("utf-8", "replace") if b"charset=gb" not in data[:2000].lower() else data.decode("gb18030", "replace")
    probs, found = check_page(raw, args.label_date, args.batch, args.kind)
    print(f"# 追溯页检查：{args.target}\n")
    for k, v in found.items():
        print(f"- {k}：{v if isinstance(v, str) else ('有' if v else '没找到')}")
    print()
    if not probs:
        print("没发现问题。")
    for lvl, msg in probs:
        print(f"- [{lvl}] {msg}")
    return 1 if any(p[0] == ERR for p in probs) else 0


if __name__ == "__main__":
    sys.exit(main())
