package org.rustoliamc.plugintest;

import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Supplier;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerItemHeldEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;

/** Compare the nullable storage slot with hand accessors on an unchanged empty inventory. */
final class EmptyHandProbe implements Listener {
    private record Session(Player actor, String run, AtomicBoolean seen) {}
    private final RustoliaProbe plugin;
    private volatile Session active;

    EmptyHandProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return mode.equals("empty_hands");
    }

    void reset() {
        active = null;
    }

    void prepare(Player actor, String run, String mode) {
        var inventory = actor.getInventory();
        if (inventory.getHeldItemSlot() != 0 || inventory.getItem(0) != null || inventory.getItem(1) != null) {
            throw new IllegalStateException("Expected empty initial slots");
        }
        active = new Session(actor, run, new AtomicBoolean());
    }

    private static String read(Supplier<ItemStack> getter) {
        try {
            var item = getter.get();
            if (item == null) return "null";
            if (item.getType() != Material.AIR) return "other";
            return item.isEmpty() && item.getAmount() == 0 ? "air" : "nonempty_air";
        } catch (UnsupportedOperationException e) {
            return "unsupported";
        }
    }

    private void sample(Session s, String phase, int slot) {
        var inventory = s.actor.getInventory();
        var equipment = s.actor.getEquipment();
        if (!Bukkit.isOwnedByCurrentRegion(s.actor) || inventory.getHeldItemSlot() != slot || equipment == null) {
            throw new IllegalStateException("Expected player ownership, slot and equipment");
        }
        plugin.emit("\"type\":\"empty_hands\",\"run\":\"%s\",\"phase\":\"%s\","
            + "\"storage\":\"%s\",\"same\":%b,\"main\":\"%s\",\"off\":\"%s\","
            + "\"hand_slot\":\"%s\",\"off_slot\":\"%s\",\"equipment_main\":\"%s\","
            + "\"equipment_off\":\"%s\",\"equipment_slot\":\"%s\",\"equipment_off_slot\":\"%s\"",
            s.run, phase, read(() -> inventory.getItem(slot)), equipment == inventory,
            read(inventory::getItemInMainHand), read(inventory::getItemInOffHand),
            read(() -> inventory.getItem(EquipmentSlot.HAND)), read(() -> inventory.getItem(EquipmentSlot.OFF_HAND)),
            read(equipment::getItemInMainHand), read(equipment::getItemInOffHand),
            read(() -> equipment.getItem(EquipmentSlot.HAND)), read(() -> equipment.getItem(EquipmentSlot.OFF_HAND)));
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void select(PlayerItemHeldEvent event) {
        var s = active;
        if (s == null || !s.actor.getUniqueId().equals(event.getPlayer().getUniqueId())) return;
        try {
            if (event.isCancelled() || event.getPreviousSlot() != 0 || event.getNewSlot() != 1
                    || !s.seen.compareAndSet(false, true)) {
                throw new IllegalStateException("Unexpected hand selection");
            }
            sample(s, "event", 0);
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(s.run, e);
        }
    }

    void inspect(String run) {
        var s = active;
        if (s == null || !s.run.equals(run) || !s.seen.get()) throw new IllegalStateException("No selection");
        plugin.onPlayer(s.actor, () -> {
            sample(s, "later", 1);
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
