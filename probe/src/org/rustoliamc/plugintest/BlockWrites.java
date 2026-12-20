package org.rustoliamc.plugintest;

import java.util.Locale;
import java.util.StringJoiner;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.block.Block;

/** One row of supported air blocks, with stone as the non-container control. */
final class BlockWrites {
    private static final Material[] TYPES = {Material.STONE, Material.ENDER_CHEST, Material.CHEST, Material.BARREL};
    private static final int[] OFFSETS = {-1, 1, 2, 4, 3};

    static boolean supports(String mode) {
        return mode.equals("write_quiet") || mode.equals("write_default") || mode.equals("write_physics");
    }

    private static int count(String mode) {
        return mode.equals("write_quiet") ? TYPES.length : TYPES.length + 1;
    }

    private static Block sample(Block anchor, int index) {
        var block = anchor.getRelative(OFFSETS[index], 0, 1);
        if (!Bukkit.isOwnedByCurrentRegion(block.getLocation())) throw new IllegalStateException("Wrong region");
        return block;
    }

    static String prepare(Block anchor, String mode) {
        var values = new StringJoiner(",", "[", "]");
        for (int i = 0; i < count(mode); i++) {
            var block = sample(anchor, i);
            var support = block.getRelative(0, -1, 0);
            support.setType(Material.STONE, false);
            if (block.getType() != Material.AIR || support.getType() != Material.STONE) {
                throw new IllegalStateException("Expected supported air");
            }
            boolean unsupported = false;
            try {
                // The last position in a physics-on run is an independent, physics-off stone control.
                if (i == TYPES.length) block.setType(Material.STONE, false);
                else if (mode.equals("write_quiet")) block.setType(TYPES[i], false);
                else if (mode.equals("write_physics")) block.setType(TYPES[i], true);
                else block.setType(TYPES[i]);
            } catch (UnsupportedOperationException refused) {
                unsupported = true;
            }
            values.add("{\"unsupported\":" + unsupported + ",\"immediate\":\""
                + block.getType().name().toLowerCase(Locale.ROOT) + "\"}");
        }
        return values.toString();
    }

    static String inspect(Block anchor, String mode) {
        var values = new StringJoiner(",", "[", "]");
        for (int i = 0; i < count(mode); i++) {
            values.add("\"" + sample(anchor, i).getType().name().toLowerCase(Locale.ROOT) + "\"");
        }
        return values.toString();
    }
}
