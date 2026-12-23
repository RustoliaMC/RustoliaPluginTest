"""Execute a single explicit two-player trial on pinned Canvas, then Rustolia."""

import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic
import uuid
import zipfile

if __package__:
    from .build import CANVAS, MINECRAFT, ROOT, probe_sources, sha256
    from .channel import controlled
else:
    from build import CANVAS, MINECRAFT, ROOT, probe_sources, sha256
    from channel import controlled

EVENT_KEYS = ("priority", "player", "cancelled", "owned", "material")
SLOT_MODES = ("slot_allow", "slot_cancel")
HOTBAR_MODES = ("hotbar_watch", "hotbar_first", "hotbar_middle", "hotbar_last", "hotbar_same",
                "hotbar_negative", "hotbar_over", "hotbar_reply", "hotbar_noreply", "hotbar_repeat", "hotbar_delayed")
SWAP_MODES = ("swap_allow", "swap_cancel", "swap_replace", "swap_data")
PLACE_MODES = ("place_allow", "place_cancel", "place_deny", "place_snapshot")
SNEAK_MODES = ("sneak_allow", "sneak_cancel")
SPRINT_MODES = ("sprint_allow", "sprint_cancel", "sprint_restore", "sprint_stop", "sprint_veto")
ENDER_MODES = ("ender_allow", "ender_cancel")
CHEST_MODES = ("chest_allow", "chest_cancel", "chest_reason", "chest_view")
WINDOW_MODES = ("window_watch", "window_inventory", "window_player", "window_reason", "window_view")
DISCONNECT_MODES = ("disconnect_idle", "disconnect_chest")
DROP_MODES = ("drop_allow", "drop_cancel", "drop_stack", "drop_replace")
GAME_MODES = ("mode_allow", "mode_cancel", "mode_same", "mode_adventure")
CLICK_MODES = ("click_allow", "click_cancel", "click_deny", "click_right", "click_restore", "click_view")
TRANSFER_MODES = ("click_transfer", "click_watch")
TELEPORT_MODES = ("teleport_allow", "teleport_cause", "teleport_cancel", "teleport_replace")
POTION_MODES = ("potion_add", "potion_cancel", "potion_remove", "potion_veto",
                "potion_stronger", "potion_prevent", "potion_weaker", "potion_force")
SPEED_MODES = tuple(mode.replace("potion_", "potion_speed_") for mode in POTION_MODES)
INDEX_WRITE_MODES = ("writes_single", "writes_forward", "writes_reverse", "writes_repeat", "writes_split",
                     "writes_light", "writes_paced", "writes_empty")
PERSONAL_MODES = ("personal_identity", "personal_sizes", "personal_menu", "personal_inventory",
                  "personal_convert", "personal_types", "personal_occupied", "personal_empty",
                  "personal_titles", "personal_component", "personal_defaults", "personal_creative")
CHANCE_MODES = ("chance_named", "chance_slots", "chance_legacy",
                "chance_setnamed", "chance_setslots", "chance_setlegacy")
HAND_MODES = ("hands_watch", "hands_inventory", "hands_equipment", "hands_slots", "hands_quiet",
              "hands_audible", "hands_silent", "hands_normal", "hands_legacy", "hands_old")
EXTRA_MODES = ("extra_blank", "extra_read", "extra_single", "extra_reset", "extra_full", "extra_long",
               "extra_body", "extra_saddle", "extra_lower", "extra_upper",
               "extra_index_off", "extra_player_off", "extra_player_body", "extra_player_saddle",
               "extra_equipment_off", "extra_equipment_body", "extra_equipment_saddle",
               "extra_padpair", "extra_padfull", "extra_emptyfull", "extra_array_body", "extra_array_saddle",
               "extra_overlong")
ARMOR_MODES = ("armor_empty", "armor_index", "armor_named", "armor_wear", "armor_quiet", "armor_slots",
               "armor_equip", "armor_silent", "armor_array", "armor_outfit", "armor_namedfalse", "armor_slotfalse")
INFO_MODES = ("info_owners", "info_viewers", "info_location", "info_limit", "info_lower", "info_negative",
              "info_zero", "info_previous", "info_contents", "info_iterator", "info_offset", "info_reverse", "info_edit",
              "info_replace_empty", "info_replace_short", "info_replace_full", "info_replace_over",
              "info_replace_storage", "info_replace_trim", "info_iter_first", "info_iter_back", "info_iter_start",
              "info_iter_add", "info_iter_remove", "info_roundtrip", "info_iterable")
STORAGE_MODES = ("storage_merge", "storage_full", "storage_remove", "storage_any", "storage_exact",
                 "storage_material", "storage_slot", "storage_clear", "storage_lookup",
                 "storage_assign", "storage_limit", "storage_invalid", "storage_nullfirst", "storage_nullarray",
                 "storage_contents", "storage_blank", "storage_one", "storage_equipment")
VIEW_WRITE_MODES = ("viewwrite_selected", "viewwrite_inactive", "viewwrite_storage", "viewwrite_offhand",
                    "viewwrite_clear", "viewwrite_empty", "viewwrite_open", "viewwrite_opendirect",
                    "viewwrite_rename", "viewwrite_property", "viewwrite_direct")
CURSOR_MODES = ("cursor_read", "cursor_player", "cursor_view", "cursor_emptyplayer", "cursor_emptyview")
STACK_MODES = ("stack_single", "stack_count", "stack_snowball", "stack_sword", "stack_over", "stack_empty",
               "stack_zero", "stack_negative", "stack_water", "stack_legacy", "stack_amount", "stack_air",
               "stack_noitems", "stack_copyofnull", "stack_nullmaterial")
