# RustoliaPluginTest

Can a Java plugin built for Canvas run unchanged on Rustolia? This project compares the same plugin JAR on both servers and records what the plugin and two players observe. It covers the public Java plugin API. NMS, CraftBukkit internals and native Rust or WASM plugins are outside the scope.

**[Verified results](results/README.md)** · [Scenario definitions](scenarios/) · [Runbook](docs/agent.md) · [Server builds](servers/README.md) · [Rustolia bug report template](templates/rustolia-bug.md)

## What gets tested

The first two scenarios exercise a real block break and a cancelled break. Alice tries to mine stone while Bob watches. The Java probe logs listener priorities, cancellation, player identity and region ownership. Both Mineflayer clients sample their block views, then an independent Bukkit read checks the world. A healthy Canvas control is required before a difference counts.

The hotbar scenarios check whether Alice can select a diamond instead of a stick and what happens when a listener cancels the change. They compare the event slots and cancellation flags, inventory reads on Alice's scheduler, correction packets and the item Bob sees in Alice's hand.

The hand-swap scenarios compare the destinations in `PlayerSwapHandItemsEvent` with the final equipment. A listener can allow the swap, cancel it, or replace the main-hand item with an emerald and clear the off hand.

The [reference](baseline.json) is Minecraft 26.3, protocol 777. The inventory has 2,174 public types, 12,842 methods, 18,589 fields and 1,188 constructors. Each overload has its own JVM descriptor. The inventory is a backlog. A passing scenario proves only the behavior it exercises.

| Component | Purpose |
| --- | --- |
| [Java probe](probe/) | Public Canvas API plugin, compiled once per bundle |
| [Mineflayer](mineflayer/) | Two local clients using pinned 26.3 development builds |
| [Paired runner](servers/) | Disposable worlds, loopback connections and clean shutdown |
| [Local ledger](database/schema.sql) | SQLite inventory, investigations, trials, observations, reviews and Codex sessions |
| [Public history](results/verified.json) | Reviewed results, versioned with the scenarios that produced them |

## Initialize without starting a campaign

Use Python 3.10+, Git, JDK 25 with `JAVA_HOME` set, Node.js 22+, npm and tar. The following setup downloads pinned inputs, checks their hashes and runs fixture tests only. No Codex login, Minecraft server or active bot is required for these steps.

```sh
git clone https://github.com/RustoliaMC/RustoliaPluginTest.git
cd RustoliaPluginTest
export RPT_STATE="$HOME/.local/state/rustolia-plugin-test"
python3 lab.py init
python3 lab.py status
python3 lab.py search BlockBreakEvent
python3 lab.py search org.bukkit.inventory --kind method --unassigned --limit 20
python3 -m unittest discover -v
npm --prefix mineflayer ci --ignore-scripts
npm --prefix mineflayer run data
npm --prefix mineflayer test
python3 lab.py export --check
```

`init` obtains the public Canvas API JAR and Rustolia's pinned [ApiDump reader](https://github.com/RustoliaMC/Rustolia/blob/f7d54a920aba41cc4cf672e20fdfd1e5a5112405/parity/api/ApiDump.java). It validates the resulting signatures against Rustolia's API digest. For offline initialization use `python3 lab.py init --signatures /path/to/signatures.tsv`. The same digest is required.

The database lives outside the repository in `RPT_STATE`. In an `agent/worktrees` workspace the default is the sibling state directory `agent/plugin-test`. Elsewhere it defaults to `~/.local/state/rustolia-plugin-test`. A fresh initialization restores public evidence. Private tasks, logs, trial histories and thread IDs require a [backup](docs/agent.md#keeping-state).

## Running policy

All execution is opt-in. The GitHub workflow runs only by manual dispatch and checks the harness without starting Minecraft or Codex. A Git push cannot start the watcher. The [operator runbook](docs/agent.md) covers the separate Linux worker, one-shot runs, continuous operation, publication and recovery.

The testing agent chooses experiments, inspects failures and writes regression tests. It may report confirmed incompatibilities and propose test-only changes against Rustolia main when explicitly enabled. Production fixes belong to the Rustolia maintainers.
