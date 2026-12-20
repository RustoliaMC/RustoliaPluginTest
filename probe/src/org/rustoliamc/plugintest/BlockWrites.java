package org.rustoliamc.plugintest;

import java.util.Locale;
import java.util.StringJoiner;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.block.Block;

/** One row of supported air blocks, with stone as the non-container control. */
final class BlockWrites {
    private static final Material[] TYPES = {Material.STONE, Material.ENDER_CHEST, Material.CHEST, Material.BARREL};
    private static final int[] OFFSETS = {-1, 1, 2, 4};

    static boolean supports(String mode) {
        return mode.equals("write_quiet") || mode.equals("write_default");
    }

    private static Block sample(Block anchor, int index) {
        var block = anchor.getRelative(OFFSETS[index], 0, 1);
        if (!Bukkit.isOwnedByCurrentRegion(block.getLocation())) throw new IllegalStateException("Wrong region");
        return block;
    }

    static String prepare(Block anchor, String mode) {
        var values = new StringJoiner(",", "[", "]");
        for (int i = 0; i < TYPES.length; i++) {
            var block = sample(anchor, i);
            var support = block.getRelative(0, -1, 0);
            support.setType(Material.STONE, false);
            if (block.getType() != Material.AIR || support.getType() != Material.STONE) {
                throw new IllegalStateException("Expected supported air");
            }
            boolean unsupported = false;
            try {
                if (mode.equals("write_quiet")) block.setType(TYPES[i], false);
                else block.setType(TYPES[i]);
            } catch (UnsupportedOperationException refused) {
                unsupported = true;
            }
            values.add("{\"unsupported\":" + unsupported + ",\"immediate\":\""
                + block.getType().name().toLowerCase(Locale.ROOT) + "\"}");
        }
        return values.toString();
    }

    static String inspect(Block anchor) {
        var values = new StringJoiner(",", "[", "]");
        for (int i = 0; i < TYPES.length; i++) {
            values.add("\"" + sample(anchor, i).getType().name().toLowerCase(Locale.ROOT) + "\"");
        }
        return values.toString();
    }
}
