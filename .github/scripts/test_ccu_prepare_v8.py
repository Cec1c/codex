import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    "ccu_prepare_v8", Path(__file__).with_name("ccu-prepare-v8.py")
)
v8 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v8)


class PrepareV8Tests(unittest.TestCase):
    def test_locked_git_source_requires_immutable_revision(self):
        rev = "1" * 40
        lock = f'[[package]]\nname = "v8"\nsource = "git+{v8.REPOSITORY}?rev={rev}#{rev}"\n'
        self.assertEqual(v8.locked_revision(lock), rev)
        for invalid in (lock + lock, lock.replace("rusty_v8", "other"),
                        lock.replace("#1", "#2"), lock.replace(rev, "main")):
            with self.assertRaises(ValueError):
                v8.locked_revision(invalid)
        self.assertIsNone(v8.locked_revision('[[package]]\nname = "v8"\nsource = "registry+crates.io"'))

    def test_gitlinks_are_skipped_and_checksums_are_exact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            git = ["git", "-C", str(root)]
            subprocess.run([*git, "init", "--quiet"], check=True)
            (root / "src").mkdir()
            for name in ("Cargo.toml", "build.rs", "src/lib.rs"):
                (root / name).write_bytes(b"source\n")
            subprocess.run([*git, "-c", "core.autocrlf=false", "add", "."], check=True)
            subprocess.run([*git, "update-index", "--add", "--cacheinfo",
                            "160000," + "2" * 40 + ",third_party/rust"], check=True)
            tree = subprocess.check_output([*git, "write-tree"]).decode().strip()
            dest = root / "wrapper"
            v8.export_crate(root, tree, dest)
            self.assertFalse((dest / "third_party").exists())
            hashes = json.loads((dest / ".cargo-checksum.json").read_text())["files"]
            self.assertEqual(len(hashes), 3)
            self.assertEqual(hashes["src/lib.rs"], hashlib.sha256(b"source\n").hexdigest())
