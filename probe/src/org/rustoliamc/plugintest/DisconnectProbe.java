package org.rustoliamc.plugintest;

import java.util.Set;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryCloseEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.inventory.ItemStack;

/** Alice disconnects on purpose. Bob stays connected until the final sample. */
final class DisconnectProbe implements Listener {
    private static final Set<String> MODES = Set.of("disconnect_idle", "disconnect_chest");
    private final RustoliaProbe plugin;
    private record Session(Player alice, Player bob, String run) {}
    private volatile Session active;

    DisconnectProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    void prepare(Player alice, Player bob, String run, String mode) {
        if (!alice.isOnline() || !bob.isOnline() || Bukkit.getOnlinePlayers().size() != 2) {
            throw new IllegalStateException("Expected both players online");
        }
        if (mode.equals("disconnect_chest")) alice.getInventory().setItemInMainHand(ItemStack.of(Material.CHEST));
        active = new Session(alice, bob, run);
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(PlayerQuitEvent event) { quit(event, "LOWEST"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(PlayerQuitEvent event) { quit(event, "MONITOR"); }

    private void quit(PlayerQuitEvent event, String priority) {
        Session session = active;
        if (session == null) return;
        try {
            Player actor = event.getPlayer();
            if (!actor.getUniqueId().equals(session.alice.getUniqueId())) return;
            plugin.emit("\"type\":\"disconnect_event\",\"run\":\"%s\",\"priority\":\"%s\","
                + "\"reason\":\"%s\",\"sync\":%b,\"handlers\":%b,\"owned\":%b",
                session.run, priority, event.getReason().name(), !event.isAsynchronous(),
                event.getHandlers() == PlayerQuitEvent.getHandlerList(), Bukkit.isOwnedByCurrentRegion(actor));
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(session.run, e);
        }
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void close(InventoryCloseEvent event) {
        Session session = active;
        if (session == null) return;
        try {
            if (!event.getPlayer().getUniqueId().equals(session.alice.getUniqueId())) return;
            plugin.emit("\"type\":\"disconnect_event\",\"run\":\"%s\",\"priority\":\"CLOSE\","
                + "\"reason\":\"%s\",\"inventory\":\"%s\",\"sync\":%b,\"owned\":%b", session.run,
                event.getReason().name(), event.getInventory().getType().name(), !event.isAsynchronous(),
                Bukkit.isOwnedByCurrentRegion(event.getPlayer()));
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(session.run, e);
        }
    }

    void inspect(String run) {
        var session = active;
        if (session == null || !session.run.equals(run)) throw new IllegalStateException("No disconnect active");
        plugin.onPlayer(session.bob, () -> {
            var players = Bukkit.getOnlinePlayers();
            return "\"alice_online\":" + session.alice.isOnline() + ",\"alice_found\":" + (Bukkit.getPlayerExact("Alice") != null)
                + ",\"bob_online\":" + session.bob.isOnline() + ",\"bob_found\":" + (Bukkit.getPlayerExact("Bob") != null)
                + ",\"count\":" + players.size() + ",\"listed\":" + players.contains(session.bob);
        }).whenComplete((state, failure) -> {
            if (failure != null) plugin.failed(run, failure);
            else plugin.emit("\"type\":\"disconnect_inspected\",\"run\":\"%s\",%s", run, state);
        });
    }
}
