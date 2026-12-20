package org.rustoliamc.plugintest;

import java.util.Locale;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerItemHeldEvent;
import org.bukkit.inventory.ItemStack;

/** Observe a real client selection. Only the NORMAL listener can cancel it. */
final class HeldSlotProbe implements Listener {
    private final RustoliaProbe plugin;
    private static final Map<String, Integer> TARGETS = Map.of("hotbar_first", 0, "hotbar_middle", 4,
        "hotbar_last", 8, "hotbar_same", 1, "hotbar_negative", -1, "hotbar_over", 9,
        "hotbar_reply", 0, "hotbar_noreply", 0, "hotbar_delayed", 0);
    private record Session(Player actor, String run, String mode, AtomicBoolean issued) {}
    private volatile Session active;

    HeldSlotProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return mode.equals("slot_allow") || mode.equals("slot_cancel") || programmatic(mode);
    }

    private static boolean programmatic(String mode) {
        return mode.equals("hotbar_watch") || mode.equals("hotbar_repeat") || TARGETS.containsKey(mode);
    }

    void reset() {
        active = null;
    }

    void prepare(Player actor, String run, String mode) {
        var inventory = actor.getInventory();
        if (programmatic(mode)) {
            if (inventory.getHeldItemSlot() != 0) throw new IllegalStateException("Expected initial slot zero");
            inventory.setItem(4, ItemStack.of(Material.STICK, 4));
            inventory.setItem(8, ItemStack.of(Material.DIAMOND, 8));
        }
        if (inventory.getHeldItemSlot() != 0) inventory.setHeldItemSlot(0);
        inventory.setItem(0, ItemStack.of(Material.STICK));
        inventory.setItem(1, ItemStack.of(Material.DIAMOND));
        if (inventory.getHeldItemSlot() != 0 || inventory.getItemInMainHand().getType() != Material.STICK) {
            throw new IllegalStateException("Failed to prepare hotbar");
        }
        active = new Session(actor, run, mode, new AtomicBoolean());
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(PlayerItemHeldEvent event) { observe(event, "LOWEST"); }

    @EventHandler(priority = EventPriority.NORMAL)
    public void normal(PlayerItemHeldEvent event) { observe(event, "NORMAL"); }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void onlyActive(PlayerItemHeldEvent event) { observe(event, "HIGH_IGNORE"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(PlayerItemHeldEvent event) { observe(event, "MONITOR"); }

    private void observe(PlayerItemHeldEvent event, String priority) {
        Session session = active;
        if (session == null) return;
        try {
            Player player = event.getPlayer();
            if (!session.actor.getUniqueId().equals(player.getUniqueId())) return;
            if (session.mode.equals("slot_cancel") && priority.equals("NORMAL")) event.setCancelled(true);
            boolean owned = Bukkit.isOwnedByCurrentRegion(player);
            plugin.emit("\"type\":\"slot_event\",\"run\":\"%s\",\"priority\":\"%s\","
                + "\"previous\":%d,\"next\":%d,\"cancelled\":%b,\"owned\":%b,\"selected\":%d",
                session.run, priority, event.getPreviousSlot(), event.getNewSlot(), event.isCancelled(),
                owned, owned ? player.getInventory().getHeldItemSlot() : -1);
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(session.run, e);
        }
    }

    private void select(Session session) {
        if (!Bukkit.isOwnedByCurrentRegion(session.actor)) throw new IllegalStateException("Lost hotbar owner");
        var inv = session.actor.getInventory();
        boolean first = session.issued.compareAndSet(false, true);
        String action = "read";
        if (first) {
            if (inv.getHeldItemSlot() != 1 || !"diamond x1".equals(StorageProbe.item(inv.getItemInMainHand()))) {
                throw new IllegalStateException("Missing client selection");
            }
            var slot = TARGETS.get(session.mode);
            if (slot != null) {
                try {
                    inv.setHeldItemSlot(slot);
                    action = "accepted";
                } catch (IllegalArgumentException e) {
                    action = "invalid";
                } catch (UnsupportedOperationException e) {
                    action = "unsupported";
                } catch (IndexOutOfBoundsException e) {
                    action = "bounds";
                }
            }
        }
        plugin.emit("\"type\":\"hotbar_%s\",\"run\":\"%s\",\"action\":\"%s\",\"selected\":%d,\"hand\":\"%s\"",
            first ? "now" : "later", session.run, action, inv.getHeldItemSlot(), StorageProbe.item(inv.getItemInMainHand()));
    }

    void inspect(String run) {
        Session session = active;
        if (session == null || !session.run.equals(run)) throw new IllegalStateException("Inactive hotbar");
        plugin.onPlayer(session.actor, () -> {
            if (programmatic(session.mode)) {
                select(session);
                return true;
            }
            var inventory = session.actor.getInventory();
            plugin.emit("\"type\":\"slot_inspected\",\"run\":\"%s\",\"selected\":%d,\"hand\":\"%s\"",
                run, inventory.getHeldItemSlot(),
                inventory.getItemInMainHand().getType().name().toLowerCase(Locale.ROOT));
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
