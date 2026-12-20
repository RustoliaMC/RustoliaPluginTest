package org.rustoliamc.plugintest;

import java.util.Locale;
import java.util.Set;
import java.util.concurrent.CompletableFuture;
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
import org.bukkit.inventory.ItemStack;

/** Both players use one physical ender chest but own separate inventories. */
final class EnderChestProbe implements Listener {
    private static final Set<String> MODES = Set.of("ender_allow", "ender_cancel");
    private final RustoliaProbe plugin;
    private record Session(Player alice, Player bob, String run, boolean cancel, String initial) {}
    private volatile Session active;

    EnderChestProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    private static String item(Inventory inventory) {
        var stack = inventory.getItem(0);
        Material type = stack == null ? Material.AIR : stack.getType();
        int amount = stack == null ? 0 : stack.getAmount();
        return "\"item\":\"" + type.name().toLowerCase(Locale.ROOT) + "\",\"count\":" + amount
            + ",\"size\":" + inventory.getSize() + ",\"kind\":\"" + inventory.getType().name() + "\"";
    }

    private String contents(Player player, Material type, int count, boolean setup) {
        var inventory = player.getEnderChest();
        var stack = ItemStack.of(type, count);
        if (setup) {
            if (!inventory.isEmpty() || player.isSneaking()) throw new IllegalStateException("Expected fresh player");
            inventory.setItem(0, stack);
            if (player.getName().equals("Alice")) {
                player.getInventory().setItemInMainHand(ItemStack.of(Material.ENDER_CHEST));
            }
        }
        var contents = inventory.getContents();
        boolean matches = contents.length == 27 && stack.equals(contents[0]) && inventory.firstEmpty() == 1
            && !inventory.isEmpty() && inventory.contains(type) && inventory.contains(type, count)
            && !inventory.contains(type, count + 1) && inventory.contains(stack)
            && inventory.contains(stack, 1) && !inventory.contains(stack, 2)
            && inventory.containsAtLeast(ItemStack.of(type), count)
            && !inventory.containsAtLeast(ItemStack.of(type), count + 1);
        boolean closed = player.getOpenInventory().getType() != InventoryType.ENDER_CHEST;
        return "{" + item(inventory) + ",\"matches\":" + matches + ",\"closed\":" + closed + "}";
    }

    private CompletableFuture<String> both(Player alice, Player bob, boolean setup) {
        var a = plugin.onPlayer(alice, () -> contents(alice, Material.DIAMOND, 2, setup));
        var b = plugin.onPlayer(bob, () -> contents(bob, Material.EMERALD, 3, setup));
        return a.thenCombine(b, (first, second) -> "[" + first + "," + second + "]");
    }

    CompletableFuture<Void> prepare(Player alice, Player bob, String run, String mode) {
        return both(alice, bob, true).thenAccept(initial -> {
            active = new Session(alice, bob, run, mode.equals("ender_cancel"), initial);
        });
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

    private void observe(InventoryEvent event, HumanEntity actor, String priority) {
        Session session = active;
        if (session == null) return;
        try {
            boolean alice = actor.getUniqueId().equals(session.alice.getUniqueId());
            if (!alice && !actor.getUniqueId().equals(session.bob.getUniqueId())) return;
            boolean cancelled = false;
            String reason = "NONE";
            if (event instanceof InventoryOpenEvent opening) {
                if (alice && session.cancel && priority.equals("NORMAL")) opening.setCancelled(true);
                cancelled = opening.isCancelled();
            } else if (event instanceof InventoryCloseEvent closing) {
                reason = closing.getReason().name();
            }
            var view = event.getView();
            var inventory = event.getInventory();
            boolean agrees = view.getPlayer().getUniqueId().equals(actor.getUniqueId())
                && view.getType() == inventory.getType()
                && item(view.getTopInventory()).equals(item(inventory));
            plugin.emit("\"type\":\"ender_event\",\"run\":\"%s\",\"priority\":\"%s\","
                + "\"player\":\"%s\",\"cancelled\":%b,\"reason\":\"%s\",\"owned\":%b,\"view\":%b,"
                + "\"view_type\":\"%s\",%s",
                session.run, priority, alice ? "Alice" : "Bob", cancelled, reason,
                Bukkit.isOwnedByCurrentRegion(actor), agrees, view.getType().name(), item(inventory));
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(session.run, e);
        }
    }

    void view(String run, String name) {
        Session session = active;
        if (session == null || !session.run.equals(run)) throw new IllegalStateException("Inactive ender chest test");
        Player player = switch (name) {
            case "Alice" -> session.alice;
            case "Bob" -> session.bob;
            default -> throw new IllegalArgumentException("Unexpected viewer");
        };
        plugin.onPlayer(player, () -> {
            var view = player.getOpenInventory();
            return "\"view_type\":\"" + view.getType().name() + "\",\"owned\":" + Bukkit.isOwnedByCurrentRegion(player)
                + ",\"viewer\":" + view.getPlayer().getUniqueId().equals(player.getUniqueId())
                + "," + item(view.getTopInventory());
        }).whenComplete((result, failure) -> {
            if (failure != null) plugin.failed(run, failure);
            else plugin.emit("\"type\":\"ender_view\",\"run\":\"%s\",\"player\":\"%s\",%s", run, name, result);
        });
    }

    void inspect(String run) {
        Session session = active;
        if (session == null || !session.run.equals(run)) throw new IllegalStateException("Inactive ender chest test");
        both(session.alice, session.bob, false).whenComplete((result, failure) -> {
            if (failure != null) plugin.failed(run, failure);
            else plugin.emit("\"type\":\"ender_inspected\",\"run\":\"%s\",\"before\":%s,\"after\":%s",
                run, session.initial, result);
        });
    }
}