QUANTITY_MODES = ("quantity_clone", "quantity_copy", "quantity_single", "quantity_three", "quantity_same",
                  "quantity_more", "quantity_nothing", "quantity_type", "quantity_typematch", "quantity_air",
                  "quantity_add", "quantity_increase", "quantity_limit", "quantity_full", "quantity_sword",
                  "quantity_subtract", "quantity_decrease", "quantity_last", "quantity_under")
SEEDED_MODES = (*HAND_MODES, *CHANCE_MODES, *PERSONAL_MODES, *CURSOR_MODES)
READBACK_MODES = (*INFO_MODES, *ARMOR_MODES, *EXTRA_MODES, *SEEDED_MODES)
SINGLE_ACTION_MODES = (*VIEW_WRITE_MODES, *STACK_MODES, *QUANTITY_MODES)
INVENTORY_MODES = (*STORAGE_MODES, *INDEX_WRITE_MODES, *READBACK_MODES, *SINGLE_ACTION_MODES)
PERMISSION_MODES = ("perm_grant", "perm_deny", "perm_string", "perm_object", "perm_stacked", "perm_duplicate")
VISIBILITY_MODES = ("vis_player", "vis_entity", "vis_repeat", "vis_tab", "vis_hidden")
MENDING_MODES = ("mend_bypass", "mend_allow", "mend_direct", "mend_cancel")
XP_MODES = ("xp_points", "xp_mending", "xp_levels", "xp_level", "xp_progress", "xp_lifetime",
            "xp_convert", "xp_display", "xp_fake")
COMMAND_MODES = ("command_allow", "command_cancel", "command_replace", "command_alias",
                 "command_metadata", "command_usage", "arrival_allow", "arrival_pending")
INTERACT_MODES = ("interact_allow", "interact_hit", "interact_cancel", "interact_restore",
                  "interact_deny", "interact_block")
WRITE_MODES = ("write_quiet", "write_default", "write_physics")
MODES = ("allow", "cancel", "restore", "height", *SLOT_MODES, *HOTBAR_MODES, *SWAP_MODES, *PLACE_MODES,
         *SNEAK_MODES, *SPRINT_MODES, *ENDER_MODES, *CHEST_MODES, *WINDOW_MODES, *WRITE_MODES, *DISCONNECT_MODES, *DROP_MODES,
         *GAME_MODES, *INTERACT_MODES, *COMMAND_MODES, *CLICK_MODES, *TRANSFER_MODES, *TELEPORT_MODES, *XP_MODES,
         *MENDING_MODES, *VISIBILITY_MODES, *POTION_MODES, *SPEED_MODES,
         "scheduled_slot", "scheduled_empty", "scheduled_index", "scheduled_snapshot", "empty_hands",
         *PERMISSION_MODES, *INVENTORY_MODES)
PLACE_KEYS = ("priority", "hand", "item", "placed", "replaced", "against", "actor",
              "owned", "same_coords", "can_build", "cancelled")
SNAPSHOT_KEYS = ("priority", "owned", "actor", "anchored", "state_world", "state_block", "replaced")
# Offline profiles used by the two Mineflayer clients on the pinned reference.
PLAYERS = [
    {"name": "Alice", "uuid": "10920508-d5d8-3eed-93d2-92f193afe7d7"},
    {"name": "Bob", "uuid": "faa5dca3-c3d4-354b-ae1b-dde9e5a14b3b"},
]


def validate_bundle(bundle):
    manifest = json.loads((bundle / "manifest.json").read_text())
    if (manifest["canvas"], manifest["minecraft"]) != (CANVAS, MINECRAFT):
        raise RuntimeError("wrong Canvas version in bundle")
    if manifest["probe_sources_sha256"] != probe_sources():
        raise RuntimeError("probe source changed since provisioning, rebuild the bundle")
    files = {
        "api": "signatures.tsv", "probe": "Probe.jar", "canvas_jar": "canvas.jar",
        "rustolia_bin": "rustolia/rustolia",
        "host": "rustolia/plugin-host/rustolia-plugin-host.jar",
        "bridge": "rustolia/plugin-host/librustolia_jvm.so",
    }
    for key, rel in files.items():
        if sha256(bundle / rel) != manifest[key + "_sha256"]:
            raise RuntimeError(f"bundle artifact changed: {rel}")
    return manifest


def properties(port):
    return (f"server-ip=127.0.0.1\nserver-port={port}\nonline-mode=false\n"
            "white-list=true\nenforce-secure-profile=false\nenable-rcon=false\nenable-query=false\n"
            "level-seed=123456789\nlevel-name=world\ngamemode=creative\n"
            "view-distance=4\nsimulation-distance=4\nspawn-protection=0\n"
            "max-players=2\ndifficulty=peaceful\n")


def marker(line):
    _, sep, payload = line.partition("RPT {")
    if not sep:
        return None
    item = json.loads("{" + payload)
    if item["type"] == "error":
        raise RuntimeError(f"probe error: {item['reason']}")
    return item


def ready(server, side, port):
    deadline = monotonic() + 360
    probe = listening = False
    while not (probe and listening):
        line = server.receive(deadline)
        record = marker(line)
        if record and record["type"] == "ready":
            probe = True
        if side == "canvas" and "Done (" in line:
            listening = True
        if side == "rustolia" and f"RUSTOLIA READY 127.0.0.1:{port}" in line:
            listening = True


def wait_for_joins(server):
    # A client's spawn packet can precede plugin-visible player registration.
    missing = {player["name"] for player in PLAYERS}
    deadline = monotonic() + 60
    while missing:
        record = marker(server.receive(deadline))
        if record and record.get("type") == "join":
            name = record["player"]
            if name not in missing:
                raise RuntimeError(f"unexpected or repeated join for {name}")
            missing.remove(name)


