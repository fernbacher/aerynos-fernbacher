"""Check packages separately, then publish a single complete moss index."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

WORK = Path("work").resolve()
OUT = WORK / "index"
TOOLS = Path(".aeryn").resolve()
TAG = "repository"


def output(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def run(*args, cwd=None):
    subprocess.run(args, cwd=cwd, check=True)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(asset):
    run("gh", "release", "download", TAG, "-p", asset, "-D", WORK)
    return WORK / asset


def assets():
    repo = os.environ["GITHUB_REPOSITORY"]
    release = output("gh", "api", f"repos/{repo}/releases/tags/{TAG}", "--jq", ".id")
    endpoint = f"repos/{repo}/releases/{release}/assets?per_page=100"
    pages = json.loads(output("gh", "api", "--paginate", "--slurp", endpoint))
    return {a["name"]: a for page in pages for a in page}


def current():
    repo = os.environ["GITHUB_REPOSITORY"]
    tags = output("gh", "api", "--paginate", f"repos/{repo}/releases", "--jq", ".[].tag_name")
    if TAG not in tags.splitlines():
        return {}
    if "stone.index" not in assets():
        raise RuntimeError("Missing published index. Restore it before publishing.")
    key = digest(download("stone.index"))
    return json.loads(download(f"state-{key}.json").read_text())


def obsolete(state, names, marker):
    keep = {marker}
    for item in state.values():
        keep.add(item["file"])
        if "previous" in item:
            keep.add(item["previous"]["file"])
    for name in sorted(set(names) - keep):
        if re.fullmatch(r"state-[a-f0-9]{64}\.json", name) or any(
            re.fullmatch(re.escape(package) + r"-\d[\w.+~-]*-\d+-\d+-x86_64\.stone", name)
            for package in state
        ):
            yield name


def prune(state, marker, index):
    live = assets()
    for path in (marker, index):
        if live[path.name]["digest"] != "sha256:" + digest(path):
            raise ValueError("Published index or marker not verified; cleanup skipped")
    for item in state.values():
        if live[item["file"]]["digest"] != "sha256:" + item["sha256"]:
            raise ValueError("Published package not verified; cleanup skipped")
    for name in obsolete(state, live, marker.name):
        print("Removing superseded asset:", name)
        run("gh", "api", "--method", "DELETE",
            f"repos/{os.environ['GITHUB_REPOSITORY']}/releases/assets/{live[name]['id']}")


def plan(old):
    seeds = json.loads(Path("seed.json").read_text())
    packages = {p.parent.name: p.parent for p in Path("packages").glob("*/prepare_recipe.py")}
    if not packages or old.keys() - packages.keys():
        raise ValueError("Missing package directories; refusing to remove packages")
    changes, errors = {}, []
    for name, folder in sorted(packages.items()):
        if name not in old and name in seeds:
            changes[name] = seeds[name]
            print(name, "import pinned package")
            continue
        previous = old.get(name, {}).get("source", "")
        try:
            source = output(sys.executable, "prepare_recipe.py", previous, cwd=folder)
            if not source:
                raise ValueError("Empty version")
            if source != previous:
                changes[name] = {"source": source}
            print(name, source)
        except (ValueError, subprocess.CalledProcessError) as error:
            print(f"::error::{name} check failed: {error}")
            errors.append(name)
    return dict(old=old, changes=changes, errors=errors)


def build(name, source):
    folder = Path("packages") / name
    if (folder / "verify.sh").exists():
        run("bash", "verify.sh", source, cwd=folder)
    dest = WORK / name
    dest.mkdir()
    run(TOOLS / "bin/boulder", "--yes", "--cache-dir", TOOLS / "cache",
        "--config-dir", TOOLS / "config", "--data-dir", TOOLS / "data",
        "--moss-root", TOOLS / "moss", "build", "--profile", "extras-x86_64",
        "--normal-priority", "--cleanup", "--output", dest, "stone.yaml", cwd=folder)
    report = (dest / "manifest.x86_64.jsonc").read_text().split("\n", 1)[1]
    package = json.loads(report)["packages"][name]
    rules = json.loads((folder / "check.json").read_text())
    if set(rules["files"]) - set(package["files"]):
        raise ValueError("Incomplete package")
    for dep in package.get("depends", []):
        if any(s in dep for s in rules.get("exclude", [])):
            raise ValueError(f"Unexpected dependency: {dep}")
    stone, = dest.glob(f"{name}-*.stone")
    return dict(source=source, file=stone.name, sha256=digest(stone))


def assemble(old, changes, errors):
    state = old.copy()
    OUT.mkdir()
    for name, candidate in changes.items():
        if "repo" in candidate:
            state[name] = candidate
            continue
        try:
            new = build(name, candidate["source"])
            if new["file"] == old.get(name, {}).get("file"):
                raise ValueError("Build did not bump the package filename")
            if name in old:
                new["previous"] = {k: old[name][k] for k in ("file", "sha256", "source")}
            state[name] = new
        except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
            print(f"::error::{name} build failed: {error}")
            errors.append(name)
    if state == old:
        return
    uploads = []
    for name, item in state.items():
        filename = item["file"]
        if Path(filename).name != filename or not filename.startswith(name + "-") or not filename.endswith(".stone"):
            raise ValueError(filename)
        target = OUT / filename
        if item == old.get(name):
            download(filename).rename(target)
        else:
            if "repo" in item:
                repo = item.pop("repo")
                run("curl", "-fsSL", "--retry", "3", "-o", target,
                    f"https://github.com/fernbacher/{repo}/releases/download/repository/{filename}")
            else:
                (WORK / name / filename).rename(target)
            uploads.append(target)
        if target.stat().st_size >= 2**31:
            raise ValueError(f"{filename} exceeds GitHub's per-file limit")
        if digest(target) != item["sha256"]:
            raise ValueError(f"Checksum mismatch: {filename}")
    run(TOOLS / "bin/moss", "index", ".", cwd=OUT)
    index = OUT / "stone.index"
    marker = WORK / f"state-{digest(index)}.json"
    marker.write_text(json.dumps(state, indent=2) + "\n")
    sums = WORK / "SHA256SUMS"
    sums.write_text("".join(f"{digest(p)}  {p.name}\n" for p in sorted(OUT.iterdir())))
    if not old and len(uploads) + 3 > 1000:
        raise ValueError("Too many packages for a GitHub release")
    if not old:
        run("gh", "release", "create", TAG, "--title", "AerynOS packages",
            "--notes", "Unofficial x86_64 moss repository. See README for installation.",
            *uploads, marker, sums, index)
        prune(state, marker, index)
        return
    names = set(assets())
    names.update(p.name for p in [*uploads, marker, sums, index])
    if len(names) > 1000:
        raise ValueError("Release asset limit exceeded; publication stopped before upload")
    run("gh", "release", "upload", TAG, *uploads, "--clobber")
    run("gh", "release", "upload", TAG, marker, sums, "--clobber")
    run("gh", "release", "upload", TAG, index, "--clobber")
    prune(state, marker, index)


if __name__ == "__main__":
    path = WORK / "plan.json"
    if sys.argv[1] == "plan":
        WORK.mkdir(exist_ok=True)
        result = plan(current())
        path.write_text(json.dumps(result))
        if result["changes"]:
            with open(os.environ["GITHUB_OUTPUT"], "a") as stream:
                print("build=true", file=stream)
        elif result["errors"]:
            sys.exit(1)
    elif sys.argv[1] == "publish":
        result = json.loads(path.read_text())
        assemble(**result)
        if result["errors"]:
            sys.exit("Failed packages: " + ", ".join(result["errors"]))
