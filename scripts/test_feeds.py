import unittest
from unittest.mock import patch
import json
import build_apps as apps
import build_versions as versions


class Feeds(unittest.TestCase):
    def test_missing_release_line(self):
        def fetch(url):
            if url == versions.ENTERPRISE_INDEX:
                return "release-notes/10.9/ release-notes/10.6/ release-notes/10.4/"
            if "10.9" in url:
                raise RuntimeError("404")
            if "10.4" in url:
                return "no entries"
            return 'href="/10.6/fixed-issues/fixed-issues/splunk-enterprise-10.6.3-fixed-issues"'
        with patch.object(versions, "fetch", fetch):
            items, warnings = versions.enterprise([{"line": "10.9", "version": "10.9.1"}])
        self.assertEqual([i["version"] for i in items], ["10.9.1", "10.6.3"])
        self.assertEqual(len(warnings), 2)

    def test_enterprise_redirect_layouts(self):
        base = versions.ENTERPRISE_INDEX
        new = "/10.9/fixed-issues/splunk-enterprise-10.9.0-fixed-issues"
        old = "/10.6/fixed-issues/fixed-issues/splunk-enterprise-10.6.2.5-fixed-issues"
        pages = {
            base: "release-notes/10.9/ release-notes/10.6/",
            base + "/10.9/fixed-issues": f'href="{new}" href="{new}#top" href="{old}"',
            base + "/10.6/fixed-issues": f'href="{old}"',
        }
        with patch.object(versions, "fetch", pages.__getitem__):
            items, warnings = versions.enterprise()
        self.assertEqual(warnings, [])
        self.assertEqual([i["version"] for i in items], ["10.9.0", "10.6.2.5"])
        self.assertEqual([i["notesURL"] for i in items], [base + new, base + old])

    def test_partial_catalog(self):
        page = [{"appid": str(i), "uid": i, "release": {"title": "1.0"}} for i in range(100)]
        with patch.object(apps, "fetch", side_effect=[json.dumps({"results": p, "total": 1951}) for p in [page, []]]):
            with self.assertRaises(RuntimeError):
                apps.collect()

    def test_positions(self):
        self.assertEqual(versions._lines('NA<br>-<br>9.0.1', positional=True), ['', '', '9.0.1'])


if __name__ == "__main__":
    unittest.main()