def observe_hotbar(server, bots, run, mode="hotbar_watch"):
    events = []

    def collect(phase):
        server.send(f"rpt inspect {run}")
        deadline = monotonic() + 30
        while True:
            row = marker(server.receive(deadline))
            if not row or row.get("run") != run:
                continue
            if row["type"] == "hotbar_" + phase:
                return {k: row[k] for k in ("action", "selected", "hand")}
            if row["type"] != "slot_event":
                raise RuntimeError("Unexpected slot response")
            events.append({k: row[k] for k in ("priority", "previous", "next", "owned", "cancelled", "selected")})

    reply = mode.removeprefix("hotbar_")
    options = {"reply": reply} if reply in ("reply", "noreply", "repeat", "delayed") else {}
    before = bots.request("hotbar-start", 38, **options)
    immediate = collect("now")
    if options:
        immediate["callbacks"] = len(events)
    extra = {}
    if reply == "delayed":
        waiting = bots.request("hotbar-wait", 12)
        sample = collect("later")
        extra["waiting"] = dict(client=waiting, server=sample, callbacks=len(events))
    client = bots.request("hotbar-finish", 10)
    later = collect("later")
    return dict(events=events, before=before, immediate=immediate, client=client, later=later, **extra)


def observe_inventory(server, bots, run, *, swap, tagged=False):
    action, kind = ("swap-hands", "swap") if swap else ("select-slot", "slot")
    fields = ("main", "off") if swap else ("previous", "next", "selected")
    view = bots.request("swap-tagged" if tagged else action, 30)
    server.send(f"rpt inspect {run}")
    events = []
    deadline = monotonic() + 30
    while True:
        item = marker(server.receive(deadline))
        if not item or item.get("run") != run:
            continue
        if item["type"] == kind + "_event":
            events.append({k: item[k] for k in ("priority", "cancelled", "owned", *fields)})
        elif item["type"] == kind + "_inspected":
            if swap:
                result = {"events": events, "server": [item["main"], item["off"]],
                          "actor": view["actor"], "observer": view["observer"]}
                if tagged:
                    result["checks"] = {**item["checks"], "actor_amounts": view["actor_amounts"],
                                        "observer_amounts": view["observer_amounts"]}
                return result
            return {"events": events, "server_slot": item["selected"], "server_hand": item["hand"],
                    "actor_slot": view["selected"], "actor": view["actor"], "observer": view["observer"],
                    "corrections": view["corrections"]}


def observe_sprint(server, bots, run, target, mode):
    events, states = [], []
    for start in ([True, False] if mode in ("sprint_stop", "sprint_veto") else [True]):
        view = bots.request("sprint", 30, **target, start=start)
        server.send(f"rpt inspect {run}")
        deadline = monotonic() + 30
        while True:
            item = marker(server.receive(deadline))
            if not item or item.get("run") != run:
                continue
            if item["type"] == "sprint_event":
                keys = ("priority", "proposed", "before", "cancelled", "owned", "handlers")
                events.append(dict(start=start, **{k: item[k] for k in keys}))
            elif item["type"] == "sprint_inspected":
                states.append(dict(server=item["sprinting"], actor_input=view["actor_input"], observer=view["observer"]))
                break
    return dict(events=events, states=states)


def observe_sneak(server, bots, run, target):
    view = bots.request("sneak", 30, **target)
    server.send(f"rpt inspect {run}")
    inputs, events = [], []
    deadline = monotonic() + 30
    while True:
        item = marker(server.receive(deadline))
        if not item or item.get("run") != run:
            continue
        if item["type"] == "player_input":
            inputs.append({k: item[k] for k in ("flags", "owned", "handlers")})
        elif item["type"] == "sneak_event":
            keys = ("priority", "proposed", "before", "cancelled", "owned", "handlers")
            events.append({k: item[k] for k in keys})
        elif item["type"] == "sneak_inspected":
            return dict(inputs=inputs, events=events, flags=item["flags"], server=item["sneaking"],
                        actor_input=view["actor_input"], observer=view["observer"])


def observe_window(server, bots, run, target):
    events = []

    def collect(until):
        deadline = monotonic() + 30
        while True:
            row = marker(server.receive(deadline))
            if not row or row.get("run") != run:
                continue
            if row["type"] == until:
                return row
            if row["type"] != "chest_event":
                raise RuntimeError("Unexpected inventory close response")
            fields = ("player", "priority", "cancelled", "owned", "handlers", "sync")
            if row["priority"] == "CLOSE":
                fields += ("reason",)
            events.append({k: row[k] for k in fields})

    bots.request("chest-place", 30, **target)
    opened = bots.request("chest-open", 15, player="Alice", **target)
    bots.request("chest-watch", 5)
    server.send(f"rpt view {run} Alice")
    action = collect("window_action")
    client = bots.request("chest-sample", 10)
    server.send(f"rpt inspect {run}")
    final = collect("window_later")
    return dict(opened=opened, events=events, before=action["before"], action=action["action"],
                after=action["after"], client=client, later=final["later"])


