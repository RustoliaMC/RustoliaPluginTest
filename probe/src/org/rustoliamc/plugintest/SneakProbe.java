package org.rustoliamc.plugintest;

import java.util.Set;
import org.bukkit.Bukkit;
import org.bukkit.Input;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerInputEvent;
import org.bukkit.event.player.PlayerToggleSneakEvent;

/** Observe one physical sneak input separately from the resulting player state. */
final class SneakProbe implements Listener {
    private static final Set<String> MODES = Set.of("sneak_allow", "sneak_cancel");
    private record Session(Player actor, String run, boolean cancel) {}
    private final RustoliaProbe plugin;
    private volatile Session active;

    SneakProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    void prepare(Player actor, String run, String mode) {
        if (actor.isSneaking() || flags(actor.getCurrentInput()) != 0) {
            throw new IllegalStateException("Player is not idle");
        }
        active = new Session(actor, run, mode.equals("sneak_cancel"));
    }

    private static int flags(Input input) {
        return (input.isForward() ? 1 : 0) | (input.isBackward() ? 2 : 0)
            | (input.isLeft() ? 4 : 0) | (input.isRight() ? 8 : 0) | (input.isJump() ? 16 : 0)
            | (input.isSneak() ? 32 : 0) | (input.isSprint() ? 64 : 0);
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void input(PlayerInputEvent event) {
        Session session = active;
        if (session == null) return;
        try {
            var player = event.getPlayer();
            if (!session.actor.getUniqueId().equals(player.getUniqueId())) return;
            plugin.emit("\"type\":\"player_input\",\"run\":\"%s\",\"flags\":%d,\"owned\":%b,\"handlers\":%b",
                session.run, flags(event.getInput()), Bukkit.isOwnedByCurrentRegion(player),
                event.getHandlers() == PlayerInputEvent.getHandlerList());
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(session.run, e);
        }
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(PlayerToggleSneakEvent event) { observe(event, "LOWEST"); }

    @EventHandler(priority = EventPriority.NORMAL)
    public void normal(PlayerToggleSneakEvent event) { observe(event, "NORMAL"); }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void onlyActive(PlayerToggleSneakEvent event) { observe(event, "HIGH_IGNORE"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(PlayerToggleSneakEvent event) { observe(event, "MONITOR"); }

    private void observe(PlayerToggleSneakEvent event, String priority) {
        Session session = active;
        if (session == null) return;
        try {
            Player player = event.getPlayer();
            if (!session.actor.getUniqueId().equals(player.getUniqueId())) return;
            if (session.cancel && priority.equals("NORMAL")) event.setCancelled(true);
            plugin.emit("\"type\":\"sneak_event\",\"run\":\"%s\",\"priority\":\"%s\","
                + "\"proposed\":%b,\"before\":%b,\"cancelled\":%b,\"owned\":%b,\"handlers\":%b",
                session.run, priority, event.isSneaking(), player.isSneaking(), event.isCancelled(),
                Bukkit.isOwnedByCurrentRegion(player), event.getHandlers() == PlayerToggleSneakEvent.getHandlerList());
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(session.run, e);
        }
    }

    void inspect(String run) {
        Session session = active;
        if (session == null || !session.run.equals(run)) throw new IllegalStateException("Inactive sneak test");
        plugin.onPlayer(session.actor, () -> {
            plugin.emit("\"type\":\"sneak_inspected\",\"run\":\"%s\",\"sneaking\":%b,\"flags\":%d",
                run, session.actor.isSneaking(), flags(session.actor.getCurrentInput()));
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
