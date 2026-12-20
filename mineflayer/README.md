# Mineflayer clients

These are two offline players for disposable local servers. The Python
driver supplies a loopback port and coordinates them with the Java probe.
The controller connects only on a `join` request.

## Prepare dependencies

Use Node 22 or newer, npm and `tar`. Run from this directory.

```sh
npm ci --ignore-scripts
npm run data
npm test
```

These commands install dependencies and run mock tests. They do not create
clients. Run the data step after every clean install.

The lockfile pins the 26.3 development stack used in
[Mineflayer PR 4206](https://github.com/PrismarineJS/mineflayer/pull/4206),
including its protocol, chunk and physics dependencies. The extra step
checks the SHA-256 of the pinned [data archive](https://github.com/suisarbre/minecraft-data/tree/312f3cada17a7d9e2e1a1834fe26f17296163096),
extracts the data into the installed npm package and regenerates its index.
For a cached copy use `npm run data -- /path/to/archive.tar.gz`.
Check any changed checksum against reviewed source before updating the pin.
The generated registry must support protocol 777 and 26.3 player actions.

## Controller protocol

The driver invokes `node mineflayer/controller.js` from the repository root.
Send one JSON object per line, waiting for a response before the next request.
Use the port and coordinates supplied by the runner and probe. Example messages:

```jsonl
{"id":1,"action":"join","port":25565}
{"id":2,"action":"break","x":7,"y":201,"z":-9,"material":"stone"}
{"id":3,"action":"quit"}
```

1. Join spawns Alice and Bob. Wait for the Java probe's prepared record
   before sending the break request.
2. Break waits until both creative clients reach their assigned positions
   and see stone. Alice faces the block and sends one creative start-dig
   action. The controller predicts air in Alice's replica, then waits for
   the server acknowledgement and samples both clients twice. Bob only
   observes. The two samples must agree for each player.
3. Quit disconnects both players. Closing stdin also requests cleanup.

Successful responses contain `id`, `ok: true` and a `result` object. A break
result contains `actor` and `observer` material names. Errors have `ok: false`
and an `error` string. Discard that session as inconclusive. Diagnostics
belong on stderr.

The controller deliberately has no expected cancellation mode. Compare the
observed replicas with the independent Bukkit world and event observations.
The client action relies on the pinned Mineflayer sequence and prediction
helpers to avoid sending a second finish action in creative mode. Recheck
both control cases on Canvas when changing the client stack. Replica
samples describe settled block state, not every transient packet, sound or
animation.
