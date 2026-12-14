import hashlib
import json
import os
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen

previous, number, checksum = sys.argv[1].split()
request = Request("https://api.github.com/repos/imputnet/helium-linux/releases/latest")
if os.getenv("GITHUB_ACTIONS") == "true":
    request.add_unredirected_header("Authorization", "Bearer " + os.environ["GH_TOKEN"])
with urlopen(request, timeout=30) as response:
    release = json.load(response)
version = release["tag_name"]
if release["prerelease"] or not re.fullmatch(r"\d+(?:\.\d+){2,3}", version):
    raise ValueError("Expected a stable Helium release")
if tuple(map(int, version.split("."))) < tuple(map(int, previous.split("."))):
    raise ValueError("Helium version rolled back")
tarball = f"helium-{version}-x86_64_linux.tar.xz"
asset, = [a for a in release["assets"] if a["name"] == tarball]
digest = asset.get("digest") or ""
if not re.fullmatch("sha256:[a-f0-9]{64}", digest):
    raise ValueError("Missing Helium checksum")
if version == previous:
    if digest[7:] != checksum:
        raise ValueError("Helium tarball changed without a new version")
    print(sys.argv[1])
    sys.exit()

path = Path("stone.yaml")
recipe = path.read_text()
baseline = re.search(r'^version\s*: "([\d.]+)"', recipe, re.M)[1]
recipe = recipe.replace(baseline, version)
number = int(number) + 1
recipe = re.sub(r"^release +: \d+", f"release     : {number}", recipe, flags=re.M)
metadata = re.search(r"^    - (https://raw\.githubusercontent\.com/[^ ]+\.xml):$", recipe, re.M)[1]
with urlopen(metadata, timeout=30) as response:
    metadata_hash = hashlib.sha256(response.read()).hexdigest()
hashes = iter([digest[7:], metadata_hash])
recipe = re.sub(r"hash: [a-f0-9]{64}", lambda _: "hash: " + next(hashes), recipe)
path.write_text(recipe)
print(version, number, digest[7:])