def observe_chest(server, bots, run, target, mode):
    clients, events, views = [], [], []
    ender = mode in ENDER_MODES
    prefix = "ender" if ender else "chest"
    if ender:
        view_fields = ("owned", "item", "count", "size", "kind", "view_type")
        event_fields = (*view_fields, "reason", "view")
    else:
        view_fields = ("kind", "view_type", "size", "empty", "bottom")
        event_fields = ("owned", "handlers", "sync")
        if mode == "chest_view":
            event_fields += (*view_fields, "inventory", "viewer")

    def collect(until):
        deadline = monotonic() + 30
        while True:
            item = marker(server.receive(deadline))
            if not item or item.get("run") != run:
                continue
            if item["type"] == prefix + "_event":
                keys = ("player", "priority", "cancelled", *event_fields)
                if mode == "chest_reason" and item["priority"] == "CLOSE":
                    keys += ("reason",)
                events.append({k: item[k] for k in keys})
            elif item["type"] == until:
                return item

    bots.request(prefix + "-place", 30, **target)
    for player in ("Alice", "Bob"):
        clients.append(bots.request(prefix + "-open", 15, player=player, **target))
        if ender or mode == "chest_view":
            server.send(f"rpt view {run} {player}")
            sample = collect(prefix + "_view")
            if sample["player"] != player:
                raise RuntimeError("Unexpected chest viewer")
            views.append({k: sample[k] for k in ("player", *view_fields, "viewer")})
        bots.request(prefix + "-close", 10, player=player)
    server.send(f"rpt inspect {run}")
    final = collect(prefix + "_inspected")
    result = dict(events=events, clients=clients, views=views)
    if ender:
        return dict(**result, before=final["before"], after=final["after"])
    return dict(**result, closed=final["closed"])


def observe_disconnect(server, bots, run, target, mode):
    chest = mode == "disconnect_chest"
    if chest:
        bots.request("chest-place", 30, **target)
        window = bots.request("chest-open", 15, player="Alice", **target)
        if window != dict(opened=True, size=27, item="air", count=0, rest_empty=True, other_closed=True):
            raise RuntimeError("Expected one empty 27-slot chest before disconnect")
    client = bots.request("disconnect", 30, chest=chest)
    server.send(f"rpt inspect {run}")
    events = []
    deadline = monotonic() + 30
    while True:
        item = marker(server.receive(deadline))
        if not item or item.get("run") != run:
            continue
        if item["type"] == "disconnect_event":
            keys = ("priority", "reason", "sync", "owned")
            keys += ("inventory",) if item["priority"] == "CLOSE" else ("handlers",)
            events.append({k: item[k] for k in keys})
        elif item["type"] == "disconnect_inspected":
            keys = ("alice_online", "alice_found", "bob_online", "bob_found", "count", "listed")
            return dict(events=events, client=client, server={k: item[k] for k in keys})


def observe_drop(server, bots, run, target, mode):
    view = bots.request("drop", 25, stack=mode == "drop_stack", **target)
    server.send(f"rpt inspect {run}")
    events = []
    deadline = monotonic() + 30
    while True:
        item = marker(server.receive(deadline))
        if not item or item.get("run") != run:
            continue
        if item["type"] == "drop_event":
            keys = ("priority", "cancelled", "owned", "handlers", "hand", "dropped", "rejected")
            events.append({k: item[k] for k in keys})
        elif item["type"] == "drop_inspected":
            return dict(events=events, hand=item["hand"], same_slot=item["same_slot"], total=item["total"],
                        clients=view["clients"], same_entities=view["same_entities"])


def observe_mode(server, bots, run, target):
    view = bots.request("change-mode", 30, **target)
    server.send(f"rpt inspect {run}")
    events, applied = [], []
    deadline = monotonic() + 30
    while True:
        item = marker(server.receive(deadline))
        if not item or item.get("run") != run:
            continue
        if item["type"] == "mode_event":
            keys = ("priority", "current", "proposed", "cause", "cancelled", "owned", "handlers", "during_call")
            events.append({k: item[k] for k in keys})
        elif item["type"] == "mode_applied":
            applied.append(item["current"])
        elif item["type"] == "mode_inspected":
            if len(applied) != 1 or item["slot"] != 1:
                raise RuntimeError("Expected exactly one request from the second hotbar slot")
            return dict(events=events, applied=applied[0], later=item["current"], flight=item["flight"],
                        flying=item["flying"], actor=view["actor"], observer=view["observer"], bob=view["bob"])


def observe_interact(server, bots, run, target, mode):
    view = bots.request("place", 35, **target)
    server.send(f"rpt inspect {run}")
    deadline = monotonic() + 30
    events, placements = [], []
    while True:
        row = marker(server.receive(deadline))
        if not row or row.get("run") != run:
            continue
        if row["type"] == "interact_event":
            keys = ("priority", "action", "hand", "face", "has_block", "has_item", "block_item",
                    "stone", "dirt", "stack", "block_use", "item_use", "cancelled", "handlers", "owned")
            if mode == "interact_hit":
                keys += ("relative", "absolute")
            entry = {k: row[k] for k in keys}
            entry["target"] = all(row[k] == target[k] for k in ("x", "y", "z"))
            events.append(entry)
        elif row["type"] == "interact_place":
            placements.append(dict(after=len(events), cancelled=row["cancelled"]))
        elif row["type"] == "inspected":
            return dict(events=events, placements=placements, world=row["material"],
                        actor=view["actor"], observer=view["observer"])


def observe_command(server, bots, run, target, mode):
    arrival = mode.startswith("arrival_")
    if arrival:
        view = bots.request("arrival", 40, **target, pending=mode == "arrival_pending")
    else:
        view = bots.request("player-command", 30, **target, alias=mode == "command_alias")
    server.send(f"rpt inspect {run}")
    deadline = monotonic() + 30
    events, calls = [], []
    completions = 0
    while True:
        row = marker(server.receive(deadline))
        if not row or row.get("run") != run:
            continue
        if row["type"] == "arrival_done":
            completions += 1
        elif row["type"] == "command_event":
            fields = ("priority", "message", "cancelled", "owned", "handlers")
            events.append({k: row[k] for k in fields})
        elif row["type"] == "command_call":
            fields = ("actor", "sender", "owned", "name", "route", "args")
            if mode == "command_metadata":
                fields += ("primary", "alias", "plugin", "aliases", "label", "description", "usage")
            calls.append(dict(after=len(events), **{k: row[k] for k in fields}))
        elif row["type"] == "inspected":
            if row["material"] != target["material"]:
                raise RuntimeError("Command platform changed unexpectedly")
            if arrival:
                if completions != 1:
                    raise RuntimeError("Expected one successful teleport")
                return dict(events=events, calls=calls, actor=view["actor"], observer=view["observer"],
                            order=view["order"])
            return dict(events=events, calls=calls, actor=view["actor"], observer=view["observer"])


