import unittest
from urllib.parse import urlsplit

from app import search_page
from engine import Index, version_key
from evaluate import metrics


class SearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = Index()

    def test_version_only_changes_reranking(self):
        query = "date_range endpoint excludes last date"
        old, new = [self.index.search(query, "pandas", v) for v in ("1.3.5", "2.2")]
        self.assertEqual([(r["doc"]["id"], r["bm25"]) for r in old["baseline"]],
                         [(r["doc"]["id"], r["bm25"]) for r in new["baseline"]])
        self.assertEqual(old["aware"][0]["doc"]["id"], "pd-date-old")
        self.assertEqual(new["aware"][0]["doc"]["id"], "pd-date-new")

    def test_inline_environment(self):
        r = self.index.search('numpy==1.24.4\nAttributeError: numpy.float')
        self.assertEqual((r["library"], r["version"]), ("numpy", "1.24.4"))
        self.assertTrue(all(row["doc"]["library"] == "numpy" for row in r["aware"]))
        self.assertEqual(self.index.search("numpy==1.24.4 np.float", "numpy", "1.21")["version"], "1.21")

    def test_numeric_ranges(self):
        self.assertLess(version_key("1.9"), version_key("1.10"))
        self.assertEqual(version_key("2"), version_key("2.0.0"))
        for v, first in [("1.21.9","np-quant-old"), ("1.22","np-quant-new")]:
            self.assertEqual(self.index.search("quantile", "numpy", v)["aware"][0]["doc"]["id"], first)

    def test_traceback(self):
        r = self.index.search('Traceback (most recent call last):\n  File "irrelevant.py", line 27\nAttributeError: missing ndarray.ptp')
        self.assertEqual(r["baseline"][0]["doc"]["id"], "np-ptp")

    def test_unknown_and_generic_queries(self):
        for q in ["frobnicate_zqv", "ValueError", "Traceback (most recent call last):"]:
            self.assertEqual(self.index.search(q)["aware"], [])

    def test_inputs(self):
        for args in [("",), ("x"*8001,), ("ptp", "", "2"), ("ptp","numpy","2.x"), ("ptp","invalid","")]:
            with self.assertRaises(ValueError):
                self.index.search(*args)

    def test_html_escape(self):
        self.assertNotIn("<script>", search_page("</textarea><script>"))

    def test_source_metadata(self):
        for d in self.index.docs.values():
            self.assertIn(urlsplit(d["url"]).hostname, ("pandas.pydata.org", "numpy.org", "github.com"))
            self.assertLess(version_key(d["minimum"]), version_key(d["before"]))
            self.assertIn(d["status"], ("documentation", "open", "closed"))

    def test_metrics(self):
        rows = [{"doc":{"id":i}} for i in "abcdef"]
        self.assertEqual(metrics(rows, ["b","f"]), (0.2, 0.5))
        self.assertEqual(metrics([], ["a"]), (0,0))
        self.assertEqual(metrics(rows, ["f"]), (0,1/6))


if __name__ == "__main__":
    unittest.main()
