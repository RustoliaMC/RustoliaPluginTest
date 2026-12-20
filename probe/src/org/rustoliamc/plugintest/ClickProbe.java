package org.rustoliamc.plugintest;

import java.util.Locale;
import java.util.Set;
import org.bukkit.Bukkit;
import org.bukkit.GameMode;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.event.Event;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.inventory.ItemStack;

/** Pickup from the first hotbar slot in the personal survival inventory. */
final class ClickProbe implements Listener {
    private static final Set<String> MODES = Set.of("click_allow", "click_cancel", "click_deny",
        "click_right", "click_restore", "click_view", "click_transfer", "click_watch");
    private record Session(Player actor, String run, String mode) {}
    private final RustoliaProbe plugin;
    private volatile Session active;

    ClickProbe(RustoliaProbe plugin) {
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
        if (!inventory.isEmpty() || inventory.getHeldItemSlot() != 0 || !player.getItemOnCursor().isEmpty()) {
            throw new IllegalStateException("Expected empty personal inventory, cursor and slot zero");
        }
        player.setGameMode(GameMode.SURVIVAL);
        inventory.setItemInMainHand(ItemStack.of(Material.DIAMOND, 5));
        player.updateInventory();
        active = new Session(player, run, mode);
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(InventoryClickEvent event) { observe(event, "LOWEST"); }

    @EventHandler(priority = EventPriority.NORMAL)
    public void normal(InventoryClickEvent event) { observe(event, "NORMAL"); }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void onlyActive(InventoryClickEvent event) { observe(event, "HIGH_IGNORE"); }

    @EventHandler(priority = EventPriority.HIGHEST)
    public void restore(InventoryClickEvent event) { observe(event, "HIGHEST"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(InventoryClickEvent event) { observe(event, "MONITOR"); }

    private static String item(ItemStack stack) {
        if (stack == null || stack.isEmpty()) return "{\"item\":\"air\",\"count\":0}";
        return "{\"item\":\"" + stack.getType().name().toLowerCase(Locale.ROOT)
            + "\",\"count\":" + stack.getAmount() + "}";
    }

    private static String view(InventoryClickEvent event) {
        var view = event.getView();
        int raw = event.getRawSlot();
        return String.format(",\"type_name\":\"%s\",\"viewer\":%b,\"bottom\":%b,\"converted\":%d,"
            + "\"slot_type\":\"%s\",\"stack\":%s,\"view_cursor\":%s",
            view.getType().name(), view.getPlayer().getUniqueId().equals(event.getWhoClicked().getUniqueId()),
            view.getBottomInventory().equals(event.getClickedInventory()), view.convertSlot(raw),
            view.getSlotType(raw).name(), item(view.getItem(raw)), item(view.getCursor()));
    }

    private void observe(InventoryClickEvent event, String priority) {
        var s = active;
        if (s == null) return;
        try {
            if (s.mode.equals("click_transfer")) return;
            if (s.mode.equals("click_watch")) {
                if (priority.equals("LOWEST")) {
                    plugin.emit("\"type\":\"observed_click\",\"run\":\"%s\",\"raw\":%d", s.run, event.getRawSlot());
                }
                return;
            }
            if (!s.actor.getUniqueId().equals(event.getWhoClicked().getUniqueId())) return;
            if (priority.equals("NORMAL")) {
                if (s.mode.equals("click_cancel") || s.mode.equals("click_restore")) event.setCancelled(true);
                if (s.mode.equals("click_deny")) event.setResult(Event.Result.DENY);
            }
            if (priority.equals("HIGHEST") && s.mode.equals("click_restore")) event.setCancelled(false);
            plugin.emit("\"type\":\"click_event\",\"run\":\"%s\",\"priority\":\"%s\",\"owned\":%b,"
                + "\"handlers\":%b,\"click\":\"%s\",\"action\":\"%s\",\"raw\":%d,\"slot\":%d,"
                + "\"hotbar\":%d,\"category\":\"%s\",\"left\":%b,\"right\":%b,\"shift\":%b,"
                + "\"current\":%s,\"cursor\":%s,\"result\":\"%s\",\"cancelled\":%b%s",
                s.run, priority, Bukkit.isOwnedByCurrentRegion(s.actor),
                event.getHandlers() == InventoryClickEvent.getHandlerList(),
                event.getClick().name(), event.getAction().name(), event.getRawSlot(), event.getSlot(),
                event.getHotbarButton(), event.getSlotType().name(), event.isLeftClick(), event.isRightClick(),
                event.isShiftClick(), item(event.getCurrentItem()), item(event.getCursor()), event.getResult().name(),
                event.isCancelled(), s.mode.equals("click_view") ? view(event) : "");
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(s.run, e);
        }
    }

    void inspect(String run) {
        var s = active;
        if (s == null || !s.run.equals(run)) throw new IllegalStateException("No click fixture");
        plugin.onPlayer(s.actor, () -> {
            if (s.actor.getGameMode() != GameMode.SURVIVAL || s.actor.getInventory().getHeldItemSlot() != 0) {
                throw new IllegalStateException("Unexpected click context");
            }
            if (s.mode.equals("click_transfer") || s.mode.equals("click_watch")) {
                var inventory = s.actor.getInventory();
                String cursors = s.mode.equals("click_transfer")
                    ? ",\"cursor\":" + item(s.actor.getItemOnCursor())
                        + ",\"view_cursor\":" + item(s.actor.getOpenInventory().getCursor())
                    : "";
                plugin.emit("\"type\":\"transfer_inspected\",\"run\":\"%s\",\"hand\":%s,\"next_slot\":%s%s",
                    run, item(inventory.getItemInMainHand()), item(inventory.getItem(1)), cursors);
                return true;
            }
            plugin.emit("\"type\":\"click_inspected\",\"run\":\"%s\",\"hand\":%s,\"cursor\":%s", run,
                item(s.actor.getInventory().getItemInMainHand()), item(s.actor.getItemOnCursor()));
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
