#!/usr/bin/env python3
"""Prepare a review-only upstream update; explicit opt-in to publish a draft PR.

The reviewed checkout is never modified. The candidate is a new Git commit
whose parent is the reviewed fork; only the integration subtree may change.
The default is offline and produces a Git bundle, report and PR body.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from replay_upstream import COMPONENT, git, replay

REPOSITORY = "eduarddeboer/stellantis-cloudflare-login"
REMOTE = f"https://github.com/{REPOSITORY}.git"


def prepare(upstream, base, fork, reviewed, target, out, base_branch, publish=False):
    if target == base:
        raise ValueError("Same-base reproduction does not need a new PR")
    git(fork, "check-ref-format", "--branch", base_branch)
    if base_branch.startswith("-") or base_branch == "HEAD":
        raise ValueError("Explicit base branch required")
    report = replay(upstream, base, fork, reviewed, target, out)
    if report["status"] != "REVIEW_REQUIRED":
        raise ValueError("Replay blocked; see report.json")
    out = out.resolve()
    head = f"review/upstream-{target[:12]}-{reviewed[:12]}"
    title = f"Draft: upstream update {target[:12]}"
    body = (
        f"## Review required\n\n"
        f"- Previous upstream: \`{base}\`\n"
        f"- Reviewed fork: \`{reviewed}\`\n"
        f"- Target upstream: \`{target}\`\n"
        f"- Replayed integration tree: \`{report['tree']}\`\n\n"
        "No acceptance claimed. Review manifest/calendar schema, dependencies, "
        "translations, OAuth contracts and pinned test infrastructure before "
        "running all gates. No automatic merge, release or deployment.\n"
    )
    body_path = out / "pr-body.md"
    body_path.write_text(body)
    with tempfile.TemporaryDirectory(prefix="stellantis-draft-") as tmp:
        work = Path(tmp) / "fork"
        subprocess.run(["git", "clone", "--quiet", "--no-checkout", "--no-hardlinks",
                        "--", str(fork.resolve()), str(work)], check=True)
        git(work, "checkout", "--detach", reviewed)
        git(work, "config", "user.name", "Stellantis upstream review")
        git(work, "config", "user.email", "review@example.invalid")
        git(work, "config", "core.autocrlf", "false")
        git(work, "config", "core.filemode", "true")
        git(work, "switch", "-c", head)
        shutil.rmtree(work / COMPONENT)
        shutil.copytree(out / COMPONENT, work / COMPONENT)
        git(work, "add", "-A", "--", COMPONENT)
        git(work, "diff", "--cached", "--check")
        changes = git(work, "diff", "--cached", "--name-only", "-z").stdout.split(b"\0")
        if not any(changes) or any(p and not p.startswith((COMPONENT + "/").encode()) for p in changes):
            raise ValueError("Empty or out-of-scope candidate")
        tree = git(work, "write-tree").stdout.decode().strip()
        if git(work, "rev-parse", f"{tree}:{COMPONENT}").stdout.decode().strip() != report["tree"]:
            raise ValueError("Candidate tree differs from replay")
        git(work, "commit", "-qm", title)
        candidate = git(work, "rev-parse", "HEAD").stdout.decode().strip()
        if git(work, "rev-parse", "HEAD^").stdout.decode().strip() != reviewed:
            raise ValueError("Candidate parent mismatch")
        git(work, "bundle", "create", str(out / "candidate.bundle"), head, "^" + reviewed)
        git(work, "bundle", "verify", str(out / "candidate.bundle"))
        plan = {"repository": REPOSITORY, "base_branch": base_branch, "head": head,
                "parent": reviewed, "candidate": candidate, "target_upstream": target,
                "component_tree": report["tree"], "status": "REVIEW_REQUIRED",
                "published": False}
        plan_path = out / "pr-plan.json"
        plan_path.write_text(json.dumps(plan, indent=2) + "\n")
        if publish:
            # Explicitly selected network operation. Never push to base or
            # overwrite a review branch; empty lease requires nonexistence.
            subprocess.run(["gh", "auth", "status", "--hostname", "github.com"], check=True)
            actual = git(work, "ls-remote", "--heads", REMOTE, "refs/heads/" + base_branch).stdout.decode().split()
            if actual != [reviewed, "refs/heads/" + base_branch]:
                raise ValueError("Remote base moved or does not match reviewed commit")
            git(work, "push", "--force-with-lease=refs/heads/" + head + ":", REMOTE,
                "HEAD:refs/heads/" + head)
            plan["branch_pushed"] = True
            plan_path.write_text(json.dumps(plan, indent=2) + "\n")
            result = subprocess.run(["gh", "pr", "create", "--draft", "--repo", REPOSITORY,
                                     "--base", base_branch, "--head", head,
                                     "--title", title, "--body-file", str(body_path)],
                                    check=True, capture_output=True, text=True)
            plan["published"] = True
            plan["pr_url"] = result.stdout.strip()
            plan_path.write_text(json.dumps(plan, indent=2) + "\n")
        return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--fork", type=Path, required=True)
    parser.add_argument("--reviewed", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--base-branch", required=True)
    parser.add_argument("--publish-draft", action="store_true")
    args = parser.parse_args()
    print(json.dumps(prepare(args.upstream, args.base, args.fork, args.reviewed,
                             args.target, args.out, args.base_branch, args.publish_draft), indent=2))


if __name__ == "__main__":
    main()
