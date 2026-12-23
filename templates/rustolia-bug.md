<!-- Suggested title: [Java API] {title} -->
<!-- Review the impact and reproduction. Search Rustolia issues and PRs for duplicates. Remove these comments before submission. -->

## Impact

{impact}

## Expected and observed behavior

| Observation | Canvas (expected) | Rustolia (observed) |
| --- | --- | --- |
{rows}

The same difference appeared in **{trials} consecutive paired trials** with the same plugin JAR and player inputs.

## Steps to reproduce

{steps}

The [scenario]({source}/blob/{harness}/scenarios/{case_id}.json) and [Java probe]({source}/tree/{harness}/probe) use the public Java API.

<details>
<summary>Replay the paired test on Linux</summary>

Start in a clean RustoliaPluginTest clone with the [build prerequisites]({source}/blob/{harness}/servers/README.md) and a fresh absolute `RPT_STATE` directory outside the clone. Use the EULA flag only if you accept the [Minecraft EULA](https://aka.ms/MinecraftEULA).

```sh
git checkout --detach {harness}
export RUSTOLIA_SHA={rustolia}
python3 lab.py init
npm --prefix mineflayer ci --ignore-scripts
npm --prefix mineflayer run data
python3 tools/prepare.py "$RUSTOLIA_SHA"{profile_arg}
python3 lab.py run {case_id} --bundle "$RPT_STATE/bundles/$RUSTOLIA_SHA" --accept-eula
```

</details>

## Tested versions

- Rustolia [`{rustolia}`](https://github.com/RustoliaMC/Rustolia/commit/{rustolia}){profile_label}
- Canvas [`{canvas}`](https://github.com/CraftCanvasMC/Canvas/commit/{canvas})
- Minecraft Java {minecraft}, protocol {protocol}
- [RustoliaPluginTest]({source}/tree/{harness}) · `{case_id}` · {date} UTC

<details>
<summary>API members, plugin fingerprint and paired observations</summary>

{members}

Probe JAR SHA-256 `{probe}`

```json
{observations}
```

</details>

_Report prepared with Codex using RustoliaPluginTest._
