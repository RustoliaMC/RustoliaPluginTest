package org.rustoliamc.plugintest;

import io.canvasmc.canvas.event.EntityPostTeleportAsyncEvent;
import io.canvasmc.canvas.event.EntityTeleportAsyncEvent;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import org.bukkit.Bukkit;
import org.bukkit.Location;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.HandlerList;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerItemHeldEvent;
import org.bukkit.event.player.PlayerTeleportEvent;

/** One scheduled teleport inside the platform's loaded chunk. */
final class TeleportProbe implements Listener {
    private static final Set<String> MODES = Set.of("teleport_allow", "teleport_cancel", "teleport_replace",
        "teleport_cause");
    private record Session(Player actor, String run, String mode, Location start, AtomicBoolean requested,
                           AtomicBoolean postSeen) {
        String position(Location location) {
            if (location == null || !start.getWorld().equals(location.getWorld())) return "other";
            double x = location.getX() - start.getX(), z = location.getZ() - start.getZ();
            if (Math.abs(location.getY() - start.getY()) > 0.001) return "other";
            if (Math.abs(x) < 0.001 && Math.abs(z) < 0.001) return "start";
            if (Math.abs(x - 3) < 0.001 && Math.abs(z) < 0.001) return "requested";
            if (Math.abs(x - 2) < 0.001 && Math.abs(z + 1) < 0.001) return "redirected";
            return "other";
        }
    }

    private final RustoliaProbe plugin;
    private volatile Session active;
    private boolean registered;

    TeleportProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    void prepare(Player actor, String run, String mode) {
        if (actor.getInventory().getHeldItemSlot() != 0) throw new IllegalStateException("Expected slot zero");
        if (!registered) {
            Bukkit.getPluginManager().registerEvents(new AsyncEvents(), plugin);
            registered = true;
        }
        if (!listening(PlayerTeleportEvent.getHandlerList()) || !listening(EntityTeleportAsyncEvent.getHandlerList())
                || !listening(EntityPostTeleportAsyncEvent.getHandlerList())) {
            throw new IllegalStateException("Teleport listener registration missing");
        }
        active = new Session(actor, run, mode, actor.getLocation(), new AtomicBoolean(), new AtomicBoolean());
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void select(PlayerItemHeldEvent event) {
        var s = active;
        if (s == null || !s.actor.getUniqueId().equals(event.getPlayer().getUniqueId())
                || event.getPreviousSlot() != 0 || event.getNewSlot() != 1) return;
        if (!s.requested.compareAndSet(false, true)) {
            plugin.failed(s.run, new IllegalStateException("Duplicate teleport trigger"));
            return;
        }
        plugin.onPlayer(s.actor, () -> {
            if (s.actor.getInventory().getHeldItemSlot() != 1 || !s.position(s.actor.getLocation()).equals("start")) {
                throw new IllegalStateException("Unexpected start state");
            }
            Location target = s.start.clone().add(3, 0, 0);
            var teleport = s.mode.equals("teleport_cause")
                ? s.actor.teleportAsync(target, PlayerTeleportEvent.TeleportCause.COMMAND)
                : s.actor.teleportAsync(target);
            teleport.whenComplete((success, failure) -> {
                boolean postSeen = s.postSeen.get();
                if (failure != null) plugin.failed(s.run, failure);
                else if (success == null) plugin.failed(s.run, new IllegalStateException("Missing teleport result"));
                else plugin.emit("\"type\":\"teleport_done\",\"run\":\"%s\",\"success\":%b,\"post_seen\":%b",
                    s.run, success, postSeen);
            });
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(s.run, failure);
        });
    }

    private boolean listening(HandlerList handlers) {
        for (var listener : handlers.getRegisteredListeners()) {
            if (listener.getPlugin() == plugin) return true;
        }
        return false;
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void playerTeleport(PlayerTeleportEvent event) {
        var s = active;
        if (s != null && s.requested.get() && s.actor.getUniqueId().equals(event.getPlayer().getUniqueId())) {
            plugin.emit("\"type\":\"teleport_player\",\"run\":\"%s\"", s.run);
        }
    }

    // Register these listeners only when the async teleport fixture is requested.
    private final class AsyncEvents implements Listener {
        @EventHandler(priority = EventPriority.LOWEST)
        public void first(EntityTeleportAsyncEvent event) { observe(event, "LOWEST"); }

        @EventHandler(priority = EventPriority.NORMAL)
        public void normal(EntityTeleportAsyncEvent event) { observe(event, "NORMAL"); }

        @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
        public void onlyActive(EntityTeleportAsyncEvent event) { observe(event, "HIGH_IGNORE"); }

        @EventHandler(priority = EventPriority.MONITOR)
        public void last(EntityTeleportAsyncEvent event) { observe(event, "MONITOR"); }

        private void observe(EntityTeleportAsyncEvent event, String priority) {
            var s = active;
            if (s == null || !s.requested.get()) return;
            try {
                if (!s.actor.getUniqueId().equals(event.getEntity().getUniqueId())) return;
                if (priority.equals("NORMAL")) {
                    if (s.mode.equals("teleport_cancel")) event.setCancelled(true);
                    if (s.mode.equals("teleport_replace")) event.setTo(s.start.clone().add(2, 0, -1));
                }
                plugin.emit("\"type\":\"teleport_event\",\"run\":\"%s\",\"priority\":\"%s\",\"cause\":\"%s\","
                    + "\"from\":\"%s\",\"to\":\"%s\",\"cancelled\":%b,\"owned\":%b,\"handlers\":%b",
                    s.run, priority, event.getCause().name(), s.position(event.getFrom()), s.position(event.getTo()),
                    event.isCancelled(), Bukkit.isOwnedByCurrentRegion(s.actor),
                    event.getHandlers() == EntityTeleportAsyncEvent.getHandlerList());
            } catch (RuntimeException | LinkageError e) {
                plugin.failed(s.run, e);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR)
        public void finished(EntityPostTeleportAsyncEvent event) {
            var s = active;
            if (s == null || !s.requested.get()) return;
            try {
                if (!s.actor.getUniqueId().equals(event.getEntity().getUniqueId())) return;
                s.postSeen.set(true);
                plugin.emit("\"type\":\"teleport_post\",\"run\":\"%s\",\"cause\":\"%s\","
                    + "\"from\":\"%s\",\"to\":\"%s\",\"owned\":%b,\"handlers\":%b",
                    s.run, event.getCause().name(), s.position(event.getFrom()), s.position(event.getTo()),
                    Bukkit.isOwnedByCurrentRegion(s.actor),
                    event.getHandlers() == EntityPostTeleportAsyncEvent.getHandlerList());
            } catch (RuntimeException | LinkageError e) {
                plugin.failed(s.run, e);
            }
        }
    }

    void inspect(String run) {
        var s = active;
        if (s == null || !s.run.equals(run) || !s.requested.get()) {
            throw new IllegalStateException("No teleport request");
        }
        plugin.onPlayer(s.actor, () -> {
            plugin.emit("\"type\":\"teleport_inspected\",\"run\":\"%s\",\"location\":\"%s\"",
                run, s.position(s.actor.getLocation()));
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
