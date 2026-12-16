#!/usr/bin/env python3
"""Replay the reviewed integration delta onto a pinned upstream commit.

All writes are confined to a disposable Git repository and a new output
directory. No network, source checkout changes, commit push or deployment.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile

COMPONENT = "custom_components/stellantis_vehicles"
SHA = re.compile(r"[0-9a-f]{40}")


def git(repo, *args, check=True, input=None):
    return subprocess.run(
        ["git", "-C", str(repo), *args], input=input, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=check,
    )


def snapshot(repo, sha):
    if not SHA.fullmatch(sha):
        raise ValueError("A full pinned commit SHA is required")
    if git(repo, "rev-parse", "--verify", sha + "^{commit}").stdout.decode().strip() != sha:
        raise ValueError("Commit identity mismatch")
    files = {}
    listing = git(repo, "ls-tree", "-r", "-z", sha, "--", COMPONENT).stdout
    for row in listing.split(b"\0"):
        if not row:
            continue
        meta, raw_path = row.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        path = raw_path.decode("utf-8")
        rel = PurePosixPath(path)
        if (kind != "blob" or mode not in {"100644", "100755"}
                or not path.startswith(COMPONENT + "/")
                or ".." in rel.parts or ".git" in rel.parts):
            raise ValueError(f"Unsupported integration tree entry: {path}")
        files[path] = (mode, git(repo, "cat-file", "blob", oid).stdout)
    if COMPONENT + "/manifest.json" not in files:
        raise ValueError("Missing integration manifest")
    return files


def materialize(repo, files):
    root = repo / COMPONENT
    if root.exists():
        shutil.rmtree(root)
    for name, (mode, content) in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        path.chmod(0o755 if mode == "100755" else 0o644)


def commit(repo, message):
    git(repo, "add", "-A")
    git(repo, "commit", "--allow-empty", "-qm", message)
    return git(repo, "rev-parse", "HEAD").stdout.decode().strip()


def replay(upstream, base, fork, reviewed, target, out):
    original = snapshot(upstream, base)
    delta = snapshot(fork, reviewed)
    destination = snapshot(upstream, target)
    # Never overwrite previous evidence or write inside either source checkout.
    out = out.resolve()
    for source in (upstream.resolve(), fork.resolve()):
        if out == source or source in out.parents:
            raise ValueError("Output must be outside source checkouts")
    out.mkdir(parents=True, exist_ok=False)
    report = {"base": base, "reviewed_fork": reviewed, "target": target,
              "changed": sorted(k for k in original.keys() & delta.keys() if original[k] != delta[k]),
              "added": sorted(delta.keys() - original.keys()),
              "removed": sorted(original.keys() - delta.keys()),
              "status": "BLOCKED"}
    try:
        with tempfile.TemporaryDirectory(prefix="stellantis-replay-") as tmp:
            repo = Path(tmp)
            git(repo, "init", "-q")
            git(repo, "config", "user.name", "Offline replay")
            git(repo, "config", "user.email", "replay@example.invalid")
            git(repo, "config", "core.autocrlf", "false")
            git(repo, "config", "core.filemode", "true")
            materialize(repo, original)
            start = commit(repo, "Pinned upstream")
            materialize(repo, delta)
            end = commit(repo, "Reviewed integration")
            patch = git(repo, "diff", "--binary", "--full-index", "--no-renames",
                        start, end, "--", COMPONENT).stdout
            (out / "integration.patch").write_bytes(patch)
            report["patch_sha256"] = hashlib.sha256(patch).hexdigest()
            git(repo, "checkout", "--detach", "-q", start)
            materialize(repo, destination)
            commit(repo, "Target upstream")
            if patch:
                applied = git(repo, "apply", "--3way", "--index", input=patch, check=False)
                if applied.returncode:
                    report["conflicts"] = git(repo, "diff", "--name-only", "--diff-filter=U").stdout.decode().splitlines()
                    report["apply_diagnostics"] = applied.stderr.decode(errors="replace")
                    return report
            # Verify all staged output is regular component content.
            result_sha = commit(repo, "Replay candidate")
            result = snapshot(repo, result_sha)
            if target == base and result != delta:
                raise ValueError("Same-base replay did not exactly reproduce reviewed tree")
            shutil.copytree(repo / COMPONENT, out / COMPONENT)
            report["status"] = "REPRODUCED" if target == base else "REVIEW_REQUIRED"
            report["files"] = len(result)
            report["tree"] = git(repo, "rev-parse", f"{result_sha}:{COMPONENT}").stdout.decode().strip()
            return report
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--fork", type=Path, required=True)
    parser.add_argument("--reviewed", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = replay(args.upstream, args.base, args.fork, args.reviewed, args.target, args.out)
    print(json.dumps(report, indent=2))
    if report["status"] == "BLOCKED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