def observe_click(server, bots, run, target, mode):
    client = bots.request("inventory-click", 30, **target, right=mode == "click_right")
    server.send(f"rpt inspect {run}")
    deadline = monotonic() + 30
    events = []
    while True:
        row = marker(server.receive(deadline))
        if not row or row.get("run") != run:
            continue
        if row["type"] == "click_event":
            fields = ("priority", "owned", "handlers", "click", "action", "raw", "slot", "hotbar",
                      "category", "left", "right", "shift", "current", "cursor", "result", "cancelled")
            if mode == "click_view":
                fields += ("type_name", "viewer", "bottom", "converted", "slot_type", "stack", "view_cursor")
            events.append({k: row[k] for k in fields})
        elif row["type"] == "click_inspected":
            return dict(events=events, hand=row["hand"], cursor=row["cursor"], actor=client["actor"],
                        carried=client["carried"], observer=client["observer"])


def observe_transfer(server, bots, run, target, mode):
    events, states = [], []
    for step in ("pickup", "deposit"):
        view = (bots.request("inventory-click", 30, **target, right=False) if step == "pickup"
                else bots.request("inventory-deposit", 30))
        server.send(f"rpt inspect {run}")
        deadline = monotonic() + 30
        while True:
            row = marker(server.receive(deadline))
            if not row or row.get("run") != run:
                continue
            if row["type"] == "observed_click":
                events.append(dict(step=step, raw=row["raw"]))
            if row["type"] == "transfer_inspected":
                state = dict(step=step, hand=row["hand"], next_slot=row["next_slot"], actor=view["actor"],
                             observer=view["observer"], carried=view["carried"])
                if step == "deposit":
                    state["second"] = view["second"]
                if mode == "click_transfer":
                    state.update(cursor=row["cursor"], view_cursor=row["view_cursor"])
                states.append(state)
                break
    return dict(events=events, states=states)


def observe_teleport(server, bots, run, target):
    view = bots.request("teleport", 30, **target)
    events, post, player_events, completion = [], [], 0, None
    deadline = monotonic() + 30
    while True:
        row = marker(server.receive(deadline))
        if not row or row.get("run") != run:
            continue
        if row["type"] == "teleport_event":
            fields = ("priority", "cause", "from", "to", "cancelled", "owned", "handlers")
            events.append({k: row[k] for k in fields})
        elif row["type"] == "teleport_post":
            fields = ("cause", "from", "to", "owned", "handlers")
            post.append(dict(after=len(events), **{k: row[k] for k in fields}))
        elif row["type"] == "teleport_player":
            player_events += 1
        elif row["type"] == "teleport_done":
            if completion is not None:
                raise RuntimeError("Duplicate teleport completion")
            completion = dict(success=row["success"], post_seen=row["post_seen"], after=len(events))
            server.send(f"rpt inspect {run}")
        elif row["type"] == "teleport_inspected":
            if completion is None:
                raise RuntimeError("Unexpected teleport inspection")
            return dict(events=events, post=post, player_events=player_events, **completion,
                        location=row["location"], actor=view["actor"], observer=view["observer"], bob=view["bob"])


def observe_mending(server, bots, run, target):
    view = bots.request("mending", 30, **target)
    server.send(f"rpt inspect {run}")
    events, applied = [], None
    deadline = monotonic() + 30
    while True:
        row = marker(server.receive(deadline))
        if not row or row.get("run") != run:
            continue
        if row["type"] == "mend_event":
            fields = ("priority", "damage", "repair", "consumed", "hand", "cancelled", "owned", "handlers")
            events.append({k: row[k] for k in fields})
        elif row["type"] == "mend_applied":
            if applied is not None:
                raise RuntimeError("Duplicate mending trigger")
            applied = dict(result=row["result"], remaining=row["remaining"], immediate=row["state"])
        elif row["type"] == "mend_inspected":
            if applied is None:
                raise RuntimeError("Mending operation missing")
            return dict(**applied, events=events, later=row["state"], actor=view["actor"], tool=view["tool"],
                        observed_tool=view["observed_tool"], observer_clear=view["observer_clear"])


def observe_visibility(server, bots, run, target):
    events, steps = [], []
    for step in (1, 2):
        view = bots.request("visibility", 30, **target, step=step)
        server.send(f"rpt inspect {run}")
        deadline = monotonic() + 30
        action = None
        while True:
            row = marker(server.receive(deadline))
            if not row or row.get("run") != run or not row["type"].startswith("vis_"):
                continue
            if row["step"] != step:
                raise RuntimeError("Unexpected visibility step")
            if row["type"] == "vis_event":
                keys = ("step", "kind", "bob", "alice", "owned", "handlers", "visible")
                events.append({k: row[k] for k in keys})
            elif row["type"] == "vis_action":
                if action is not None:
                    raise RuntimeError("Duplicate visibility action")
                action = dict(result=row["result"], immediate=row["state"])
            elif row["type"] == "vis_inspected":
                if action is None:
                    raise RuntimeError("Missing visibility action")
                clients = {k: view[k] for k in ("alice_entity", "bob_entity", "alice_tab", "bob_tab")}
                steps.append(dict(**action, later=row["state"], **clients))
                break
    return dict(events=events, steps=steps)


