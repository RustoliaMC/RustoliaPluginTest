package org.rustoliamc.plugintest;

import java.util.Locale;
import java.util.concurrent.atomic.AtomicInteger;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerItemHeldEvent;
import org.bukkit.inventory.ItemStack;

/** No further input until both tasks have reported and the two clients have been sampled. */
final class ScheduledSlotProbe implements Listener {
    private record Session(Player actor, String run, AtomicInteger sequence, int cycle,
                           boolean indexOnly, boolean snapshot) {}
    private record Sample(int slot, String hand, int again, boolean owned) {}
    private final RustoliaProbe plugin;
    private volatile Session active;

    ScheduledSlotProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return mode.equals("scheduled_slot") || mode.equals("scheduled_empty")
            || mode.equals("scheduled_index") || mode.equals("scheduled_snapshot");
    }

    void reset() {
        active = null;
    }

    void prepare(Player actor, String run, String mode) {
        var inventory = actor.getInventory();
        if (inventory.getHeldItemSlot() != 0) throw new IllegalStateException("Expected initial slot zero");
        if (mode.equals("scheduled_empty") || mode.equals("scheduled_index")) {
            for (int i = 0; i < 3; ++i) {
                var stack = inventory.getItem(i);
                if (stack != null && stack.getType() != Material.AIR) {
                    throw new IllegalStateException("Expected empty hotbar");
                }
            }
            active = new Session(actor, run, new AtomicInteger(), 3, mode.equals("scheduled_index"), false);
            return;
        }
        inventory.setItem(0, ItemStack.of(Material.STICK));
        inventory.setItem(1, ItemStack.of(Material.DIAMOND));
        if (inventory.getItemInMainHand().getType() != Material.STICK) {
            throw new IllegalStateException("Expected initial stick in hand");
        }
        active = new Session(actor, run, new AtomicInteger(), 2, false, mode.equals("scheduled_snapshot"));
    }

    private static Sample read(Session s, boolean repeat) {
        var player = s.actor;
        var inventory = player.getInventory();
        int slot = inventory.getHeldItemSlot();
        if (s.indexOnly) return new Sample(slot, "unread", -1, Bukkit.isOwnedByCurrentRegion(player));
        ItemStack stack = (repeat ? player.getInventory() : inventory).getItemInMainHand();
        String hand = stack == null ? "null" : stack.getType().name().toLowerCase(Locale.ROOT);
        int again = repeat ? player.getInventory().getHeldItemSlot() : -1;
        return new Sample(slot, hand, again, Bukkit.isOwnedByCurrentRegion(player));
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void select(PlayerItemHeldEvent event) {
        var s = active;
        if (s == null || !s.actor.getUniqueId().equals(event.getPlayer().getUniqueId())) return;
        int number = s.sequence.incrementAndGet();
        int from = event.getPreviousSlot(), to = event.getNewSlot();
        if (event.isCancelled() || from != (number - 1) % s.cycle || to != number % s.cycle
                || !Bukkit.isOwnedByCurrentRegion(s.actor)) {
            plugin.failed(s.run, new IllegalStateException("Unexpected hotbar transition"));
            return;
        }
        var before = read(s, false);
        plugin.onPlayer(s.actor, () -> read(s, s.snapshot)).thenCompose(first ->
            plugin.onPlayer(s.actor, () -> {
                var second = read(s, false);
                if (s.sequence.get() != number) throw new IllegalStateException("Overlapping hotbar transitions");
                plugin.emit("\"type\":\"scheduled_slots\",\"run\":\"%s\",\"number\":%d,"
                    + "\"before\":%d,\"before_hand\":\"%s\",\"first\":%d,\"first_hand\":\"%s\","
                    + "\"second\":%d,\"second_hand\":\"%s\",\"owned\":%b%s",
                    s.run, number, before.slot, before.hand, first.slot, first.hand, second.slot, second.hand,
                    before.owned && first.owned && second.owned,
                    s.snapshot ? ",\"again\":" + first.again : "");
                return true;
            })
        ).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(s.run, failure);
        });
    }

    void inspect(String run) {
        var s = active;
        if (s == null || !s.run.equals(run)) throw new IllegalStateException("Inactive scheduled slot test");
        plugin.emit("\"type\":\"scheduled_count\",\"run\":\"%s\",\"total\":%d", run, s.sequence.get());
    }
}
