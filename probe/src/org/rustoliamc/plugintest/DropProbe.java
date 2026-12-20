package org.rustoliamc.plugintest;

import java.util.Locale;
import java.util.Set;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerDropItemEvent;
import org.bukkit.inventory.ItemStack;

/** One drop action from the selected hotbar slot. */
final class DropProbe implements Listener {
    private static final Set<String> MODES = Set.of("drop_allow", "drop_cancel", "drop_stack", "drop_replace");
    private final RustoliaProbe plugin;
    private record Session(Player actor, String run, String mode, int slot) {}
    private volatile Session active;

    DropProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    void prepare(Player player, String run, String mode) {
        var inventory = player.getInventory();
        if (!inventory.isEmpty()) throw new IllegalStateException("Expected empty player inventory");
        var stack = ItemStack.of(Material.DIAMOND, 3);
        inventory.setItemInMainHand(stack);
        if (!stack.equals(inventory.getItemInMainHand())) throw new IllegalStateException("Drop stack unavailable");
        active = new Session(player, run, mode, inventory.getHeldItemSlot());
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(PlayerDropItemEvent event) { observe(event, "LOWEST"); }

    @EventHandler(priority = EventPriority.NORMAL)
    public void normal(PlayerDropItemEvent event) { observe(event, "NORMAL"); }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void onlyActive(PlayerDropItemEvent event) { observe(event, "HIGH_IGNORE"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(PlayerDropItemEvent event) { observe(event, "MONITOR"); }

    private static String item(ItemStack stack) {
        if (stack == null || stack.getType().isAir()) return "{\"item\":\"air\",\"count\":0}";
        return "{\"item\":\"" + stack.getType().name().toLowerCase(Locale.ROOT) + "\",\"count\":" + stack.getAmount() + "}";
    }

    private void observe(PlayerDropItemEvent event, String priority) {
        var session = active;
        if (session == null) return;
        try {
            Player player = event.getPlayer();
            if (!session.actor.getUniqueId().equals(player.getUniqueId())) return;
            boolean rejected = false;
            if (priority.equals("NORMAL")) {
                if (session.mode.equals("drop_cancel")) event.setCancelled(true);
                if (session.mode.equals("drop_replace")) {
                    try {
                        event.getItemDrop().setItemStack(ItemStack.of(Material.EMERALD, 2));
                    } catch (UnsupportedOperationException e) {
                        rejected = true;
                    }
                }
            }
            plugin.emit("\"type\":\"drop_event\",\"run\":\"%s\",\"priority\":\"%s\",\"cancelled\":%b,"
                + "\"owned\":%b,\"handlers\":%b,\"dropped\":%s,\"hand\":%s,\"rejected\":%b",
                session.run, priority, event.isCancelled(), Bukkit.isOwnedByCurrentRegion(player),
                event.getHandlers() == PlayerDropItemEvent.getHandlerList(), item(event.getItemDrop().getItemStack()),
                item(player.getInventory().getItemInMainHand()), rejected);
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(session.run, e);
        }
    }

    void inspect(String run) {
        var session = active;
        if (session == null || !session.run.equals(run)) throw new IllegalStateException("No active drop");
        plugin.onPlayer(session.actor, () -> {
            var inventory = session.actor.getInventory();
            int total = 0;
            for (var stack : inventory.getContents()) {
                if (stack != null && stack.getType() == Material.DIAMOND) total += stack.getAmount();
            }
            plugin.emit("\"type\":\"drop_inspected\",\"run\":\"%s\",\"hand\":%s,\"same_slot\":%b,\"total\":%d",
                run, item(inventory.getItemInMainHand()), inventory.getHeldItemSlot() == session.slot, total);
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