def observe_potion(server, bots, run, target, mode):
    events, steps = [], []
    for step in ((1,) if mode.endswith(("_add", "_cancel")) else (1, 2)):
        view = bots.request("potion", 30, **target, step=step, speed=mode in SPEED_MODES)
        server.send(f"rpt inspect {run}")
        deadline = monotonic() + 30
        action = None
        while True:
            row = marker(server.receive(deadline))
            if not row or row.get("run") != run or not row["type"].startswith("potion_"):
                continue
            if row["step"] != step:
                raise RuntimeError("Unexpected potion step")
            if row["type"] == "potion_event":
                keys = ("step", "priority", "action", "plugin", "source", "modified", "old", "new",
                        "override", "cancelled", "owned", "handlers")
                events.append({k: row[k] for k in keys})
            elif row["type"] == "potion_action":
                if action is not None:
                    raise RuntimeError("Duplicate potion trigger")
                action = dict(result=row["result"], immediate=row["state"])
            elif row["type"] == "potion_inspected":
                if action is None:
                    raise RuntimeError("Potion trigger missing")
                fields = ("actor", "actor_flag", "observer", "observer_flag", "observer_clear")
                clients = {k: view[k] for k in fields}
                steps.append(dict(**action, later=row["state"], **clients))
                break
    return dict(events=events, steps=steps)


def observe_permission(server, bots, run, target, mode):
    steps, events = [], []
    for step in range(1, 4 if mode == "perm_duplicate" else 3):
        view = bots.request("permission", 30, **target, step=step)
        server.send(f"rpt inspect {run}")
        deadline = monotonic() + 30
        action = None
        while True:
            row = marker(server.receive(deadline))
            if not row or row.get("run") != run:
                continue
            if row.get("step") != step:
                raise RuntimeError("Unexpected permission input")
            if row["type"] == "perm_event":
                events.append({k: row[k] for k in ("step", "same", "owner", "owned")})
            elif row["type"] == "perm_action" and action is None:
                action = dict(result=row["result"], immediate=row["state"])
            elif row["type"] == "perm_inspected" and action is not None:
                steps.append(dict(**action, later=row["state"], actor=view["actor"], observer=view["observer"]))
                break
            else:
                raise RuntimeError("Unexpected permission response")
    return dict(steps=steps, events=events)


def personal_game_mode(mode):
    if mode == "personal_creative":
        return "creative"
    if mode in PERSONAL_MODES or mode in SINGLE_ACTION_MODES or mode in CURSOR_MODES:
        return "survival"
    return None


def observe_storage(server, bots, run, target, mode):
    from lab import extra, inventory_info, player_storage, storage_write
    indexed = mode in INDEX_WRITE_MODES
    armor = mode in ARMOR_MODES
    if mode in SEEDED_MODES or mode in SINGLE_ACTION_MODES:
        before = player_storage.initial("contents")
    elif mode in EXTRA_MODES:
        before = extra.initial(mode.removeprefix("extra_"))
    elif armor:
        before = player_storage.initial("blank")
    elif indexed:
        before = storage_write.initial()
    elif mode in INFO_MODES:
        before = inventory_info.initial(mode.removeprefix("info_"))
    else:
        before = player_storage.initial(mode.removeprefix("storage_"))
    timing = {"paced": True} if mode == "writes_paced" else {}
    if armor:
        timing["armor"] = True
    if mode in CURSOR_MODES:
        timing["cursor"] = True
    if game_mode := personal_game_mode(mode):
        timing["gameMode"] = game_mode
    view = bots.request("storage", 30, **target, before=before, **timing)
    server.send(f"rpt inspect {run}")
    result = {k: view[k] for k in ("actor", "actor_hand", "observer", "observer_off")}
    if mode in EXTRA_MODES:
        # Mineflayer maps hidden inventory indices 41 and 42 to visible window slots.
        # Compare storage in Java and use clients only for hand observations here.
        result["actor_off"] = result.pop("actor")["off"]
    if armor:
        result.update(armor=view["armor"], observer_armor=view["observer_armor"])
    if mode in CURSOR_MODES:
        result.update(actor_cursor=view["actor_cursor"], observer_cursor=view["observer_cursor"])
    deadline = monotonic() + 30
    for phase in ("storage_action", "storage_inspected"):
        while True:
            row = marker(server.receive(deadline))
            if not row or row.get("run") != run:
                continue
            if row["type"] != phase:
                raise RuntimeError("Unexpected storage response")
            if phase == "storage_action":
                result.update(before=row["before"], immediate=row["after"], result=row["result"])
            else:
                result["later"] = row["state"]
                if mode in READBACK_MODES:
                    result["readback"] = row["readback"]
            break
    return storage_write.summarize(result, mode.removeprefix("writes_")) if indexed else result


def observe_empty_hands(server, bots, run, target):
    from lab.empty_hand import HANDS
    view = bots.request("alternate-slot", 30, **target, first=True, slot=1, empty=True)
    evidence = {k: "air" if view[k] == "air" else "other" for k in ("actor", "observer")}
    server.send(f"rpt inspect {run}")
    deadline = monotonic() + 30
    for phase in ("event", "later"):
        while True:
            row = marker(server.receive(deadline))
            if not row or row.get("run") != run:
                continue
            if row["type"] != "empty_hands" or row["phase"] != phase:
                raise RuntimeError("Unexpected empty hand response")
            evidence[phase] = {k: row[k] for k in (*HANDS, "storage", "same")}
            break
    return evidence


