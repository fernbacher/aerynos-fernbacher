import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import repository as repo


class Publication(unittest.TestCase):
    def test_empty_release_builds_from_upstream_even_at_baseline(self):
        with patch.object(repo, "output", side_effect=lambda *args, cwd: args[-1]) as check:
            result = repo.plan({})
        for name in ("helium-bin", "discord-phoenix-bin", "nuvio-bin"):
            self.assertIn(name, result["changes"])
            self.assertEqual(set(result["changes"][name]), {"source"})
        self.assertGreaterEqual(check.call_count, 3)

    def test_partial_update(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            uploads = []
            def asset(name, version):
                path = root / f"{name}-{version}.stone"
                path.write_text(path.name)
                return dict(file=path.name, source=version, sha256=repo.digest(path))

            old = {name: asset(name, "1") for name in ("bad", "good", "same")}

            def build(name, source):
                if name == "bad":
                    raise ValueError("simulated failure")
                item = asset(name, source)
                (root / name).mkdir()
                (root / item["file"]).rename(root / name / item["file"])
                return item

            def run(*args, cwd=None):
                if cwd:
                    self.assertEqual(sorted(p.name for p in cwd.iterdir()),
                                     ["bad-1.stone", "good-2.stone", "same-1.stone"])
                    (cwd / "stone.index").write_text("index")
                else:
                    uploads.append(args[4].name)

            errors = []
            with patch.multiple(repo, WORK=root, OUT=root / "index", run=run,
                                assets=lambda: {}, prune=lambda *args: None,
                                download=lambda name: root / name, build=build):
                repo.assemble(old, {"bad": {"source": "2"}, "good": {"source": "2"}}, errors)
            state = json.loads(next(root.glob("state-*.json")).read_text())
            self.assertEqual(errors, ["bad"])
            self.assertEqual(state["bad"], old["bad"])
            self.assertEqual(state["good"]["source"], "2")
            self.assertEqual(state["good"]["previous"], old["good"])
            self.assertEqual(uploads[0], "good-2.stone")
            self.assertEqual(uploads[-1], "stone.index")

    def test_missing_recipe_cannot_drop_a_package(self):
        with self.assertRaises(ValueError):
            repo.plan({"missing": {}})

    def test_only_superseded_assets_are_pruned(self):
        files = [f"nuvio-bin-0.1.{v}-beta-1-1-x86_64.stone" for v in range(3)]
        state = {"nuvio-bin": {"file": files[2], "previous": {"file": files[1]}}}
        marker = "state-" + "a" * 64 + ".json"
        stale = "state-" + "b" * 64 + ".json"
        names = files + [marker, stale, "stone.index", "SHA256SUMS", "other-1-1-1-x86_64.stone"]
        self.assertEqual(set(repo.obsolete(state, names, marker)), {files[0], stale})

    def test_bad_live_index_prevents_deletion(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "stone.index"
            path.write_bytes(b"index")
            with patch.object(repo, "assets", return_value={path.name: {"digest": "wrong"}}), \
                    patch.object(repo, "run") as run:
                with self.assertRaises(ValueError):
                    repo.prune({}, path, path)
                run.assert_not_called()
