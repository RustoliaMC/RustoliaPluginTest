package org.rustoliamc.plugintest;

import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import org.bukkit.Bukkit;
import org.bukkit.GameMode;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerGameModeChangeEvent;
import org.bukkit.event.player.PlayerItemHeldEvent;

/** A real slot change requests a game mode change on the player's scheduler. */
final class GameModeProbe implements Listener {
    private static final Set<String> MODES = Set.of("mode_allow", "mode_cancel", "mode_same", "mode_adventure");
    private record Session(Player actor, String run, String mode, AtomicBoolean triggered, AtomicBoolean inCall) {}
    private final RustoliaProbe plugin;
    private volatile Session active;

    GameModeProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    void prepare(Player player, String run, String mode) {
        if (player.getGameMode() != GameMode.CREATIVE || player.getInventory().getHeldItemSlot() != 0) {
            throw new IllegalStateException("Expected a fresh creative player in slot zero");
        }
        active = new Session(player, run, mode, new AtomicBoolean(), new AtomicBoolean());
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void select(PlayerItemHeldEvent event) {
        Session session = active;
        if (session == null || !event.getPlayer().getUniqueId().equals(session.actor.getUniqueId())
                || event.getPreviousSlot() != 0 || event.getNewSlot() != 1) return;
        if (!session.triggered.compareAndSet(false, true)) {
            plugin.failed(session.run, new IllegalStateException("Repeated slot change"));
            return;
        }
        plugin.onPlayer(session.actor, () -> {
            if (session.actor.getInventory().getHeldItemSlot() != 1) throw new IllegalStateException("Slot change missing");
            var proposed = switch (session.mode) {
                case "mode_same" -> GameMode.CREATIVE;
                case "mode_adventure" -> GameMode.ADVENTURE;
                default -> GameMode.SURVIVAL;
            };
            session.inCall.set(true);
            try {
                session.actor.setGameMode(proposed);
            } finally {
                session.inCall.set(false);
            }
            plugin.emit("\"type\":\"mode_applied\",\"run\":\"%s\",\"current\":\"%s\"", session.run,
                session.actor.getGameMode().name());
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(session.run, failure);
        });
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(PlayerGameModeChangeEvent event) { observe(event, "LOWEST"); }

    @EventHandler(priority = EventPriority.NORMAL)
    public void normal(PlayerGameModeChangeEvent event) { observe(event, "NORMAL"); }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void onlyActive(PlayerGameModeChangeEvent event) { observe(event, "HIGH_IGNORE"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(PlayerGameModeChangeEvent event) { observe(event, "MONITOR"); }

    private void observe(PlayerGameModeChangeEvent event, String priority) {
        Session session = active;
        if (session == null) return;
        try {
            Player player = event.getPlayer();
            if (!player.getUniqueId().equals(session.actor.getUniqueId())) return;
            if (session.mode.equals("mode_cancel") && priority.equals("NORMAL")) event.setCancelled(true);
            plugin.emit("\"type\":\"mode_event\",\"run\":\"%s\",\"priority\":\"%s\",\"current\":\"%s\","
                + "\"proposed\":\"%s\",\"cause\":\"%s\",\"cancelled\":%b,\"owned\":%b,"
                + "\"handlers\":%b,\"during_call\":%b",
                session.run, priority, player.getGameMode().name(), event.getNewGameMode().name(),
                event.getCause().name(), event.isCancelled(), Bukkit.isOwnedByCurrentRegion(player),
                event.getHandlers() == PlayerGameModeChangeEvent.getHandlerList(), session.inCall.get());
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(session.run, e);
        }
    }

    void inspect(String run) {
        var session = active;
        if (session == null || !session.run.equals(run) || !session.triggered.get()) {
            throw new IllegalStateException("No game mode request");
        }
        plugin.onPlayer(session.actor, () -> {
            var player = session.actor;
            plugin.emit("\"type\":\"mode_inspected\",\"run\":\"%s\",\"current\":\"%s\","
                + "\"flight\":%b,\"flying\":%b,\"slot\":%d", run, player.getGameMode().name(),
                player.getAllowFlight(), player.isFlying(), player.getInventory().getHeldItemSlot());
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
