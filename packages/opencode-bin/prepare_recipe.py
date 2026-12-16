#!/usr/bin/env python3
"""Track the stable Linux x64 build of OpenCode Desktop."""
import json
import os
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen

REPO = "anomalyco/opencode"
ASSET = "opencode-desktop-linux-amd64.deb"


def main(previous):
    request = Request(f"https://api.github.com/repos/{REPO}/releases/latest")
    if token := os.getenv("GH_TOKEN"):
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    with urlopen(request, timeout=30) as response:
        release = json.load(response)

    tag = release["tag_name"]
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError(f"Unexpected desktop release: {tag}")
    version = tag[1:]
    url = f"https://github.com/{REPO}/releases/download/{tag}/{ASSET}"
    asset, = [a for a in release["assets"] if a["name"] == ASSET]
    digest = asset.get("digest") or ""
    if asset["browser_download_url"] != url or not re.fullmatch("sha256:[a-f0-9]{64}", digest):
        raise ValueError("Invalid desktop download URL or SHA-256")
    checksum = digest[7:]

    path = Path("stone.yaml")
    recipe = path.read_text()
    if not previous:
        previous = " ".join(re.search(pattern, recipe, re.M)[1] for pattern in (
            r'^version\s*:\s*"([^"]+)"', r"^release\s*:\s*(\d+)", r"^ +hash: (\w+)"
        ))
    old, number, old_hash = previous.split()
    if tuple(map(int, version.split("."))) < tuple(map(int, old.split("."))):
        raise ValueError("Desktop version rolled back")
    if old == version and checksum != old_hash:
        raise ValueError("Desktop release was replaced")
    number = int(number) + (old != version)
    for pattern, replacement in (
        (r"^version\s*:.*", f'version     : "{version}"'),
        (r"^release\s*:.*", f"release     : {number}"),
        (r"^    - https://.*\.deb:", f"    - {url}:"),
        (r"^        hash:.*", f"        hash: {checksum}"),
    ):
        recipe, count = re.subn(pattern, replacement, recipe, flags=re.M)
        if count != 1:
            raise ValueError(f"Unexpected recipe field: {pattern}")
    path.write_text(recipe)
    print(version, number, checksum)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