def observe_scheduled_slot(server, bots, run, target, empty=False, index_only=False, snapshot=False):
    from lab.scheduled_slot import INDEX_SAMPLES, SAMPLES, SNAPSHOT_SAMPLES, summarize, summarize_snapshot

    def receive(kind):
        deadline = monotonic() + 30
        while True:
            row = marker(server.receive(deadline))
            if not row or row.get("run") != run:
                continue
            if row["type"] != kind:
                raise RuntimeError("Unexpected scheduled slot response")
            return row

    samples = []
    count = SNAPSHOT_SAMPLES if snapshot else INDEX_SAMPLES if index_only else SAMPLES
    action = "snapshot-slot" if snapshot else "alternate-slot"
    for n in range(1, count + 1):
        view = bots.request(action, 30, **target, slot=n % (3 if empty else 2), first=n == 1,
                            empty=empty, sample=n if index_only or snapshot else 0)
        samples.append((receive("scheduled_slots"), view))
    server.send(f"rpt inspect {run}")
    if receive("scheduled_count")["total"] != count:
        raise RuntimeError("Wrong number of hotbar events")
    return summarize_snapshot(samples) if snapshot else summarize(samples, empty, index_only)


def observe_experience(server, bots, run, target):
    view = bots.request("experience", 30, **target)
    server.send(f"rpt inspect {run}")
    events, applied = [], None
    deadline = monotonic() + 30
    while True:
        row = marker(server.receive(deadline))
        if not row or row.get("run") != run:
            continue
        if row["type"] == "xp_event":
            events.append({k: row[k] for k in ("before", "after", "level", "owned", "handlers", "returned")})
        elif row["type"] == "xp_applied":
            if applied is not None:
                raise RuntimeError("Duplicate experience trigger")
            applied = dict(result=row["result"], immediate=row["state"])
        elif row["type"] == "xp_inspected":
            if applied is None:
                raise RuntimeError("Experience operation missing")
            return dict(**applied, events=events, later=row["state"], actor=view["actor"],
                        observer_clear=view["observer_clear"])


def observe(server, bots, mode, run):
    """Gather evidence without treating a missing event as proof of success."""
    server.send(f"rpt prepare {run} {mode}")
    deadline = monotonic() + 60
    while True:
        prepared = marker(server.receive(deadline))
        if prepared and prepared.get("run") == run and prepared["type"] == "prepared":
            break
    if mode in HOTBAR_MODES:
        if prepared["mode"] != mode:
            raise RuntimeError("Unexpected hotbar fixture")
        return observe_hotbar(server, bots, run, mode)
    if mode in SLOT_MODES or mode in SWAP_MODES:
        if prepared["mode"] != mode:
            raise RuntimeError("unexpected inventory fixture")
        return observe_inventory(server, bots, run, swap=mode in SWAP_MODES, tagged=mode == "swap_data")
    target = {key: prepared[key] for key in ("x", "y", "z", "material")}
    if prepared["mode"] != mode or target["material"] != "stone":
        raise RuntimeError("unexpected block fixture")
    if mode in WINDOW_MODES:
        return observe_window(server, bots, run, target)
    if mode in ENDER_MODES or mode in CHEST_MODES:
        return observe_chest(server, bots, run, target, mode)
    if mode in DISCONNECT_MODES:
        return observe_disconnect(server, bots, run, target, mode)
    if mode in DROP_MODES:
        return observe_drop(server, bots, run, target, mode)
    if mode in GAME_MODES:
        return observe_mode(server, bots, run, target)
    if mode in COMMAND_MODES:
        return observe_command(server, bots, run, target, mode)
    if mode in CLICK_MODES:
        return observe_click(server, bots, run, target, mode)
    if mode in TRANSFER_MODES:
        return observe_transfer(server, bots, run, target, mode)
    if mode in TELEPORT_MODES:
        return observe_teleport(server, bots, run, target)
    if mode in XP_MODES:
        return observe_experience(server, bots, run, target)
    if mode in ("scheduled_slot", "scheduled_empty", "scheduled_index"):
        return observe_scheduled_slot(server, bots, run, target, mode != "scheduled_slot", mode == "scheduled_index")
    if mode == "scheduled_snapshot":
        return observe_scheduled_slot(server, bots, run, target, snapshot=True)
    if mode == "empty_hands":
        return observe_empty_hands(server, bots, run, target)
    if mode in INVENTORY_MODES:
        return observe_storage(server, bots, run, target, mode)
    if mode in PERMISSION_MODES:
        return observe_permission(server, bots, run, target, mode)
    if mode in POTION_MODES or mode in SPEED_MODES:
        return observe_potion(server, bots, run, target, mode)
    if mode in VISIBILITY_MODES:
        return observe_visibility(server, bots, run, target)
    if mode in MENDING_MODES:
        return observe_mending(server, bots, run, target)
    if mode in INTERACT_MODES:
        return observe_interact(server, bots, run, target, mode)
    if mode in SNEAK_MODES:
        return observe_sneak(server, bots, run, target)
    if mode in SPRINT_MODES:
        return observe_sprint(server, bots, run, target, mode)
    place = mode in PLACE_MODES
    action = "place" if place else "break"
    if mode in WRITE_MODES:
        action = "break-write" if mode == "write_quiet" else "break-write-control"
    view = bots.request(action, 35, **target)
    samples = None
    if place:
        target["z"] += 1  # Dirt goes against the stone's south face.
    # Require an independently scheduled world read, even if MONITOR never fired.
    server.send(f"rpt inspect {run}")
    deadline = monotonic() + 30
    before, after = [], None
    events = []
    while True:
        record = marker(server.receive(deadline))
        if not record or record.get("run") != run:
            continue
        if record["type"] == ("place_event" if place else "event"):
            if any(record[k] != target[k] for k in ("x", "y", "z")):
                raise RuntimeError("target mismatch in event stream")
            fields = PLACE_KEYS if place else EVENT_KEYS
            if mode == "place_snapshot":
                fields = SNAPSHOT_KEYS
            events.append({key: record[key] for key in fields})
        elif mode in WRITE_MODES and record["type"] == "writes":
            if samples is not None:
                raise RuntimeError("duplicate block samples")
            samples = dict(writes=record["writes"], later=record["later"], alice=view["alice"], bob=view["bob"])
        elif mode == "height" and record["type"] == "height_before":
            before.append(record["table"])
        elif mode == "height" and record["type"] == "height_after":
            if after is not None:
                raise RuntimeError("duplicate post-break height reading")
            after = record["table"]
        elif record["type"] == "inspected":
            world = record["material"]
            break
    # Both HIGH listeners are at the same priority. Do not reorder distinct
    # priorities or remove duplicate events, as they are observable differences.
    for i in range(1, len(events)):
        if events[i - 1]["priority"] == "HIGH_IGNORE" and events[i]["priority"] == "HIGH":
            events[i - 1], events[i] = events[i], events[i - 1]
    result = {"events": events, "world": world, "actor": view["actor"], "observer": view["observer"]}
    if mode == "height":
        result.update(before=before, after=after)
    if mode in WRITE_MODES:
        result["samples"] = samples
    return result


