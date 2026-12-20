package org.rustoliamc.plugintest;

import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;
import org.bukkit.Bukkit;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerItemHeldEvent;
import org.bukkit.permissions.Permission;
import org.bukkit.permissions.PermissionAttachment;
import org.bukkit.permissions.PermissionDefault;
import org.bukkit.permissions.PermissionRemovedExecutor;

/** A private node never used by any command, with a second player as an isolation check. */
final class PermissionProbe implements Listener {
    private static final String KEY = "rustoliaprobe.temporary";
    private static final String MIXED = "RustoliaProbe.Temporary";
    private static final Set<String> MODES = Set.of("perm_grant", "perm_deny", "perm_object", "perm_string",
        "perm_stacked", "perm_duplicate");

    private static final class Session {
        final Player alice;
        final Player bob;
        final String run;
        final String mode;
        final AtomicInteger step = new AtomicInteger();
        final Permission node = new Permission(KEY, PermissionDefault.FALSE);
        volatile PermissionAttachment primary;
        volatile PermissionAttachment selected;
        volatile PermissionRemovedExecutor callback;

        Session(Player alice, Player bob, String run, String mode) {
            this.alice = alice;
            this.bob = bob;
            this.run = run;
            this.mode = mode;
        }
    }

    private final RustoliaProbe plugin;
    private volatile Session active;

    PermissionProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    private static boolean clear(Player p) {
        return !p.isPermissionSet(KEY) && !p.hasPermission(KEY);
    }

    void prepare(Player alice, Player bob, String run, String mode) {
        if (!Bukkit.isOwnedByCurrentRegion(bob) || !clear(alice) || !clear(bob)
                || alice.getInventory().getHeldItemSlot() != 0) {
            throw new IllegalStateException("Expected a new permission and shared region");
        }
        active = new Session(alice, bob, run, mode);
    }

    private void attach(Session s) {
        var actor = s.alice;
        switch (s.mode) {
            case "perm_object", "perm_string" -> {
                s.selected = actor.addAttachment(plugin);
                if (s.mode.equals("perm_object")) s.selected.setPermission(s.node, true);
                else s.selected.setPermission(MIXED, true);
            }
            case "perm_stacked" -> {
                s.primary = actor.addAttachment(plugin, KEY, true);
                s.selected = actor.addAttachment(plugin, MIXED, false);
            }
            case "perm_grant", "perm_duplicate", "perm_deny" ->
                s.selected = actor.addAttachment(plugin, MIXED, !s.mode.equals("perm_deny"));
            default -> throw new IllegalStateException("Unknown temporary permission");
        }
        s.callback = removed -> plugin.emit("\"type\":\"perm_event\",\"run\":\"%s\",\"step\":%d,"
            + "\"same\":%b,\"owner\":%b,\"owned\":%b", s.run, s.step.get(), removed == s.selected,
            removed.getPlugin() == plugin, Bukkit.isOwnedByCurrentRegion(s.alice));
        s.selected.setRemovalCallback(s.callback);
    }

    private String apply(Session s, int step) {
        if (step == 1) {
            attach(s);
            return "added";
        }
        if (s.selected == null) return "missing";
        if (step == 3) return Boolean.toString(s.selected.remove());
        switch (s.mode) {
            case "perm_object" -> {
                s.selected.unsetPermission(s.node);
                return "unset";
            }
            case "perm_string" -> {
                s.selected.unsetPermission(MIXED);
                return "unset";
            }
            case "perm_deny" -> {
                s.alice.removeAttachment(s.selected);
                return "removed";
            }
            default -> {
                return Boolean.toString(s.selected.remove());
            }
        }
    }

    private String state(Session s) {
        Player actor = s.alice;
        PermissionAttachment selected = s.selected;
        int count = 0;
        String attachment = "none";
        Boolean value = null;
        boolean playerInfo = false;
        for (var info : actor.getEffectivePermissions()) {
            if (!KEY.equals(info.getPermission())) continue;
            count++;
            var src = info.getAttachment();
            attachment = src == null ? "default" : src == selected ? "selected" : src == s.primary ? "prior" : "other";
            value = info.getValue();
            playerInfo = info.getPermissible() == actor;
        }
        return "{\"string\":" + actor.hasPermission(MIXED) + ",\"object\":" + actor.hasPermission(s.node)
            + ",\"set\":" + actor.isPermissionSet(KEY) + ",\"object_set\":" + actor.isPermissionSet(s.node)
            + ",\"owner\":" + (selected != null && selected.getPlugin() == plugin)
            + ",\"player\":" + (selected != null && selected.getPermissible() == actor)
            + ",\"listener\":" + (selected != null && selected.getRemovalCallback() == s.callback)
            + ",\"mapped\":" + (selected == null ? null : selected.getPermissions().get(KEY))
            + ",\"count\":" + count + ",\"effective\":" + value + ",\"info_player\":" + playerInfo
            + ",\"attachment\":\"" + attachment + "\",\"isolated\":" + clear(s.bob) + "}";
    }

    private static void checkPlayers(Session s, int step) {
        if (!Bukkit.isOwnedByCurrentRegion(s.alice) || !Bukkit.isOwnedByCurrentRegion(s.bob)
                || s.alice.getInventory().getHeldItemSlot() != step || s.step.get() != step) {
            throw new IllegalStateException("Unexpected permission setup");
        }
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void select(PlayerItemHeldEvent event) {
        var s = active;
        if (s == null || !s.alice.getUniqueId().equals(event.getPlayer().getUniqueId())) return;
        int step = event.getNewSlot();
        if (step < 1 || step > (s.mode.equals("perm_duplicate") ? 3 : 2)
                || event.getPreviousSlot() != step - 1 || !s.step.compareAndSet(step - 1, step)) {
            plugin.failed(s.run, new IllegalStateException("Unexpected permission input"));
            return;
        }
        plugin.onPlayer(s.alice, () -> Bukkit.isOwnedByCurrentRegion(s.alice)).thenCompose(owned ->
            plugin.onPlayer(s.alice, () -> {
                if (!owned) throw new IllegalStateException("Task outside player region");
                checkPlayers(s, step);
                String result;
                try {
                    result = apply(s, step);
                } catch (UnsupportedOperationException unsupported) {
                    result = "unsupported";
                } catch (IllegalArgumentException invalid) {
                    result = "invalid";
                }
                String snapshot = state(s);
                s.alice.sendMessage(s.alice.hasPermission(KEY) ? "Probe node yes" : "Probe node no");
                plugin.emit("\"type\":\"perm_action\",\"run\":\"%s\",\"step\":%d,\"result\":\"%s\",\"state\":%s",
                    s.run, step, result, snapshot);
                return true;
            })
        ).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(s.run, failure);
        });
    }

    void inspect(String run) {
        var s = active;
        if (s == null || !s.run.equals(run) || s.step.get() == 0) {
            throw new IllegalStateException("No permission action");
        }
        int step = s.step.get();
        plugin.onPlayer(s.alice, () -> {
            checkPlayers(s, step);
            plugin.emit("\"type\":\"perm_inspected\",\"run\":\"%s\",\"step\":%d,\"state\":%s",
                run, step, state(s));
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
