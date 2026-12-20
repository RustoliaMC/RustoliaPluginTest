"""Create a dedicated detached upstream checkout and build the paired bundle."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.storage import sources_path, state_path
from servers.build import build

UPSTREAM = "https://github.com/RustoliaMC/Rustolia.git"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("sha", help="full Rustolia main SHA")
    cli.add_argument("--profile", choices=("debug", "release"), default="release")
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    if sys.platform != "linux":
        cli.error("the Rustolia JVM host build requires Linux")
    if not re.fullmatch("[a-f0-9]{40}", args.sha):
        cli.error("expected a full lowercase Git SHA")
    os.umask(0o077)
    state = state_path()
    out = args.out or state / "bundles" / args.sha
    if out.exists():
        cli.error("bundle directory already exists, reuse it or supply a new --out")
    worktrees = sources_path()
    worktrees.mkdir(parents=True, exist_ok=True)
    source = worktrees / ("rpt-rustolia-" + args.sha)
    if not source.exists():
        subprocess.run(["git", "clone", "--no-checkout", "--filter=blob:none",
                        "--single-branch", "--branch", "main", UPSTREAM, source], check=True)
        subprocess.run(["git", "checkout", "--detach", args.sha], cwd=source, check=True)
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
    if actual != args.sha:
        cli.error("wrong candidate revision")
    build(source, out, profile=args.profile)
    print(f"Prepared {out.resolve()}")


if __name__ == "__main__":
    main()
