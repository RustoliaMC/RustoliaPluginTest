"""Compile a reproducible API-only probe JAR, without starting a server."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent


def classpath(args):
    if args.classpath:
        paths = [Path(entry) for entry in args.classpath.split(os.pathsep) if entry]
    else:
        manifest = args.classpath_file
        paths = []
        for line in manifest.read_text(encoding="utf-8-sig").splitlines():
            for entry in line.strip().split(os.pathsep):
                if entry:
                    paths.append(manifest.parent / entry)

    paths = [p.resolve(strict=True) for p in paths]
    # Reject server/host implementations even if present among dependency artifacts.
    forbidden = ("net/minecraft/", "org/bukkit/craftbukkit/", "io/papermc/paper/plugin/manager/")
    providers = []
    for p in paths:
        if p.suffix.lower() != ".jar" or not p.is_file():
            raise SystemExit(f"Expected a compile dependency JAR: {p}")
        with ZipFile(p) as dep:
            names = dep.namelist()
            if p.name.startswith("rustolia-") or any(name.startswith(forbidden) for name in names):
                raise SystemExit(f"Implementation JAR in API classpath: {p}")
            if "org/bukkit/Bukkit.class" in names:
                providers.append(p)
    if len(providers) != 1:
        raise SystemExit("Provide exactly one Canvas API JAR plus its compile dependencies")
    return os.pathsep.join(map(str, paths))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--classpath", help="Canvas API and dependency JARs separated by OS path separator")
    source.add_argument("--classpath-file", type=Path, help="JAR paths relative to the list file")
    parser.add_argument("--out", type=Path, required=True, help="Destination plugin JAR")
    parser.add_argument("--java-home", type=Path, default=os.environ.get("JAVA_HOME"))
    args = parser.parse_args()
    cp = classpath(args)
    out = args.out.resolve()
    if out.suffix.lower() != ".jar" or str(out) in cp.split(os.pathsep):
        parser.error("--out must be a separate .jar file")
    out.parent.mkdir(parents=True, exist_ok=True)
    javac = str(args.java_home / "bin" / "javac") if args.java_home else "javac"
    sources = sorted((ROOT / "src").rglob("*.java"))
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        classes = Path(tmp) / "classes"
        classes.mkdir()
        subprocess.run([javac, "--release", "25", "-encoding", "UTF-8", "-proc:none",
                        "-classpath", cp, "-d", str(classes), *map(str, sources)], check=True)
        jar = Path(tmp) / "probe.jar"
        with ZipFile(jar, "w") as archive:
            for path in [ROOT / "plugin.yml", *sorted(classes.rglob("*.class"))]:
                name = path.name if path.suffix == ".yml" else path.relative_to(classes).as_posix()
                archive.writestr(ZipInfo(name), path.read_bytes())
        jar.replace(out)
    print(out)


if __name__ == "__main__":
    main()
