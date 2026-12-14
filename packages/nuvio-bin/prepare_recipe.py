"""Refresh the recipe in the CI workspace and print the next release marker."""
import json
import os
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen

REPO = "NuvioMedia/NuvioDesktop"
VERSION = r"\d+\.\d+\.\d+(?:-(?:alpha|beta|rc)(?:[.-]?\d+)?)?"


def key(version):
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)[.-]?(\d+)?)?", version)
    major, minor, patch, stage, number = match.groups()
    return int(major), int(minor), int(patch), ("alpha", "beta", "rc", None).index(stage), int(number or 0)


def prepare(release, published, path=Path("stone.yaml")):
    tag = release["tag_name"]
    version = tag.removeprefix("v")
    if not re.fullmatch(VERSION, version):
        raise ValueError(f"Unexpected Nuvio release: {tag}")
    url = (f"https://github.com/{REPO}/releases/download/{tag}/"
           f"Nuvio-Linux-x86_64-{version}.deb")
    asset, = [a for a in release["assets"] if a["browser_download_url"] == url]
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
        raise ValueError("Missing or invalid GitHub SHA-256")
    checksum = digest[7:]
    recipe = path.read_text()
    number = 1
    if published:
        if not re.fullmatch(fr"{VERSION} [1-9]\d* [a-f0-9]{{64}}", published):
            raise ValueError("Invalid repository-version")
        previous, build, old_hash = published.split()
        number = int(build) + (version != previous)
    else:
        previous = re.search(r'^version\s*: "([^"]+)"', recipe, re.M)[1]
        old_hash = re.search(r"hash: (\w+)", recipe)[1]
    if key(version) < key(previous):
        raise ValueError("Upstream version rolled back")
    if version == previous and checksum != old_hash:
        raise ValueError("Upstream replaced an existing release")
    for pattern, value in [
        (r"^version +: .*", f'version     : "{version}"'),
        (r"^release +: .*", f"release     : {number}"),
        (r"^    - https://.*\.deb:", f"    - {url}:"),
        (r"^        hash: .*", f"        hash: {checksum}"),
    ]:
        recipe, count = re.subn(pattern, value, recipe, flags=re.M)
        if count != 1:
            raise ValueError(f"Unexpected recipe layout: {pattern}")
    path.write_text(recipe)
    return f"{version} {number} {checksum}"


if __name__ == "__main__":
    request = Request(f"https://api.github.com/repos/{REPO}/releases/latest")
    if os.getenv("GITHUB_ACTIONS") == "true":
        request.add_unredirected_header("Authorization", "Bearer " + os.environ["GH_TOKEN"])
    with urlopen(request, timeout=30) as response:
        print(prepare(json.load(response), sys.argv[1] if len(sys.argv) > 1 else ""))
