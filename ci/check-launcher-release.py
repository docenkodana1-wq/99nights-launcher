"""Fail closed on incomplete launcher releases. Read-only; never publishes anything."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import urllib.request
import zipfile

REPO = "docenkodana1-wq/99nights-launcher"
REQUIRED = {"99Nights-Setup.exe", "99Nights-Update.zip"}


def validate_metadata(release, tag, allow_draft=False):
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError("Invalid release tag")
    if release.get("tag_name") != tag or release.get("prerelease") or (release.get("draft") and not allow_draft):
        raise ValueError("Wrong tag or non-stable release")
    assets = release.get("assets", [])
    for name in REQUIRED:
        candidates = [a for a in assets if a.get("name") == name]
        if len(candidates) != 1:
            raise ValueError("Missing or duplicate required release asset: " + name)
        asset = candidates[0]
        if not isinstance(asset.get("size"), int) or not 1 <= asset["size"] <= 536870912:
            raise ValueError("Invalid asset size: " + name)
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", asset.get("digest") or ""):
            raise ValueError("Missing SHA256 digest: " + name)
        if asset.get("browser_download_url") != f"https://github.com/{REPO}/releases/download/{tag}/{name}":
            raise ValueError("Unexpected asset URL: " + name)
    return {a["name"]: a for a in assets if a.get("name") in REQUIRED}


def validate_local(directory):
    directory = Path(directory)
    for name in REQUIRED:
        if not (directory / name).is_file() or (directory / name).stat().st_size == 0:
            raise ValueError("Missing local asset: " + name)
    if (directory / "99Nights-Setup.exe").read_bytes()[:2] != b"MZ":
        raise ValueError("Installer is not a Windows executable")
    with zipfile.ZipFile(directory / "99Nights-Update.zip") as archive:
        files = [info for info in archive.infolist() if not info.is_dir()]
        names = [info.filename for info in files]
        if len(names) != len(set(n.lower() for n in names)) or len(names) > 2000:
            raise ValueError("Duplicate names or excessive file count")
        if not {"99Nights.exe", "Nights99.Core.dll", "client-content/manifest.json"} <= set(names):
            raise ValueError("Incomplete runtime update")
        if sum(info.file_size for info in files) > 1073741824:
            raise ValueError("Expanded update too large")
        for info in files:
            name = info.filename
            allowed = name in {"99Nights.exe", "99Nights.exe.config", "launcher.json", "news.json", "launcher.ico", "THIRD-PARTY-NOTICES.txt"} or ("/" not in name and name.lower().endswith(".dll")) or name.startswith("client-content/")
            if not allowed or "\\" in name or ":" in name or any(part in {"", ".", ".."} for part in name.split("/")):
                raise ValueError("Unsafe or unexpected update file: " + name)
            if info.flag_bits & 1 or ((info.external_attr >> 16) & 0xF000) == 0xA000:
                raise ValueError("Encrypted or linked entry")
        if archive.testzip() is not None:
            raise ValueError("Corrupt ZIP")
        manifest = json.loads(archive.read("client-content/manifest.json"))
        for item in manifest["files"]:
            name = "client-content/" + item["path"]
            if name not in names or hashlib.sha256(archive.read(name)).hexdigest() != item["sha256"]:
                raise ValueError("Missing or corrupt bundled content: " + name)
    return {name: {"size": (directory / name).stat().st_size,
                   "digest": "sha256:" + hashlib.sha256((directory / name).read_bytes()).hexdigest()} for name in sorted(REQUIRED)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path)
    parser.add_argument("--remote", help="Exact public tag, e.g. v0.1.6")
    parser.add_argument("--allow-draft", action="store_true", help="Prepublication metadata check only")
    args = parser.parse_args()
    if not args.local and not args.remote:
        parser.error("Select --local and/or --remote")
    local = validate_local(args.local) if args.local else None
    remote = None
    if args.remote:
        req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/tags/{args.remote}",
                  headers={"User-Agent": "99Nights-release-check", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=30) as response:
            release = json.load(response)
        remote = validate_metadata(release, args.remote, args.allow_draft)
    if local and remote:
        for name in REQUIRED:
            if any(local[name][key] != remote[name][key] for key in ("size", "digest")):
                raise ValueError("Uploaded asset differs from checked local file: " + name)
    print(json.dumps({"status": "PASS", "local": local, "remote": args.remote if remote else None}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, zipfile.BadZipFile) as exc:
        raise SystemExit("RELEASE BLOCKED: " + str(exc))
