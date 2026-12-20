package org.rustoliamc.plugintest;

import java.util.Locale;
import java.util.Set;
import java.util.function.BooleanSupplier;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.BlockPlaceEvent;
import org.bukkit.inventory.ItemStack;

/** Inspect one natural dirt placement against the south face of the fixture. */
final class PlaceProbe implements Listener {
    private static final Set<String> MODES = Set.of("place_allow", "place_cancel", "place_deny", "place_snapshot");
    private record Session(String run, String mode) {}
    private final RustoliaProbe plugin;
    private volatile Session active;

    PlaceProbe(RustoliaProbe plugin) {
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
        active = new Session(run, mode);
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(BlockPlaceEvent event) { observe(event, "LOWEST"); }

    @EventHandler(priority = EventPriority.NORMAL)
    public void normal(BlockPlaceEvent event) { observe(event, "NORMAL"); }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void onlyActive(BlockPlaceEvent event) { observe(event, "HIGH_IGNORE"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(BlockPlaceEvent event) { observe(event, "MONITOR"); }

    private static String name(Material material) {
        return material.name().toLowerCase(Locale.ROOT);
    }

    private static String association(BooleanSupplier matches) {
        try {
            return matches.getAsBoolean() ? "same" : "different";
        } catch (IllegalStateException unplaced) {
            return "illegal_state";
        }
    }

    private void snapshot(BlockPlaceEvent event, String run) {
        var before = event.getBlockReplacedState();
        var placed = event.getBlockPlaced();
        boolean anchored = before.isPlaced();
        String world = association(() -> before.getWorld().equals(placed.getWorld()));
        String block = association(() -> before.getBlock().equals(placed));
        plugin.emit("\"type\":\"place_event\",\"run\":\"%s\",\"priority\":\"LOWEST\","
            + "\"x\":%d,\"y\":%d,\"z\":%d,\"owned\":%b,\"anchored\":%b,"
            + "\"state_world\":\"%s\",\"state_block\":\"%s\",\"replaced\":\"%s\",\"actor\":%b",
            run, placed.getX(), placed.getY(), placed.getZ(), Bukkit.isOwnedByCurrentRegion(placed.getLocation()),
            anchored, world, block, name(before.getType()), event.getPlayer().getName().equals("Alice"));
    }

    private void observe(BlockPlaceEvent event, String priority) {
        Session session = active;
        if (session == null) return;
        try {
            if (session.mode.equals("place_snapshot")) {
                if (priority.equals("LOWEST")) snapshot(event, session.run);
                return;
            }
            if (priority.equals("NORMAL")) {
                if (session.mode.equals("place_cancel")) event.setCancelled(true);
                if (session.mode.equals("place_deny")) event.setBuild(false);
            }
            var placed = event.getBlockPlaced();
            var against = event.getBlockAgainst();
            var before = event.getBlockReplacedState();
            boolean owned = Bukkit.isOwnedByCurrentRegion(placed.getLocation());
            boolean sameCoordinates = before.getX() == placed.getX() && before.getY() == placed.getY()
                && before.getZ() == placed.getZ();
            plugin.emit("\"type\":\"place_event\",\"run\":\"%s\",\"priority\":\"%s\","
                + "\"x\":%d,\"y\":%d,\"z\":%d,\"owned\":%b,\"cancelled\":%b,\"can_build\":%b,"
                + "\"placed\":\"%s\",\"against\":\"%s\",\"replaced\":\"%s\",\"same_coords\":%b,"
                + "\"hand\":\"%s\",\"item\":\"%s\",\"actor\":%b",
                session.run, priority, placed.getX(), placed.getY(), placed.getZ(), owned, event.isCancelled(),
                event.canBuild(), owned ? name(placed.getType()) : "unknown", owned ? name(against.getType()) : "unknown",
                name(before.getType()), sameCoordinates, event.getHand().name(), name(event.getItemInHand().getType()),
                event.getPlayer().getName().equals("Alice"));
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(session.run, e);
        }
    }
}
