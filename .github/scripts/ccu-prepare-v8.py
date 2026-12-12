"""Use the locked V8 Rust wrapper with the verified prebuilt runtime.

Cargo otherwise checks out Chromium submodules, including test snapshots that
exceed Windows path limits. No files from the submodules are needed when
setup-rusty-v8 supplies the prebuilt library and generated bindings.
"""

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

REPOSITORY = "https://github.com/openai-oss-forks/rusty_v8.git"


def locked_revision(lock):
    packages = [p for p in lock.split("[[package]]") if '\nname = "v8"\n' in p]
    if not packages:
        return None
    if len(packages) != 1:
        raise ValueError("ambiguous v8 dependency")
    source = re.search(r'^source = "([^"]+)"', packages[0], re.MULTILINE)
    if source and source[1].startswith("registry+"):
        return None
    pattern = r"git\+" + re.escape(REPOSITORY) + r"\?rev=([0-9a-f]{40})#\1"
    match = source and re.fullmatch(pattern, source[1])
    if not match:
        raise ValueError("expected a full locked rusty_v8 git revision")
    return match[1]


def export_crate(repository, revision, dest):
    git = ["git", "-C", str(repository)]
    entries = subprocess.check_output([*git, "ls-tree", "-r", "-z", revision])
    checksums = {}
    dest.mkdir(parents=True)
    with subprocess.Popen([*git, "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as reader:
        try:
            for entry in entries.split(b"\0"):
                if not entry:
                    continue
                meta, raw = entry.decode().split("\t", 1)
                mode, kind, oid = meta.split()
                if mode == "160000" and kind == "commit":
                    continue
                path = PurePosixPath(raw)
                if (mode not in ("100644", "100755") or kind != "blob"
                        or path.is_absolute() or ".." in path.parts
                        or "\\" in raw or ":" in raw or raw == ".cargo-checksum.json"):
                    raise ValueError(f"unexpected V8 source entry {raw}")
                reader.stdin.write((oid + "\n").encode())
                reader.stdin.flush()
                actual, typ, size = reader.stdout.readline().split()
                content = reader.stdout.read(int(size))
                expected = hashlib.sha1(b"blob " + size + b"\0" + content).hexdigest()
                if (actual.decode() != oid or typ != b"blob" or expected != oid
                        or reader.stdout.read(1) != b"\n"):
                    raise ValueError(f"incorrect V8 git object {oid}")
                output = dest / path
                output.parent.mkdir(parents=True, exist_ok=True)
                with output.open("xb") as stream:
                    stream.write(content)
                if mode == "100755":
                    output.chmod(0o755)
                checksums[raw] = hashlib.sha256(content).hexdigest()
        finally:
            reader.stdin.close()
        if reader.wait() != 0:
            raise RuntimeError("git cat-file failed")
    if not {"Cargo.toml", "build.rs", "src/lib.rs"}.issubset(checksums):
        raise ValueError("missing V8 crate files")
    (dest / ".cargo-checksum.json").write_text(
        json.dumps({"files": checksums, "package": None}), encoding="utf-8"
    )
    print(f"Verified {len(checksums)} V8 source files at {revision}")


def prepare(lockfile, home):
    revision = locked_revision(lockfile.read_text(encoding="utf-8"))
    if revision is None:
        return
    home.mkdir(parents=True, exist_ok=True)
    repository = home / "v8.git"
    subprocess.run(["git", "init", "--bare", str(repository)], check=True)
    git = ["git", "-C", str(repository)]
    subprocess.run([*git, "fetch", "--depth=1", "--no-tags", "--no-recurse-submodules",
                    REPOSITORY, revision], check=True)
    if subprocess.check_output([*git, "rev-parse", "FETCH_HEAD"]).decode().strip() != revision:
        raise ValueError("wrong V8 commit")
    vendor = home.resolve() / "vendor"
    export_crate(repository, revision, vendor / "v8")
    with (home / "config.toml").open("x", encoding="utf-8") as config:
        config.write(f'[source.v8-locked]\ngit = "{REPOSITORY}"\nrev = "{revision}"\n'
                     'replace-with = "verified-v8"\n[source.verified-v8]\n'
                     f'directory = {json.dumps(vendor.as_posix())}\n')


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
