import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("release_check", Path(__file__).with_name("check-launcher-release.py"))
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


class ReleaseGateTests(unittest.TestCase):
    def setUp(self):
        self.release = {"tag_name": "v0.1.6", "draft": False, "prerelease": False,
            "assets": [{"name": name, "size": 123, "digest": "sha256:" + "a" * 64,
                        "browser_download_url": f"https://github.com/{check.REPO}/releases/download/v0.1.6/{name}"}
                       for name in sorted(check.REQUIRED)]}

    def test_exact_incident_setup_without_update_is_blocked(self):
        self.release["assets"] = [a for a in self.release["assets"] if a["name"] == "99Nights-Setup.exe"]
        with self.assertRaisesRegex(ValueError, "99Nights-Update.zip"):
            check.validate_metadata(self.release, "v0.1.6")

    def test_valid_release_passes_but_unverifiable_files_do_not(self):
        self.assertEqual(set(check.validate_metadata(self.release, "v0.1.6")), check.REQUIRED)
        for key, value in [("digest", None), ("size", 0), ("browser_download_url", "https://example.com/update.zip")]:
            damaged = copy.deepcopy(self.release)
            damaged["assets"][0][key] = value
            with self.assertRaises(ValueError):
                check.validate_metadata(damaged, "v0.1.6")

    def test_draft_requires_explicit_preflight_mode(self):
        self.release["draft"] = True
        with self.assertRaises(ValueError):
            check.validate_metadata(self.release, "v0.1.6")
        check.validate_metadata(self.release, "v0.1.6", allow_draft=True)


if __name__ == "__main__":
    unittest.main()
