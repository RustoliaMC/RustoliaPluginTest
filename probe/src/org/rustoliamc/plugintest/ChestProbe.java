package org.rustoliamc.plugintest;

import java.util.Set;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.entity.HumanEntity;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryCloseEvent;
import org.bukkit.event.inventory.InventoryEvent;
import org.bukkit.event.inventory.InventoryOpenEvent;
import org.bukkit.event.inventory.InventoryType;
import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.InventoryView;
import org.bukkit.inventory.ItemStack;

/** Natural player interactions with a single ordinary chest. */
final class ChestProbe implements Listener {
    private static final Set<String> MODES = Set.of("chest_allow", "chest_cancel", "chest_reason", "chest_view");
    private final RustoliaProbe plugin;
    private record Session(Player alice, Player bob, String run, String mode) {}
    private volatile Session active;

    ChestProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    void prepare(Player alice, Player bob, String run, String mode) {
        alice.getInventory().setItemInMainHand(ItemStack.of(Material.CHEST));
        active = new Session(alice, bob, run, mode);
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(InventoryOpenEvent event) { observe(event, event.getPlayer(), "LOWEST"); }

    @EventHandler(priority = EventPriority.NORMAL)
    public void normal(InventoryOpenEvent event) { observe(event, event.getPlayer(), "NORMAL"); }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void onlyActive(InventoryOpenEvent event) { observe(event, event.getPlayer(), "HIGH_IGNORE"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(InventoryOpenEvent event) { observe(event, event.getPlayer(), "MONITOR"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void close(InventoryCloseEvent event) { observe(event, event.getPlayer(), "CLOSE"); }

    private static String describe(InventoryView view, HumanEntity actor) {
        var top = view.getTopInventory();
        return ",\"kind\":\"" + top.getType().name() + "\",\"size\":" + top.getSize()
            + ",\"empty\":" + top.isEmpty() + ",\"view_type\":\"" + view.getType().name() + "\""
            + ",\"viewer\":" + view.getPlayer().getUniqueId().equals(actor.getUniqueId())
            + ",\"bottom\":" + (view.getBottomInventory().getType() == InventoryType.PLAYER);
    }

    private void observe(InventoryEvent event, HumanEntity actor, String priority) {
        var session = active;
        if (session == null) return;
        try {
            boolean alice = actor.getUniqueId().equals(session.alice.getUniqueId());
            if (!alice && !actor.getUniqueId().equals(session.bob.getUniqueId())) return;
            boolean cancelled = false;
            boolean handlers;
            String extra = "";
            if (event instanceof InventoryOpenEvent open) {
                if (alice && session.mode.equals("chest_cancel") && priority.equals("NORMAL")) open.setCancelled(true);
                cancelled = open.isCancelled();
                handlers = open.getHandlers() == InventoryOpenEvent.getHandlerList()
                    && open.getEventName().equals("InventoryOpenEvent");
            } else if (event instanceof InventoryCloseEvent close) {
                handlers = close.getHandlers() == InventoryCloseEvent.getHandlerList()
                    && close.getEventName().equals("InventoryCloseEvent");
                if (session.mode.equals("chest_reason")) extra = ",\"reason\":\"" + close.getReason().name() + "\"";
            } else {
                throw new IllegalStateException("Unexpected chest event");
            }
            if (session.mode.equals("chest_view")) {
                Inventory inventory = event.getInventory();
                extra = describe(event.getView(), actor) + ",\"inventory\":\"" + inventory.getType().name() + "\"";
            }
            plugin.emit("\"type\":\"chest_event\",\"run\":\"%s\",\"player\":\"%s\",\"priority\":\"%s\","
                + "\"cancelled\":%b,\"owned\":%b,\"handlers\":%b,\"sync\":%b%s",
                session.run, alice ? "Alice" : "Bob", priority, cancelled, Bukkit.isOwnedByCurrentRegion(actor),
                handlers, !event.isAsynchronous(), extra);
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(session.run, e);
        }
    }

    private Session current(String run) {
        var session = active;
        if (session == null || !session.run.equals(run)) throw new IllegalStateException("Inactive chest test");
        return session;
    }

    void view(String run, String name) {
        var session = current(run);
        if (!session.mode.equals("chest_view")) throw new IllegalStateException("Not a view test");
        Player player = switch (name) {
            case "Alice" -> session.alice;
            case "Bob" -> session.bob;
            default -> throw new IllegalArgumentException("Unexpected viewer");
        };
        plugin.onPlayer(player, () -> describe(player.getOpenInventory(), player)).whenComplete((sample, failure) -> {
            if (failure != null) plugin.failed(run, failure);
            else plugin.emit("\"type\":\"chest_view\",\"run\":\"%s\",\"player\":\"%s\"%s", run, name, sample);
        });
    }

    void inspect(String run) {
        var session = current(run);
        // Read after both closes on the player schedulers, including an attempt denied before any window opened.
        var alice = plugin.onPlayer(session.alice, () -> session.alice.getOpenInventory().getType() != InventoryType.CHEST);
        var bob = plugin.onPlayer(session.bob, () -> session.bob.getOpenInventory().getType() != InventoryType.CHEST);
        alice.thenCombine(bob, (a, b) -> "[" + a + "," + b + "]").whenComplete((closed, failure) -> {
            if (failure != null) plugin.failed(run, failure);
            else plugin.emit("\"type\":\"chest_inspected\",\"run\":\"%s\",\"closed\":%s", run, closed);
        });
    }
}
