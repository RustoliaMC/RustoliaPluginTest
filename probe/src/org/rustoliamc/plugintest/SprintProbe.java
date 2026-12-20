package org.rustoliamc.plugintest;

import java.util.Set;
import org.bukkit.Bukkit;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerToggleSprintEvent;

/** Compare the requested transition, existing server state and cancellation at each priority. */
final class SprintProbe implements Listener {
    private static final Set<String> MODES = Set.of("sprint_allow", "sprint_cancel", "sprint_restore",
        "sprint_stop", "sprint_veto");
    private record Session(Player actor, String run, String mode) {}
    private final RustoliaProbe plugin;
    private volatile Session active;

    SprintProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    void prepare(Player actor, String run, String mode) {
        if (actor.isSprinting()) throw new IllegalStateException("Expected an idle player");
        for (var listener : PlayerToggleSprintEvent.getHandlerList().getRegisteredListeners()) {
            if (listener.getPlugin() == plugin) {
                active = new Session(actor, run, mode);
                return;
            }
        }
        throw new IllegalStateException("Missing sprint listener");
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(PlayerToggleSprintEvent event) { observe(event, "LOWEST"); }

    @EventHandler(priority = EventPriority.NORMAL)
    public void normal(PlayerToggleSprintEvent event) { observe(event, "NORMAL"); }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void onlyActive(PlayerToggleSprintEvent event) { observe(event, "HIGH_IGNORE"); }

    @EventHandler(priority = EventPriority.HIGHEST)
    public void highest(PlayerToggleSprintEvent event) { observe(event, "HIGHEST"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(PlayerToggleSprintEvent event) { observe(event, "MONITOR"); }

    private void observe(PlayerToggleSprintEvent event, String priority) {
        var s = active;
        if (s == null) return;
        try {
            var player = event.getPlayer();
            if (!s.actor.getUniqueId().equals(player.getUniqueId())) return;
            boolean start = event.isSprinting();
            boolean cancel = start ? s.mode.equals("sprint_cancel") || s.mode.equals("sprint_restore")
                                   : s.mode.equals("sprint_veto");
            if (cancel && priority.equals("NORMAL")) event.setCancelled(true);
            if (start && s.mode.equals("sprint_restore") && priority.equals("HIGHEST")) event.setCancelled(false);
            plugin.emit("\"type\":\"sprint_event\",\"run\":\"%s\",\"priority\":\"%s\","
                + "\"proposed\":%b,\"before\":%b,\"cancelled\":%b,\"owned\":%b,\"handlers\":%b",
                s.run, priority, start, player.isSprinting(), event.isCancelled(),
                Bukkit.isOwnedByCurrentRegion(player), event.getHandlers() == PlayerToggleSprintEvent.getHandlerList());
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(s.run, e);
        }
    }

    void inspect(String run) {
        var s = active;
        if (s == null || !s.run.equals(run)) throw new IllegalStateException("Inactive sprint test");
        plugin.onPlayer(s.actor, () -> {
            plugin.emit("\"type\":\"sprint_inspected\",\"run\":\"%s\",\"sprinting\":%b",
                run, s.actor.isSprinting());
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
