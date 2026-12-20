package org.rustoliamc.plugintest;

import java.util.Locale;
import java.util.Set;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerSwapHandItemsEvent;
import org.bukkit.inventory.ItemStack;

/** Compare destinations supplied by the swap event with both hands on the next inspection. */
final class SwapProbe implements Listener {
    private static final Set<String> MODES = Set.of("swap_allow", "swap_cancel", "swap_replace", "swap_data");
    private final RustoliaProbe plugin;
    private record Session(Player actor, String run, String mode, ItemDataChecks checks) {}
    private volatile Session active;

    SwapProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    void prepare(Player actor, String run, String mode) {
        var inventory = actor.getInventory();
        ItemDataChecks checks = mode.equals("swap_data") ? new ItemDataChecks(plugin) : null;
        inventory.setItemInMainHand(checks == null ? ItemStack.of(Material.STICK) : checks.create());
        inventory.setItemInOffHand(ItemStack.of(Material.DIAMOND));
        if (inventory.getItemInMainHand().getType() != Material.STICK
                || inventory.getItemInOffHand().getType() != Material.DIAMOND) {
            throw new IllegalStateException("Failed to equip the two hands");
        }
        if (checks != null) checks.inspect("inventory_before", inventory.getItemInMainHand());
        active = new Session(actor, run, mode, checks);
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(PlayerSwapHandItemsEvent event) { observe(event, "LOWEST"); }

    @EventHandler(priority = EventPriority.NORMAL)
    public void normal(PlayerSwapHandItemsEvent event) { observe(event, "NORMAL"); }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void onlyActive(PlayerSwapHandItemsEvent event) { observe(event, "HIGH_IGNORE"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(PlayerSwapHandItemsEvent event) { observe(event, "MONITOR"); }

    private static String name(ItemStack stack) {
        return stack == null ? "null" : stack.getType().name().toLowerCase(Locale.ROOT);
    }

    private void observe(PlayerSwapHandItemsEvent event, String priority) {
        Session session = active;
        if (session == null) return;
        try {
            Player player = event.getPlayer();
            if (!session.actor.getUniqueId().equals(player.getUniqueId())) return;
            if (session.checks != null && priority.equals("LOWEST")) {
                session.checks.inspect("event_item", event.getOffHandItem());
            }
            if (priority.equals("NORMAL")) {
                if (session.mode.equals("swap_cancel")) event.setCancelled(true);
                if (session.mode.equals("swap_replace")) {
                    event.setMainHandItem(ItemStack.of(Material.EMERALD));
                    event.setOffHandItem(null);
                }
            }
            plugin.emit("\"type\":\"swap_event\",\"run\":\"%s\",\"priority\":\"%s\","
                + "\"main\":\"%s\",\"off\":\"%s\",\"cancelled\":%b,\"owned\":%b",
                session.run, priority, name(event.getMainHandItem()), name(event.getOffHandItem()),
                event.isCancelled(), Bukkit.isOwnedByCurrentRegion(player));
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(session.run, e);
        }
    }

    void inspect(String run) {
        Session session = active;
        if (session == null || !session.run.equals(run)) throw new IllegalStateException("Inactive swap");
        plugin.onPlayer(session.actor, () -> {
            var inventory = session.actor.getInventory();
            String checks = "";
            if (session.checks != null) {
                session.checks.inspect("inventory_after", inventory.getItemInOffHand());
                checks = ",\"checks\":" + session.checks.observations();
            }
            plugin.emit("\"type\":\"swap_inspected\",\"run\":\"%s\",\"main\":\"%s\",\"off\":\"%s\"%s",
                run, name(inventory.getItemInMainHand()), name(inventory.getItemInOffHand()), checks);
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
