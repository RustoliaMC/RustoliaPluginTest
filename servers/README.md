# Paired server runner

These commands need a Linux worker. Keep `RPT_STATE` outside both Git trees.
The examples use Bash and assume a dedicated worker account, Python 3.10+,
JDK 25 on `JAVA_HOME` and `PATH`, Git with a build identity, stable Rust,
Cargo, standard Linux build tools and the
[prepared Node client dependencies](../mineflayer/README.md). The wrapper
uses Gradle and Paperclip downloads artifacts on first launch. The test
worlds accept offline players on IPv4 loopback only. Use a disposable
worker with no production files, credentials or untrusted local users.
The server and plugin processes execute with the worker's privileges.

## Build only

From the test repository root, provide a full Rustolia main commit ID in
`RUSTOLIA_SHA` and an absolute private directory in `RPT_STATE`.

```sh
python3 tools/prepare.py "${RUSTOLIA_SHA:?}"
BUNDLE="${RPT_STATE:?}/bundles/$RUSTOLIA_SHA"
```

This creates a clean detached candidate, takes the reference pin from
[baseline.json](../baseline.json), checks Rustolia's inventory against that
pin and obtains the reference source from the candidate's Git history or
the upstream Canvas repository. It runs Canvas's `applyAllPatches` and
`createPaperclipJar`, compiles the probe using only the reference API
and compile dependencies, checks API signatures and invokes
`scripts/package-rustolia.sh` with the JVM host included. A complete
bundle has a `manifest.json`, both server artifacts, `signatures.tsv`
and one `Probe.jar`. A partial build cannot run.

For existing clean, detached sources use `python3 servers/build.py
--rustolia "$CANDIDATE" --canvas-source "$REFERENCE" --out "$BUNDLE"`.
The output must be new. The builds modify generated directories in the
source trees. Do not publish bundles, raw classpaths, logs, or server data.

After a probe source change, run
`python3 servers/build.py --refresh-probe "$BUNDLE"` between trials.
This checks the original compile classpath before replacing the probe
and updating its fingerprints. If the Gradle artifacts have been evicted,
prepare a new bundle instead.

## Manual live trials

Both servers use a fresh whitelist for Alice and Bob. The runner waits for
both client spawns and both Java join callbacks before setting up the world.
Rustolia debug builds use `-Xss16m` in the disposable plugin host to allow
room for unoptimized native calls during startup. Release builds retain
their default stack settings.

To avoid repeated downloads, optionally set `RPT_MOJANG_JAR` to the absolute
path of the vanilla server JAR already downloaded by Gradle. The runner checks
the filename and SHA-256 in Paperclip's download metadata before copying the
JAR into each fresh server's cache. Leave the variable unset to let Paperclip
download the server itself.

The following commands **start servers and bots**. The flag records acceptance
of the [Minecraft EULA](https://aka.ms/MinecraftEULA) in each temporary
world. Use it only if the operator accepts the EULA.

```sh
python3 lab.py run block-break.allow --bundle "$BUNDLE" --accept-eula
python3 lab.py run block-break.cancel --bundle "$BUNDLE" --accept-eula
```

Establish normal breaking on both servers before interpreting cancellation.
The driver runs the reference and candidate sequentially with the same
seed, player names and JAR bytes. Every side uses an empty directory and
a fresh loopback port. The [probe](../probe/README.md) places stone, logs
natural callbacks at each priority, and reads the target on its owning
region after the two clients have sampled it. The runner keeps duplicates
and differences in ordering except the tie between the two HIGH listeners.
Missing events remain visible. The [case validator](../lab/block_break.py)
requires the reference to meet the expected control conditions.

Check `$RPT_STATE/runs/<id>/` for private evidence. Each side retains
`server.log`, `bots.log`, `bots.stderr.log` and, after clean shutdown,
`evidence.json`. Temporary server directories and worlds are discarded.
The pair produces `result.json` only after both sides finish. A timeout,
failed setup, client disconnect or abnormal exit is inconclusive.

For debugging, `python3 servers/run.py --bundle "$BUNDLE" --work "$NEW_DIR"
--mode allow --accept-eula` runs the same pair outside the SQLite workflow.
It returns observations only. Use the lab commands to validate and record
evidence for review.

For an offline protocol check run `python3 -m unittest servers.test_runner`.
It uses mock channels and does not open a port.
