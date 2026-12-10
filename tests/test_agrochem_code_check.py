import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import agrochem_code_check as m  # noqa: E402

OK = "1" + "991234" + "1" + "001" + "2026110300000000000001"[:21]


class TestExtract(unittest.TestCase):
    def test_url_param(self):
        code, url = m.extract_code(f"https://t.example.com/q?c={OK}", "pesticide")
        self.assertEqual(code, OK)
        self.assertTrue(url.startswith("https://"))

    def test_bare(self):
        self.assertEqual(m.extract_code(OK, "pesticide"), (OK, ""))

    def test_path(self):
        code, _ = m.extract_code(f"https://t.example.com/n/{OK}", "pesticide")
        self.assertEqual(code, OK)


class TestRegNo(unittest.TestCase):
    def test_new(self):
        self.assertEqual(m.reg_last6("PD20181234"), ("181234", False))
        self.assertEqual(m.reg_last6("wp20190012"), ("190012", False))

    def test_old(self):
        self.assertEqual(m.reg_last6("PD84104-13"), ("410413", True))
        self.assertEqual(m.reg_last6("PD123"), ("", True))


class TestPesticide(unittest.TestCase):
    def lv(self, probs):
        return [p[0] for p in probs]

    def test_ok(self):
        self.assertEqual(m.check_pesticide(OK, "https://x.example.com", "PD20991234", "001"), [])

    def test_len(self):
        p = m.check_pesticide(OK[:31], "https://x", "PD20991234")
        self.assertIn(m.ERR, self.lv(p))
        self.assertIn("31 位", p[-1][1])

    def test_cat3(self):
        p = m.check_pesticide("3" + OK[1:], "https://x")
        self.assertTrue(any("临时登记" in x[1] for x in p))

    def test_cat_mismatch(self):
        p = m.check_pesticide("2" + OK[1:], "https://x", "PD20991234")
        self.assertTrue(any("是 PD" in x[1] for x in p))

    def test_last6(self):
        p = m.check_pesticide(OK, "https://x", "PD20991235")
        self.assertTrue(any(x[0] == m.ERR and "后六位" in x[1] for x in p))

    def test_ptype(self):
        p = m.check_pesticide(OK[:7] + "4" + OK[8:], "https://x")
        self.assertTrue(any("生产类型" in x[1] for x in p))

    def test_no_url_and_http(self):
        self.assertTrue(any("没有追溯网址" in x[1] for x in m.check_pesticide(OK, "")))
        self.assertTrue(any("https" in x[1] for x in m.check_pesticide(OK, "http://x")))

    def test_spec(self):
        p = m.check_pesticide(OK, "https://x", "", "002")
        self.assertEqual(self.lv(p), [m.WARN])

    def test_longer_ok(self):
        self.assertEqual(m.check_pesticide(OK + "123456", "https://x", "PD20991234"), [])


class TestVet(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(m.check_vet("202611015000100000000001"), [])

    def test_len_and_date(self):
        self.assertEqual(m.check_vet("20261101500010000000001")[0][0], m.ERR)
        self.assertEqual(m.check_vet("202613015000100000000001")[0][0], m.ERR)


class TestPage(unittest.TestCase):
    def test_dates(self):
        html = '<meta name="viewport" content="x"><p>农药名称：A</p><p>登记证持有人：B PD20991234</p><p>生产日期：2026年11月4日</p><p>生产批次：X1</p><p>质量检验：合格</p>'
        p, found = m.check_page(html, "2026-11-03", "X1")
        self.assertEqual(found["页面生产日期"], "2026-11-04")
        self.assertEqual([x[0] for x in p], [m.ERR])

    def test_js(self):
        p, _ = m.check_page('<html><script src="a.js"></script><div id="app"></div></html>')
        self.assertIn("脚本渲染", p[0][1])


class TestSamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run([sys.executable, os.path.join(ROOT, "make_sample.py")], check=True, capture_output=True)

    def test_pesticide_sample(self):
        rows = m.read_rows(os.path.join(ROOT, "examples", "pesticide_scan.csv"))
        f = m.check_rows(rows, "pesticide")
        self.assertEqual(sum(1 for x in f if x[1] == m.ERR), 8)
        self.assertEqual({x[0] for x in f if x[1] == m.ERR}, {3, 4, 5, 6, 7, 8, 9})

    def test_vet_sample(self):
        rows = m.read_rows(os.path.join(ROOT, "examples", "vet_scan.txt"))
        f = m.check_rows(rows, "vet")
        self.assertEqual(sum(1 for x in f if x[1] == m.ERR), 3)
        self.assertTrue(any("企业标识" in x[3] for x in f))

    def test_cli_rc(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "agrochem_code_check.py"), "page",
                            os.path.join(ROOT, "examples", "page_ok.html"), "--label-date", "2026-11-03"],
                           capture_output=True)
        self.assertEqual(r.returncode, 0)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "agrochem_code_check.py"), "page", "https://x.example.com"],
                           capture_output=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
