import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import monitor  # noqa: E402

ITEMS = [
    {"url": "https://a.com", "status": "ok", "changed": True, "changedPercent": 3.2, "title": "A",
     "screenshotUrl": "https://x/a.png", "diffUrl": "https://x/a-diff.png",
     "previousScreenshotUrl": "https://x/a-prev.png", "previousTakenAt": "2026-12-10T07:00:00+00:00",
     "takenAt": "2026-12-11T07:00:00+00:00"},
    {"url": "https://b.com", "status": "ok", "changed": False, "changedPercent": 0.01,
     "screenshotUrl": "https://x/b.png"},
    {"url": "https://c.com", "status": "ok", "screenshotUrl": "https://x/c.png"},
    {"url": "https://d.com", "status": "blocked", "error": "bot check"},
]


class MonitorTest(unittest.TestCase):
    def test_parse_urls(self):
        self.assertEqual(
            monitor.parse_urls("example.com\n https://a.com/x , https://a.com/x\n# note\nhttp://b.org"),
            ["https://example.com", "https://a.com/x", "http://b.org"],
        )
        self.assertEqual(monitor.parse_urls(""), [])

    def test_store_name(self):
        self.assertEqual(monitor.store_name("vcm-Owner/Repo_1"), "vcm-owner-repo-1")
        self.assertEqual(monitor.store_name(""), "visual-change-monitor")
        self.assertLessEqual(len(monitor.store_name("x" * 200)), 60)

    def test_build_input(self):
        data = monitor.build_input({
            "urls": ["https://a.com"], "device": "iphone", "full_page": False, "threshold": 1.5,
            "store": "s", "hide_selectors": ".chat\n#clock, .ticker", "wait_ms": 800,
        })
        self.assertTrue(data["compareWithPrevious"])
        self.assertEqual(data["monitorStoreName"], "s")
        self.assertEqual(data["hideSelectors"], [".chat", "#clock", ".ticker"])
        self.assertEqual(data["waitMs"], 800)
        self.assertFalse(data["fullPage"])

    def test_summary_and_report(self):
        s = monitor.summarize(ITEMS)
        self.assertEqual([len(s["changed"]), len(s["first"]), len(s["problems"])], [1, 1, 1])
        md = monitor.report_markdown(ITEMS, {"id": "RUN1"})
        self.assertIn("1 changed, 1 first snapshot, 1 failed or blocked, 4 pages.", md)
        self.assertIn("**yes, 3.20%**", md)
        self.assertIn("blocked: bot check", md)
        self.assertIn("RUN1", md)

    def test_issue_body(self):
        body = monitor.issue_body([ITEMS[0]], {"id": "RUN1"})
        self.assertIn("![diff](https://x/a-diff.png)", body)
        self.assertIn("[previous screenshot](https://x/a-prev.png)", body)
        self.assertIn("3.20%", body)

    def test_config_requires_urls(self):
        os.environ.pop("INPUT_URLS", None)
        with self.assertRaises(monitor.MonitorError):
            monitor.config_from_env()


if __name__ == "__main__":
    unittest.main()
