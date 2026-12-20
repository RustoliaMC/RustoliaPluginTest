package org.rustoliamc.plugintest;

import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;
import org.bukkit.Bukkit;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.HandlerList;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerHideEntityEvent;
import org.bukkit.event.player.PlayerItemHeldEvent;
import org.bukkit.event.player.PlayerShowEntityEvent;

/** Alice's two slot selections request a one-way change for Bob and then its reversal. */
final class VisibilityProbe implements Listener {
    private static final Set<String> MODES = Set.of("vis_player", "vis_entity", "vis_repeat", "vis_tab", "vis_hidden");
    private record Session(Player alice, Player bob, String run, String mode, AtomicInteger step) {}
    private final RustoliaProbe plugin;
    private volatile Session active;

    VisibilityProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    private boolean listening(HandlerList list) {
        for (var listener : list.getRegisteredListeners()) {
            if (listener.getPlugin() == plugin) return true;
        }
        return false;
    }

    void prepare(Player alice, Player bob, String run, String mode) {
        if (!Bukkit.isOwnedByCurrentRegion(bob) || !Bukkit.isOwnedByCurrentRegion(alice)
                || alice.getInventory().getHeldItemSlot() != 0 || !alice.canSee(bob)
                || !bob.canSee(alice) || !bob.canSee((Entity) alice)) {
            throw new IllegalStateException("Expected two visible players in a shared region");
        }
        if (!listening(PlayerHideEntityEvent.getHandlerList()) || !listening(PlayerShowEntityEvent.getHandlerList())) {
            throw new IllegalStateException("Missing visibility listeners");
        }
        active = new Session(alice, bob, run, mode, new AtomicInteger());
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void hide(PlayerHideEntityEvent event) {
        if (active == null) return;
        observe("hide", event.getPlayer(), event.getEntity(), event.getHandlers() == PlayerHideEntityEvent.getHandlerList());
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void show(PlayerShowEntityEvent event) {
        if (active == null) return;
        observe("show", event.getPlayer(), event.getEntity(), event.getHandlers() == PlayerShowEntityEvent.getHandlerList());
    }

    private void observe(String kind, Player viewer, Entity target, boolean handlers) {
        var s = active;
        if (s == null || s.step.get() < 1) return;
        try {
            boolean bob = s.bob.getUniqueId().equals(viewer.getUniqueId());
            boolean alice = s.alice.getUniqueId().equals(target.getUniqueId());
            if (!bob && !alice) return;
            plugin.emit("\"type\":\"vis_event\",\"run\":\"%s\",\"step\":%d,\"kind\":\"%s\","
                + "\"bob\":%b,\"alice\":%b,\"handlers\":%b,\"owned\":%b,\"visible\":%b",
                s.run, s.step.get(), kind, bob, alice, handlers, Bukkit.isOwnedByCurrentRegion(viewer),
                viewer.canSee(target));
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(s.run, e);
        }
    }

    private String action(Session s, boolean hide) {
        Player viewer = s.bob, target = s.alice;
        switch (s.mode) {
            case "vis_entity" -> {
                if (hide) viewer.hideEntity(plugin, target);
                else viewer.showEntity(plugin, target);
            }
            case "vis_player", "vis_repeat", "vis_hidden" -> {
                int times = s.mode.equals("vis_repeat") ? 2 : 1;
                for (int i = 0; i < times; i++) {
                    if (hide) viewer.hidePlayer(plugin, target);
                    else viewer.showPlayer(plugin, target);
                }
                if (hide && s.mode.equals("vis_hidden")) {
                    try {
                        return Boolean.toString(viewer.listPlayer(target));
                    } catch (IllegalStateException expected) {
                        return "illegal_state";
                    }
                }
            }
            case "vis_tab" -> {
                return Boolean.toString(hide ? viewer.unlistPlayer(target) : viewer.listPlayer(target));
            }
            default -> throw new IllegalStateException("Unsupported visibility mode");
        }
        return "ok";
    }

    private static String state(Session s) {
        String listed = "";
        if (s.mode.equals("vis_tab")) {
            try {
                listed = ",\"listed\":" + s.bob.isListed(s.alice);
            } catch (UnsupportedOperationException unsupported) {
                listed = ",\"listed\":null";
            }
        }
        return "{\"player\":" + s.bob.canSee(s.alice) + ",\"entity\":" + s.bob.canSee((Entity) s.alice)
            + ",\"reverse\":" + s.alice.canSee(s.bob) + listed + "}";
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void select(PlayerItemHeldEvent event) {
        var s = active;
        if (s == null || !s.alice.getUniqueId().equals(event.getPlayer().getUniqueId())) return;
        int step = event.getNewSlot();
        if ((step != 1 && step != 2) || event.getPreviousSlot() != step - 1
                || !s.step.compareAndSet(step - 1, step)) {
            plugin.failed(s.run, new IllegalStateException("Unexpected visibility trigger"));
            return;
        }
        plugin.onPlayer(s.bob, () -> {
            if (!Bukkit.isOwnedByCurrentRegion(s.alice) || s.alice.getInventory().getHeldItemSlot() != step) {
                throw new IllegalStateException("Player or selection changed");
            }
            String result;
            try {
                result = action(s, step == 1);
            } catch (UnsupportedOperationException unsupported) {
                result = "unsupported";
            }
            plugin.emit("\"type\":\"vis_action\",\"run\":\"%s\",\"step\":%d,\"result\":\"%s\",\"state\":%s",
                s.run, step, result, state(s));
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(s.run, failure);
        });
    }

    void inspect(String run) {
        var s = active;
        if (s == null || !s.run.equals(run) || s.step.get() < 1) throw new IllegalStateException("No visibility action");
        plugin.onPlayer(s.bob, () -> {
            if (!Bukkit.isOwnedByCurrentRegion(s.alice)) throw new IllegalStateException("Player left region");
            plugin.emit("\"type\":\"vis_inspected\",\"run\":\"%s\",\"step\":%d,\"state\":%s",
                s.run, s.step.get(), state(s));
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
