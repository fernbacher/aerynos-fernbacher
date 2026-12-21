#!/usr/bin/env python3
"""Track Discord's Linux x64 distribution and the pinned desktop patcher."""
import json
import re
import sys
from pathlib import Path
import subprocess

MANIFEST = ("https://updates.discord.com/distributions/phoenix/manifests/latest"
            "?platform=linux&arch=x64&channel=development")
ORIGIN = "https://development.dl2.discordapp.net/distro/phoenix/development/linux/x64"


def update(previous, full, recipe):
    parts = full["host_version"]
    if len(parts) != 3 or not all(type(n) is int and n >= 0 for n in parts):
        raise ValueError("Invalid Phoenix version")
    version = ".".join(map(str, parts))
    url = f"{ORIGIN}/{version}/full.distro"
    checksum = full["package_sha256"]
    if full["url"] != url or not re.fullmatch("[a-f0-9]{64}", checksum):
        raise ValueError("Unexpected Discord download URL or checksum")

    patcher, = re.findall(r"^        hash: ([a-f0-9]{64})\n        rename: patcher\.tar\.gz$", recipe, re.M)
    fields = previous.split()
    old_patcher = None
    if not fields:
        old, number, digest = "0.0.0", "0", None
    elif len(fields) == 4 and "-" not in fields[0]:
        old, number, digest, old_patcher = fields
    elif len(fields) == 3:
        old, number, digest = fields
    elif len(fields) == 2:
        old, number = fields[0].rsplit("-", 1)
        digest = None
    else:
        old_source, number, tag, old_hash = fields
        old = old_source.rsplit("-", 1)[0]
        digest = None
    if parts < max([2, 0, 102043], list(map(int, old.split(".")))):
        raise ValueError("Phoenix release rolled back")
    if digest and old == version and checksum != digest:
        raise ValueError("Discord replaced a published Phoenix build")
    number = max(7, int(number) + (old != version or old_patcher != patcher))
    for pattern, replacement in (
        (r"^version\s*:.*", f'version     : "{version}"'),
        (r"^release\s*:.*", f"release     : {number}"),
        (r"^    - https://.*/full\.distro:", f"    - {url}:"),
        (r"^        hash:.*(?=\n        unpack: false)", f"        hash: {checksum}"),
    ):
        recipe, count = re.subn(pattern, replacement, recipe, flags=re.M)
        if count != 1:
            raise ValueError(f"Unexpected recipe field: {pattern}")
    return f"{version} {number} {checksum} {patcher}", recipe


if __name__ == "__main__":
    full = json.loads(subprocess.check_output(
        ["curl", "-fsS", "--retry", "2", "--max-time", "30", MANIFEST]
    ))["full"]
    path = Path("stone.yaml")
    source, recipe = update(sys.argv[1], full, path.read_text())
    path.write_text(recipe)
    print(source)
