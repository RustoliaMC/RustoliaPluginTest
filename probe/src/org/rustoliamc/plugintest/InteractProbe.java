package org.rustoliamc.plugintest;

import java.util.Set;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.event.Event;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.BlockPlaceEvent;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.inventory.ItemStack;

/** Compare the two use results and any following placement from one right click. */
final class InteractProbe implements Listener {
    private static final Set<String> MODES = Set.of("interact_allow", "interact_cancel", "interact_deny",
        "interact_block", "interact_restore", "interact_hit");
    private record Session(Player actor, String run, String mode) {}
    private final RustoliaProbe plugin;
    private volatile Session active;

    InteractProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    void prepare(Player actor, String run, String mode) {
        actor.getInventory().setItemInMainHand(ItemStack.of(Material.DIRT, 8));
        active = new Session(actor, run, mode);
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(PlayerInteractEvent event) { observe(event, "LOWEST"); }

    @EventHandler(priority = EventPriority.NORMAL)
    public void normal(PlayerInteractEvent event) { observe(event, "NORMAL"); }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void onlyActive(PlayerInteractEvent event) { observe(event, "HIGH_IGNORE"); }

    @EventHandler(priority = EventPriority.HIGHEST)
    public void restore(PlayerInteractEvent event) { observe(event, "HIGHEST"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(PlayerInteractEvent event) { observe(event, "MONITOR"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void place(BlockPlaceEvent event) {
        Session s = active;
        if (s == null || !s.actor.getUniqueId().equals(event.getPlayer().getUniqueId())) return;
        plugin.emit("\"type\":\"interact_place\",\"run\":\"%s\",\"cancelled\":%b", s.run, event.isCancelled());
    }

    // Exercise both the legacy relative hit and the world-space replacement.
    @SuppressWarnings("deprecation")
    private static String hit(PlayerInteractEvent event) {
        var block = event.getClickedBlock();
        String relative;
        try {
            var point = event.getClickedPosition();
            relative = point == null ? "absent" : point.getX() == 0.5 && point.getY() == 0.5
                && point.getZ() == 1.0 ? "center" : "other";
        } catch (UnsupportedOperationException e) {
            relative = "unsupported";
        }
        String absolute;
        try {
            var point = event.getInteractionPoint();
            absolute = point == null ? "absent" : block != null && block.getWorld().equals(point.getWorld())
                && point.getX() == block.getX() + 0.5 && point.getY() == block.getY() + 0.5
                && point.getZ() == block.getZ() + 1.0 ? "center" : "other";
        } catch (UnsupportedOperationException e) {
            absolute = "unsupported";
        }
        return ",\"relative\":\"" + relative + "\",\"absolute\":\"" + absolute + "\"";
    }

    @SuppressWarnings("deprecation")
    private void observe(PlayerInteractEvent event, String priority) {
        Session s = active;
        if (s == null) return;
        try {
            Player player = event.getPlayer();
            if (!s.actor.getUniqueId().equals(player.getUniqueId())) return;
            if (priority.equals("NORMAL")) {
                switch (s.mode) {
                    case "interact_cancel", "interact_restore" -> event.setCancelled(true);
                    case "interact_deny" -> event.setUseItemInHand(Event.Result.DENY);
                    case "interact_block" -> event.setUseInteractedBlock(Event.Result.DENY);
                }
            }
            if (priority.equals("HIGHEST") && s.mode.equals("interact_restore")) event.setCancelled(false);
            var item = event.getItem();
            var block = event.getClickedBlock();
            var hand = event.getHand();
            plugin.emit("\"type\":\"interact_event\",\"run\":\"%s\",\"priority\":\"%s\",\"action\":\"%s\","
                + "\"x\":%d,\"y\":%d,\"z\":%d,\"hand\":\"%s\",\"face\":\"%s\","
                + "\"has_block\":%b,\"has_item\":%b,\"block_item\":%b,"
                + "\"stone\":%b,\"dirt\":%b,\"stack\":%b,\"block_use\":\"%s\",\"item_use\":\"%s\","
                + "\"cancelled\":%b,\"handlers\":%b,\"owned\":%b%s",
                s.run, priority, event.getAction().name(),
                block == null ? 0 : block.getX(), block == null ? 0 : block.getY(), block == null ? 0 : block.getZ(),
                hand == null ? "NONE" : hand.name(),
                event.getBlockFace().name(), event.hasBlock(), event.hasItem(), event.isBlockInHand(),
                block != null && block.getType() == Material.STONE, event.getMaterial() == Material.DIRT,
                item != null && item.getType() == Material.DIRT && item.getAmount() == 8,
                event.useInteractedBlock().name(), event.useItemInHand().name(), event.isCancelled(),
                event.getHandlers() == PlayerInteractEvent.getHandlerList(), Bukkit.isOwnedByCurrentRegion(player),
                s.mode.equals("interact_hit") ? hit(event) : "");
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(s.run, e);
        }
    }
}