def collect_failure_logs(directory, destination):
    # The bundled Java host changes its working directory to tmp/session.*.
    # Its last exception can be in a log file even when stdout ends silently.
    for root in (directory, *directory.glob("tmp/session.*")):
        for log in [root / "logs/latest.log", root / "logs/crash-latest.log", *root.glob("hs_err_pid*.log")]:
            if not log.is_file() or not log.resolve().is_relative_to(directory.resolve()):
                continue
            name = "root" if root == directory else root.name
            with log.open("rb") as stream:
                stream.seek(max(0, log.stat().st_size - 512 * 1024))
                (destination / f"{name}-{log.name}").write_bytes(stream.read())


def one_side(bundle, work, mode, side):
    logs = work / side
    logs.mkdir()
    with TemporaryDirectory(dir=logs, prefix="server-") as tmp:
        try:
            evidence = trial(bundle, Path(tmp), mode, side)
        except Exception:
            try:
                collect_failure_logs(Path(tmp), logs)
            except OSError as error:
                print(f"Could not retain diagnostic logs: {error}", file=sys.stderr)
            raise
    (logs / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    return evidence


def seed_paperclip_cache(directory, source):
    """Reuse the vanilla server download only if this exact launcher expects it."""
    with zipfile.ZipFile(directory / "canvas.jar") as jar:
        digest, _, name = jar.read("META-INF/download-context").decode().strip().split("\t")
    if name != f"mojang_{MINECRAFT}.jar" or sha256(source) != digest:
        raise RuntimeError("Cached Minecraft server does not match Canvas Paperclip")
    cache = directory / "cache"
    cache.mkdir()
    shutil.copyfile(source, cache / name)


def stage_rustolia(bundle, directory):
    shutil.copytree(bundle / "rustolia", directory, dirs_exist_ok=True)
    # Unoptimized native frames can exhaust the default 1 MiB Java thread
    # stack during world creation. The packaged launcher reads jvm.args.
    if json.loads((bundle / "manifest.json").read_text())["profile"] == "debug":
        with (directory / "plugin-host/jvm.args").open("x") as args:
            args.write("-Xss16m\n")


def trial(bundle, directory, mode, side):
    if side == "rustolia":
        stage_rustolia(bundle, directory)
        argv = ["./rustolia", "--accept-eula"]
    else:
        shutil.copyfile(bundle / "canvas.jar", directory / "canvas.jar")
        if cached := os.environ.get("RPT_MOJANG_JAR"):
            seed_paperclip_cache(directory, Path(cached))
        argv = ["java", "-Xmx2G", "-Dterminal.jline=false", "-Dterminal.ansi=false",
                "-jar", "canvas.jar", "--nogui"]
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
        (directory / "server.properties").write_text(properties(port))
        (directory / "whitelist.json").write_text(json.dumps(PLAYERS))
        (directory / "eula.txt").write_text("eula=true\n")
        (directory / "plugins").mkdir()
        shutil.copyfile(bundle / "Probe.jar", directory / "plugins/Probe.jar")
    with controlled(argv, directory, "server") as server:
        ready(server, side, port)
        with controlled(["node", ROOT / "mineflayer/controller.js"], directory, "bots") as bots:
            bots.request("join", 80, port=port)
            wait_for_joins(server)
            evidence = observe(server, bots, mode, uuid.uuid4().hex)
            bots.request("quit", 10)
            bots.finish(10)
        server.send("stop")
        server.finish(90)
    return evidence


def run_pair(bundle: Path, work: Path, mode: str, accept_eula: bool) -> dict:
    if accept_eula is not True:
        raise RuntimeError("explicit EULA acceptance required")
    if mode not in MODES:
        raise RuntimeError("unknown scenario mode")
    if sys.platform != "linux":
        raise RuntimeError("the packaged runner requires Linux")
    bundle = bundle.resolve()
    work = work.resolve()
    try:
        if work.is_relative_to(bundle) or work.is_relative_to(ROOT):
            raise RuntimeError("keep disposable runs outside the bundle and test repository")
        manifest = validate_bundle(bundle)
        work.mkdir(mode=0o700, parents=True, exist_ok=False)
        (work / "run.json").write_text(json.dumps({**manifest, "mode": mode}, indent=2) + "\n")
        result = {side: one_side(bundle, work, mode, side) for side in ("canvas", "rustolia")}
        (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        return result
    except (OSError, KeyError, ValueError, TypeError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"incomplete run at {work}: {exc}") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--mode", choices=MODES, required=True)
    parser.add_argument("--accept-eula", action="store_true", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(run_pair(**vars(args))))
    except RuntimeError as exc:
        parser.exit(1, f"Inconclusive: {exc}\n")


if __name__ == "__main__":
    main()
