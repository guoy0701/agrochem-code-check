"""生成合成样例（全部虚构：登记证号用 2099 年，网址用 example.com）。"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.join(HERE, "examples")

def code(cat, last6, ptype, spec, tail):
    c = f"{cat}{last6}{ptype}{spec}{tail}"
    return c

ROWS = [
    # 扫码内容, 登记证号, 规格码, 标签生产日期, 追溯页生产日期, 批号, 追溯页批号
    (f"https://trace.example.com/q?c={code('1','991234','1','001','202611030000000000001')}", "PD20991234", "001", "2026-11-03", "2026-11-03", "20261103A", "20261103A"),
    (f"https://trace.example.com/q?c={code('1','991234','1','001','202611030000000000002')}", "PD20991234", "001", "2026-11-03", "2026-11-04", "20261103A", "20261103A"),  # 页面日期错
    (f"https://trace.example.com/q?c={code('1','991234','1','001','202611030000000000002')}", "PD20991234", "001", "2026-11-03", "2026-11-03", "20261103A", "20261103A"),  # 重复
    (f"https://trace.example.com/q?c={code('3','991234','1','001','202611030000000000003')}", "PD20991234", "001", "2026-11-03", "", "20261103A", ""),  # 临时登记 3
    (f"https://trace.example.com/q?c={code('1','991235','1','001','202611030000000000004')}", "PD20991234", "001", "2026-11-03", "", "20261103A", ""),  # 后六位错
    (f"https://trace.example.com/q?c={code('2','990077','4','002','202611030000000000005')}", "WP20990077", "002", "2026/11/05", "", "20261105B", "20261105C"),  # 生产类型 4 + 批号不一致
    (f"http://trace.example.com/q?c={code('1','991234','2','001','2026110300000000006')}", "PD20991234", "001", "2026-11-03", "", "20261103A", ""),  # 只有 30 位 + http
    ("1991234100120261103000000000000007", "PD20991234", "001", "2026-11-03", "", "20261103A", ""),  # 没网址
    (f"https://trace.example.com/q?c={code('1','410413','1','001','202611030000000000008')}", "PD84104-13", "001", "2026-11-03", "", "20261103A", ""),  # 老证号：提醒人工核对
]

PAGE_OK = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
<body><h1>农药产品追溯信息</h1><p>农药名称：示例菊酯 5%乳油</p><p>登记证号：PD20991234</p><p>登记证持有人：示例农化有限公司（虚构）</p>
<p>生产日期：2026-11-03</p><p>生产批次：20261103A</p><p>质量检验：合格（检验员 001）</p></body></html>"""

PAGE_BAD = """<!doctype html><html><head><meta charset="utf-8"></head>
<body><h1>防伪查询</h1><p>产品名称：示例菊酯 5%乳油</p><p>生产企业：示例农化有限公司（虚构）</p>
<p>生产日期：2026年11月4日</p><p>本产品为正品，感谢查询。</p></body></html>"""

PAGE_JS = """<!doctype html><html><head><script src="/app.js"></script></head><body><div id="app"></div></body></html>"""

VET = [
    "202611015000100000000001",
    "202611015000100000000002",
    "202611015000100000000002",   # 重复
    "202613015000100000000003",   # 月份 13
    "20261101500010000000004",    # 23 位
    "202611016000200000000005",   # 企业标识不同
]


def main():
    os.makedirs(EX, exist_ok=True)
    with open(os.path.join(EX, "pesticide_scan.csv"), "w", encoding="utf-8-sig", newline="") as f:
        f.write("扫码内容,登记证号,规格码,标签生产日期,追溯页生产日期,批号,追溯页批号\n")
        for r in ROWS:
            f.write(",".join(r) + "\n")
    with open(os.path.join(EX, "vet_scan.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(VET) + "\n")
    for name, body in (("page_ok.html", PAGE_OK), ("page_bad.html", PAGE_BAD), ("page_js.html", PAGE_JS)):
        with open(os.path.join(EX, name), "w", encoding="utf-8") as f:
            f.write(body)
    print("样例已写到", EX)


if __name__ == "__main__":
    main()
