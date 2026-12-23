# Operator and agent runbook

## Before a live run

Use an isolated Linux worker and a dedicated account. Provision JDK 25, Git (including a build identity), stable Rust and Cargo, standard native build tools, Python 3.10+, Node 22+, npm and tar. Set `JAVA_HOME` and put its bin directory first on PATH. Use an absolute `RPT_STATE` outside the repository, on a local filesystem. Complete the [initialization](../README.md#initialize-without-starting-a-campaign). Install and authenticate Codex CLI for supervised turns. GitHub CLI access is needed for upstream reporting. No credentials belong in this repository.

The server and Gradle builds execute upstream code. Only use trusted sources and disposable worlds. The server processes receive a restricted environment. The worker account can still access its files. Keep the test machine separate from production and avoid mounting unrelated repositories or credentials.

### Windows host with a Debian worker

Keep Codex and GitHub authentication and the campaign SQLite database on Windows. For this setup, set `RPT_WORKER` to the absolute path of your local Python SSH helper. The helper is site-specific and lives outside Git. Use `python` for the Windows commands. The supervisor passes these instructions to each investigation.

- `python "$env:RPT_WORKER" status` checks the Debian toolchain and installed bundles.
- `python "$env:RPT_WORKER" prepare SHA` synchronizes the clean committed harness, prepares the exact candidate, refreshes the probe and runs offline checks.
- `python "$env:RPT_WORKER" run SHA CASE --accept-eula` runs the paired scenario on Debian. The helper checks the returned revisions and observations before recording the run in the host ledger.
- `python "$env:RPT_WORKER" logs RUN_ID` reads private worker logs. Use the Windows ledger for tasks, review, verification and export.

Use a dedicated SSH key with a pinned host key and agent forwarding disabled. Keep the worker signed out of Codex and GitHub. Use the Linux build and test commands below only on a Linux host.

## Explicit start

The commands in this section launch a real campaign. Use the EULA flag only after accepting the [Minecraft EULA](https://aka.ms/MinecraftEULA). Choose one mode. Each line below is an alternative.

```sh
# One local investigation. No remote writes.
python3 watch.py --once --accept-eula

# Run continuously, publishing reviewed test work to RustoliaPluginTest only.
python3 watch.py --loop --accept-eula --publish

# Also authorize issues and test-only pull requests against Rustolia main.
python3 watch.py --loop --accept-eula --publish --report
```

The watcher is a foreground process. Use Ctrl+C to stop, preferably between batches. There is no scheduled job or startup registration. Only one watcher can own a state directory. The publication switches specify the agent's instructions, not an operating system permission boundary. Use read-only credentials for local runs. Forks or PRs must never supply the watcher's instructions.

By default the supervisor polls main every 120 seconds between turns. It hands a full commit ID to an isolated Codex thread. It resumes only its stored UUID. `--fresh` starts a new conversation while retaining the database. A turn has a two-hour timeout. Adjust seconds with `--poll`, `--idle` and `--timeout`. The queues are sequential. If several commits arrive during a batch, the next batch targets the latest head. Intermediate commits have no implied result.

| Reason | Work in this turn |
| --- | --- |
| baseline | Establish the normal and cancelled controls, then exercise all enabled scenarios |
| regression | Inspect changes since the last completed head and retest the active suite |
| full | Repeat the suite once per UTC day, including open findings |
| explore | After 15 idle minutes, investigate one uncovered behavior and run a paired experiment |

The supervisor checks the ledger before marking work complete. A completed batch means the agent collected conclusive observations for the requested work. Publication always requires a separate review. Network polling failures retry. A blocked investigation, failed CLI call or timeout stops the loop for inspection. Read the last private session and resolve the cause before restarting. If interrupted, check for orphaned build, server or client processes on the dedicated worker. Never infer a verdict from an incomplete run.

## One investigation

1. Read `python3 lab.py status`, `tasks`, `cases` and `runs --sha "$RUSTOLIA_SHA"`. Use `search --unassigned --kind method` to find missing targets. Record the question, evidence needed and any blockers with `python3 lab.py task "Subject" --state investigating --notes "Plan"`. Update by adding `--id NUMBER` and keep continuity in the notes.
2. Choose the precise inputs and behavior to compare. Review the public contract and the reference implementation. Check the exact Rustolia SHA supplied by the supervisor. Never move a shared checkout. Build once with `python3 tools/prepare.py "$RUSTOLIA_SHA"`. Reuse `$RPT_STATE/bundles/$RUSTOLIA_SHA` when valid. If a build failed, inspect the error and use a new output path. See [server provisioning](../servers/README.md).
3. When extending a test, commit the scenario and harness changes locally before collecting evidence. The captured test SHA must reconstruct the code. Recompile changed probe sources with `python3 servers/build.py --refresh-probe "$BUNDLE"`. Reinstall updated client pins and regenerate client data.
4. Run each trial through the ledger with the same harness revision. The run ID is printed before startup. Inspect both sides with `python3 lab.py show RUN_ID`. Private logs are under `$RPT_STATE/runs/RUN_ID`. Never equate missing packets, disconnects, timeouts, failed preparation or an invalid Canvas result with a confirmed Rustolia defect.
5. For a match, obtain at least two consecutive identical paired trials. For a difference, obtain at least three. Each trial starts fresh server processes. Check the normal control before interpreting cancellation. Investigate client prediction, timing, setup, and test defects independently. Keep unstable evidence local. A reproducible startup failure outside the current driver needs a dedicated startup scenario.
6. Review the evidence. Run `python3 lab.py verify RUN_ID --reviewed` on the latest trial only. The ledger checks the cohort, outcome and revisions. Run `python3 lab.py export` to regenerate [results](../results/). Review the diff and use `python3 lab.py export --check`. These commands never push.
7. Record outstanding work and mark the investigation done or blocked. For a supervised turn give a brief summary with SHA, trials, verified results, remaining questions and a final line of `COMPLETE` or `BLOCKED`. A difference can be conclusive even when a fix is pending.

For the initial pair, after provisioning, repeat each command as needed for independent trials.

```sh
BUNDLE="$RPT_STATE/bundles/$RUSTOLIA_SHA"
python3 lab.py run block-break.allow --bundle "$BUNDLE" --accept-eula
python3 lab.py run block-break.cancel --bundle "$BUNDLE" --accept-eula
```

## Publishing and handoff

With `--publish`, commit the reviewed export after a coherent investigation and push the scenario commits and results together to RustoliaPluginTest main. Confirm origin and branch, review staged files individually and pull fast-forward changes first if needed. Preserve the original test commit hashes. Never force push. Check for competing publications before replacing generated reports.

For a confirmed mismatch, `python3 lab.py draft CASE_ID RUSTOLIA_SHA` writes a private draft. Read the [reporting procedure](reporting.md) before posting. Without `--report`, stop at the draft. An issue closing does not change the recorded behavior. Retest the fixing commit with the same inputs and publish a new reviewed observation.

## Extending the suite

Use one stable scenario ID per behavior. Register each JSON file in [scenarios](../scenarios/) by matching the filename stem to its ID. Use exact `lab.py search` keys for each API declaration exercised directly. The ledger automatically syncs definitions and validates targets on access. Deleting a scenario retires its active mapping while preserving evidence. Keep historical drivers readable.

For a new operation, add a driver in [lab](../lab/) and register it in `lab/evidence.py`. Implement `execute(bundle, work, mode, accept_eula)` and `validate(observations, mode)`. Implement `report_fields(record)` to supply the title, impact, table rows and reproduction steps for the [bug report template](../templates/rustolia-bug.md). Require independent valid Canvas controls, narrowly allowlist public evidence, keep exceptions private and write offline fixture tests for matches, mismatches and inconclusive inputs. Update the Java probe and client protocol for actual new gameplay. Test public event production separately from synthetic dispatch. A case can cover multiple declarations without claiming their entire contract.

## Keeping state

New runs record the Rustolia build profile from the bundle manifest. Verification groups repeats and allow controls by profile. To replay an observation, pass the recorded `--profile release` or `--profile debug` to `tools/prepare.py`. Use a separate state directory or bundle path when comparing two profiles of the same commit.

The first connection upgrades a version 1 ledger in a transaction. Older observations keep their original JSON and remain separate from runs with known profiles. The public summary shows the latest observation per scenario. The JSON history keeps both profiles when both were verified.

Use `python3 lab.py backup` for a consistent local SQLite copy. The watcher also backs up before the first batch of a UTC day. Copy backups to private storage appropriate for the worker. To restore, stop the watcher, place a backup in a new empty state directory as `coverage.sqlite3`, set `RPT_STATE` to that directory and run `python3 lab.py init`. Without a backup, init still restores the versioned public results.

Review private session logs, build directories and backups for disk usage. Keep reproducibility metadata before retiring old bundles. A changed Canvas baseline requires a deliberate reviewed update to the pins, fixtures, ledger and public history. The tooling refuses a mismatched signature digest.
