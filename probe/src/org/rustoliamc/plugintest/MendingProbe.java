package org.rustoliamc.plugintest;

import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.enchantments.Enchantment;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerItemHeldEvent;
import org.bukkit.event.player.PlayerItemMendEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.Damageable;

/** Select a damaged tool, then apply a known amount of experience on its owner's scheduler. */
final class MendingProbe implements Listener {
    private static final Set<String> MODES = Set.of("mend_bypass", "mend_allow", "mend_direct", "mend_cancel");
    private record Session(Player actor, String run, String mode, AtomicBoolean started) {}
    private final RustoliaProbe plugin;
    private volatile Session active;

    MendingProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    private static int damage(ItemStack tool) {
        if (tool == null || tool.getType() != Material.DIAMOND_PICKAXE
                || tool.getEnchantmentLevel(Enchantment.MENDING) != 1
                || !(tool.getItemMeta() instanceof Damageable meta)) return -1;
        return meta.getDamage();
    }

    void prepare(Player actor, String run, String mode) {
        var inventory = actor.getInventory();
        if (inventory.getHeldItemSlot() != 0 || actor.getLevel() != 0 || actor.getExp() != 0f
                || actor.getTotalExperience() != 0) throw new IllegalStateException("Expected fresh player");
        var tool = ItemStack.of(Material.DIAMOND_PICKAXE);
        var meta = (Damageable) tool.getItemMeta();
        meta.setDamage(8);
        if (!tool.setItemMeta(meta)) throw new IllegalStateException("Damage setup rejected");
        tool.addEnchantment(Enchantment.MENDING, 1);
        inventory.setItem(1, tool);
        if (damage(inventory.getItem(1)) != 8) throw new IllegalStateException("Invalid test pickaxe");
        for (var listener : PlayerItemMendEvent.getHandlerList().getRegisteredListeners()) {
            if (listener.getPlugin() == plugin) {
                active = new Session(actor, run, mode, new AtomicBoolean());
                return;
            }
        }
        throw new IllegalStateException("Missing mend listener");
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(PlayerItemMendEvent event) { observe(event, "LOWEST"); }

    @EventHandler(priority = EventPriority.NORMAL)
    public void normal(PlayerItemMendEvent event) { observe(event, "NORMAL"); }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void onlyActive(PlayerItemMendEvent event) { observe(event, "HIGH_IGNORE"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(PlayerItemMendEvent event) { observe(event, "MONITOR"); }

    private void observe(PlayerItemMendEvent event, String priority) {
        var s = active;
        if (s == null || !s.started.get()) return;
        try {
            if (!s.actor.getUniqueId().equals(event.getPlayer().getUniqueId())) return;
            if (s.mode.equals("mend_cancel") && priority.equals("NORMAL")) event.setCancelled(true);
            plugin.emit("\"type\":\"mend_event\",\"run\":\"%s\",\"priority\":\"%s\","
                + "\"damage\":%d,\"repair\":%d,\"consumed\":%d,\"hand\":%b,\"cancelled\":%b,"
                + "\"owned\":%b,\"handlers\":%b",
                s.run, priority, damage(event.getItem()), event.getRepairAmount(), event.getConsumedExperience(),
                event.getSlot() == EquipmentSlot.HAND, event.isCancelled(), Bukkit.isOwnedByCurrentRegion(s.actor),
                event.getHandlers() == PlayerItemMendEvent.getHandlerList());
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(s.run, e);
        }
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void select(PlayerItemHeldEvent event) {
        var s = active;
        if (s == null || !s.actor.getUniqueId().equals(event.getPlayer().getUniqueId())
                || event.getPreviousSlot() != 0 || event.getNewSlot() != 1) return;
        plugin.onPlayer(s.actor, () -> {
            var p = s.actor;
            if (!s.started.compareAndSet(false, true)) throw new IllegalStateException("Duplicate mend trigger");
            var inventory = p.getInventory();
            var held = inventory.getItemInMainHand();
            int selected = inventory.getHeldItemSlot();
            if (damage(held) != 8 || selected != 1) {
                throw new IllegalStateException("Invalid mend trigger, slot " + selected + ", hand " + describe(held)
                    + ", slot one " + describe(inventory.getItem(1)));
            }
            String result = "ok";
            Integer remaining = null;
            try {
                switch (s.mode) {
                    case "mend_bypass" -> p.giveExp(6);
                    case "mend_direct" -> remaining = p.applyMending(6);
                    case "mend_allow", "mend_cancel" -> p.giveExp(6, true);
                    default -> throw new IllegalStateException("Unknown mending action");
                }
            } catch (UnsupportedOperationException unsupported) {
                result = "unsupported";
            }
            plugin.emit("\"type\":\"mend_applied\",\"run\":\"%s\",\"result\":\"%s\","
                + "\"remaining\":%s,\"state\":%s", s.run, result, remaining, snapshot(p));
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(s.run, failure);
        });
    }

    private static String describe(ItemStack stack) {
        if (stack == null) return "empty";
        int wear = stack.getItemMeta() instanceof Damageable meta ? meta.getDamage() : -1;
        return stack.getType() + " damage " + wear + " mending " + stack.getEnchantmentLevel(Enchantment.MENDING);
    }

    private static String snapshot(Player p) {
        float progress = p.getExp();
        if (!Float.isFinite(progress)) throw new IllegalStateException("Invalid experience progress");
        return "{\"damage\":" + damage(p.getInventory().getItemInMainHand()) + ",\"level\":" + p.getLevel()
            + ",\"progress\":" + Math.round(progress * 1000) + ",\"points\":" + p.getTotalExperience() + "}";
    }

    void inspect(String run) {
        var s = active;
        if (s == null || !s.run.equals(run) || !s.started.get()) throw new IllegalStateException("No mend trigger");
        plugin.onPlayer(s.actor, () -> {
            plugin.emit("\"type\":\"mend_inspected\",\"run\":\"%s\",\"state\":%s", run, snapshot(s.actor));
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
