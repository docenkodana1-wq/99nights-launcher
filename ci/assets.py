import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from importlib.util import module_from_spec, spec_from_file_location

spec = spec_from_file_location("checks", Path(__file__).with_name("check-launcher-release.py"))
checks = module_from_spec(spec)
spec.loader.exec_module(checks)
release = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["release"]
tag = release["tag_name"]
expected = checks.validate_metadata(release, tag)
with tempfile.TemporaryDirectory() as work:
    for name in sorted(checks.REQUIRED):
        subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                        "--proto", "=https", "--proto-redir", "=https", "--max-redirs", "3",
                        "--max-time", "180", "--max-filesize", str(expected[name]["size"]),
                        "--output", str(Path(work) / name), expected[name]["browser_download_url"]], check=True)
    for name, metadata in checks.validate_local(work).items():
        if any(metadata[key] != expected[name][key] for key in ("size", "digest")):
            sys.exit("Release checksum or size mismatch")
        print(name, metadata["digest"])
