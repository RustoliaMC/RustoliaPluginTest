"""Provision a baseline, candidate, and identical Java plugin without starting either server."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "baseline.json").read_text("utf-8"))
CANVAS = BASE["canvas"]
MINECRAFT = BASE["minecraft"]


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def probe_sources():
    directory = ROOT / "probe"
    files = [directory / "build.py", directory / "plugin.yml", *sorted((directory / "src").rglob("*.java"))]
    records = [(p.relative_to(directory).as_posix(), sha256(p)) for p in files]
    return hashlib.sha256(json.dumps(records).encode()).hexdigest()


def command(cwd, *args):
    subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL, check=True)


def compile_probe(out, expected_classpath=None):
    cp = out / "api-classpath.txt"
    jars = cp.read_text(encoding="utf-8").splitlines()
    fingerprint = hashlib.sha256("".join(sha256(Path(jar)) for jar in jars).encode()).hexdigest()
    if expected_classpath is not None and fingerprint != expected_classpath:
        raise RuntimeError("pinned API classpath changed, provision a fresh bundle")
    probe_hash = probe_sources()
    command(ROOT, sys.executable, "probe/build.py", "--classpath-file", cp,
            "--out", out / "Probe.jar")
    return {"probe_sources_sha256": probe_hash, "probe_sha256": sha256(out / "Probe.jar"),
            "classpath_sha256": fingerprint}


def refresh_probe(out):
    out = out.resolve(strict=True)
    manifest = json.loads((out / "manifest.json").read_text())
    if any(manifest[k] != BASE[k] for k in ("minecraft", "canvas", "api_sha256")):
        raise RuntimeError("wrong bundle version, provision a fresh bundle")
    manifest.update(compile_probe(out, manifest["classpath_sha256"]))
    temp = out / "manifest.json.tmp"
    temp.write_text(json.dumps(manifest, indent=2) + "\n")
    temp.replace(out / "manifest.json")
    return manifest


def clean_checkout(path):
    def git(*args):
        return subprocess.check_output(["git", *args], text=True, cwd=path).strip()

    if (Path(git("rev-parse", "--show-toplevel")).resolve() != path
            or git("rev-parse", "--abbrev-ref", "HEAD") != "HEAD"
            or git("status", "--porcelain")):
        raise RuntimeError(f"expected a clean detached Git checkout at {path}")
    return git("rev-parse", "HEAD")


def canvas_checkout(rustolia, dest):
    # Full Rustolia clones normally contain the pinned Canvas commit.
    local = subprocess.run(["git", "cat-file", "-e", CANVAS + "^{commit}"],
                           cwd=rustolia, stderr=subprocess.DEVNULL).returncode == 0
    source = rustolia if local else "https://github.com/CraftCanvasMC/Canvas.git"
    dest.mkdir()
    command(dest, "git", "init", "--quiet")
    command(dest, "git", "fetch", "--no-tags", "--depth=1", source, CANVAS)
    command(dest, "git", "checkout", "--detach", CANVAS)


def paperclip(canvas):
    candidates = []
    for parent in (canvas, canvas / "canvas-server"):
        for jar in (parent / "build/libs").glob("*.jar"):
            with zipfile.ZipFile(jar) as archive:
                # The intermediate bundler has the same launcher class but
                # only the Paperclip artifact contains the patch metadata.
                required = {"META-INF/MANIFEST.MF", "META-INF/download-context", "META-INF/patches.list"}
                if not required.issubset(archive.namelist()):
                    continue
                lines = archive.read("META-INF/MANIFEST.MF").lower().splitlines()
                if any(line.startswith(b"main-class:") and b"paperclip" in line for line in lines):
                    candidates.append(jar)
    if len(candidates) != 1:
        raise RuntimeError(f"expected one Canvas Paperclip launcher, found {candidates}")
    return candidates[0]


def build(rustolia, out, source=None, profile="release"):
    if sys.platform != "linux":
        raise RuntimeError("packaging the paired servers requires Linux")
    java_home = Path(os.environ["JAVA_HOME"]).resolve(strict=True)
    os.environ["PATH"] = str(java_home / "bin") + os.pathsep + os.environ["PATH"]
    version = subprocess.check_output(["javac", "-version"], text=True).split()
    if version[1].split(".")[0] != "25":
        raise RuntimeError("set JAVA_HOME to a JDK 25 installation")
    rustolia = rustolia.resolve(strict=True)
    candidate = clean_checkout(rustolia)
    pin = json.loads((rustolia / "parity/inventory/snapshot.json").read_text())
    if (pin["canvas"], pin["mcVersion"]) != (CANVAS, MINECRAFT):
        raise RuntimeError("upstream reference changed; review Canvas pin, API and client protocol")
    out = out.resolve()
    if any(out.is_relative_to(path) for path in (ROOT, rustolia)):
        raise RuntimeError("keep private bundle output outside Git worktrees")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    if source:
        source = source.resolve(strict=True)
    else:
        source = out / "canvas-src"
        canvas_checkout(rustolia, source)
    if clean_checkout(source) != CANVAS:
        raise RuntimeError(f"Canvas source does not match {CANVAS}")
    gradle = ("./gradlew", "--no-configuration-cache", "--console=plain", "--no-parallel")
    command(source, *gradle, "applyAllPatches")
    cp = out / "api-classpath.txt"
    command(source, *gradle, "-I", ROOT / "servers/api.gradle", f"-Dprobe.classpath={cp}",
            ":canvas-api:exportProbeClasspath", "createPaperclipJar")
    shutil.copyfile(paperclip(source), out / "canvas.jar")
    api = Path(cp.read_text(encoding="utf-8").splitlines()[0])
    command(out, "java", rustolia / "parity/api/ApiDump.java", api, out)
    if (out / "snapshot.tsv").read_bytes() != (rustolia / "parity/api/snapshot.tsv").read_bytes():
        raise RuntimeError("reference API differs from Rustolia's pinned API inventory")
    api_hash = sha256(out / "signatures.tsv")
    if api_hash != BASE["api_sha256"]:
        raise RuntimeError("reference API differs from the test repository's baseline.json")
    probe = compile_probe(out)
    command(rustolia, "bash", "scripts/package-rustolia.sh",
            "--profile", profile, "--out", out / "rustolia")
    manifest = {
        "rustolia": candidate, "canvas": CANVAS, "minecraft": MINECRAFT,
        "api_sha256": api_hash, **probe,
        "canvas_jar_sha256": sha256(out / "canvas.jar"),
        "rustolia_bin_sha256": sha256(out / "rustolia/rustolia"),
        "host_sha256": sha256(out / "rustolia/plugin-host/rustolia-plugin-host.jar"),
        "bridge_sha256": sha256(out / "rustolia/plugin-host/librustolia_jvm.so"),
        "profile": profile,
    }
    # Only a fully provisioned bundle has a manifest.
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--rustolia", type=Path, help="clean detached worktree")
    mode.add_argument("--refresh-probe", type=Path, metavar="BUNDLE", help="recompile only the probe")
    parser.add_argument("--canvas-source", type=Path, help="reuse clean pinned Canvas worktree")
    parser.add_argument("--out", type=Path, help="new private bundle directory")
    parser.add_argument("--profile", choices=["debug", "release"], default="release")
    args = parser.parse_args()
    try:
        if args.refresh_probe:
            if args.out or args.canvas_source:
                parser.error("--refresh-probe takes an existing bundle without --out or --canvas-source")
            print(json.dumps(refresh_probe(args.refresh_probe)))
            return
        if not args.out:
            parser.error("--rustolia requires --out")
        print(json.dumps(build(args.rustolia, args.out, args.canvas_source, args.profile)))
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Build incomplete: {exc}\n")


if __name__ == "__main__":
    main()
