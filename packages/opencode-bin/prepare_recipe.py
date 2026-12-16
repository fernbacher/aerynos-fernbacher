#!/usr/bin/env python3
"""Refresh the recipe from the upstream GitHub release."""
import json
import os
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen

REPO = "opencode-ai/opencode"

def version_key(version):
    parts = []
    for part in version.split("."):
        if "-" in part:
            num, stage = part.split("-", 1)
            parts.append(int(num))
            stage_order = {"alpha": 0, "beta": 1, "rc": 2, "": 3}
            parts.append(stage_order.get(stage, 1))
        else:
            parts.append(int(part))
            parts.append(3)
    return tuple(parts)

def main():
    previous = sys.argv[1] if len(sys.argv) > 1 else ""
    previous_version, previous_release, previous_checksum = "", "", ""
    if previous:
        previous_version, previous_release, previous_checksum = previous.split()
        previous_release = int(previous_release)

    request = Request(f"https://api.github.com/repos/{REPO}/releases/latest")
    if os.getenv("GITHUB_ACTIONS") == "true":
        request.add_unredirected_header("Authorization", "Bearer " + os.environ["GH_TOKEN"])
    with urlopen(request, timeout=30) as response:
        release = json.load(response)

    tag = release["tag_name"]
    version = tag.removeprefix("v")
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-(?:alpha|beta|rc)\.?\d*)?", version):
        raise ValueError(f"Unexpected version format: {version}")

    if previous_version and version_key(version) < version_key(previous_version):
        raise ValueError("Upstream version rolled back")

    asset_name = f"opencode-linux-amd64.deb"
    asset = next((a for a in release["assets"] if a["name"] == asset_name), None)
    if not asset:
        raise ValueError(f"Asset {asset_name} not found in release {tag}")

    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
        raise ValueError("Missing or invalid GitHub SHA-256")
    checksum = digest[7:]

    if previous_version == version:
        if previous_checksum != checksum:
            raise ValueError("Upstream replaced an existing release")
        print(f"{version} {previous_release} {checksum}")
        return

    path = Path("stone.yaml")
    recipe = path.read_text()
    recipe = re.sub(r'^version\s*:.*', f'version     : "{version}"', recipe, flags=re.M)
    if previous_version:
        release_num = previous_release + 1
    else:
        release_num = 1
    recipe = re.sub(r'^release\s*:.*', f"release     : {release_num}", recipe, flags=re.M)
    url = f"https://github.com/{REPO}/releases/download/{tag}/{asset_name}"
    recipe = re.sub(r"^    - https://.*\.deb:", f"    - {url}:", recipe, flags=re.M)
    recipe = re.sub(r"^        hash:.*", f"        hash: {checksum}", recipe, flags=re.M)
    path.write_text(recipe)
    print(f"{version} {release_num} {checksum}")

if __name__ == "__main__":
    main()