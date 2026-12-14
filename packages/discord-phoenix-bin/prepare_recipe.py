#!/usr/bin/env python3
"""Refresh the recipe from the publisher's current x86-64 package listing."""

import sys
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path


ORIGIN = "https://aur.flwc.cc"
LISTING = f"{ORIGIN}/packages/discord-phoenix-bin"
ASSET = re.compile(r"/repo/x86_64/discord-phoenix-bin-(\d+(?:\.\d+)+)-(\d+)-x86_64\.pkg\.tar\.zst")
RECIPE = Path(__file__).with_name("stone.yaml")


class PackageRows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.row = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = {"links": [], "text": []}
        if self.row is not None and tag == "a":
            self.row["links"].append(dict(attrs).get("href", ""))

    def handle_data(self, data):
        if self.row is not None:
            self.row["text"].append(data.strip())

    def handle_endtag(self, tag):
        if tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def version_key(version, revision):
    return tuple(map(int, version.split("."))), int(revision)


def main():
    published, published_sha256 = sys.argv[1].split()

    listing = PackageRows()
    with urllib.request.urlopen(LISTING, timeout=30) as response:
        if response.url != LISTING:
            raise SystemExit("Package listing redirected unexpectedly")
        listing.feed(response.read().decode("utf-8"))

    candidates = []
    for row in listing.rows:
        if "Current" not in row["text"] or "x86_64" not in row["text"]:
            continue
        links = [ASSET.fullmatch(url) for url in row["links"]]
        links = [link for link in links if link]
        hashes = [part for part in row["text"] if re.fullmatch(r"[a-f0-9]{64}", part)]
        if len(links) != 1 or len(hashes) != 1:
            raise SystemExit("Current package row lacks a unique asset and SHA-256")
        candidates.append((links[0], hashes[0]))
    if len(candidates) != 1:
        raise SystemExit("No unique current x86-64 Phoenix package")

    asset, checksum = candidates[0]
    version, revision = asset.groups()
    recipe = RECIPE.read_text()
    baseline = re.search(r'^version\s*:\s*"([\d.]+)"\nrelease\s*:\s*(\d+)$', recipe, re.M)
    if baseline is None:
        raise SystemExit("Cannot read the baseline recipe version")
    if version_key(version, revision) < version_key(*baseline.groups()):
        raise SystemExit("Refusing to build an older package than the baseline")
    if (version, revision) == baseline.groups() and f"hash: {checksum}" not in recipe:
        raise SystemExit("The baseline package checksum changed without a version bump")
    published_version, published_revision = published.rsplit("-", 1)
    if version_key(version, revision) < version_key(published_version, published_revision):
        raise SystemExit("Refusing to downgrade the published repository")
    if published == f"{version}-{revision}" and published_sha256 != checksum:
        raise SystemExit("Published source checksum changed without a version bump")

    recipe = re.sub(r'^version\s*:.*$', f'version     : "{version}"', recipe, flags=re.M)
    recipe = re.sub(r'^release\s*:.*$', f"release     : {revision}", recipe, flags=re.M)
    recipe = re.sub(r"^    - https://aur\.flwc\.cc/repo/.*:$", f"    - {ORIGIN}{asset[0]}:", recipe, flags=re.M)
    recipe = re.sub(r"^        hash: [a-f0-9]{64}$", f"        hash: {checksum}", recipe, flags=re.M)
    RECIPE.write_text(recipe)
    print(f"{version}-{revision} {checksum}")


if __name__ == "__main__":
    main()
