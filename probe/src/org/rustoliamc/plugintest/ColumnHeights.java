package org.rustoliamc.plugintest;

import java.util.StringJoiner;
import org.bukkit.HeightMap;
import org.bukkit.block.Block;

/** Read each live heightmap at one column through both coordinate and location overloads. */
final class ColumnHeights {
    private ColumnHeights() {}

    static String read(Block target) {
        var rows = new StringJoiner(",", "{", "}");
        rows.add(row(target, null));
        for (var map : new HeightMap[] {HeightMap.MOTION_BLOCKING, HeightMap.MOTION_BLOCKING_NO_LEAVES,
                HeightMap.OCEAN_FLOOR, HeightMap.WORLD_SURFACE}) {
            rows.add(row(target, map));
        }
        return rows.toString();
    }

    private static String row(Block target, HeightMap map) {
        var world = target.getWorld();
        int x = target.getX(), z = target.getZ();
        var location = target.getLocation().add(0.75, -5.5, 0.25);
        var initial = location.clone();
        int byCoords = map == null ? world.getHighestBlockYAt(x, z) : world.getHighestBlockYAt(x, z, map);
        int byLocation = map == null ? world.getHighestBlockYAt(location) : world.getHighestBlockYAt(location, map);
        var first = map == null ? world.getHighestBlockAt(x, z) : world.getHighestBlockAt(x, z, map);
        var second = map == null ? world.getHighestBlockAt(location) : world.getHighestBlockAt(location, map);
        boolean column = sameColumn(target, first) && sameColumn(target, second);
        return "\"" + (map == null ? "default" : map.name()) + "\":{\"y_xz\":" + byCoords
            + ",\"y_loc\":" + byLocation + ",\"block_xz\":" + first.getY() + ",\"block_loc\":" + second.getY()
            + ",\"column\":" + column + ",\"unchanged\":" + location.equals(initial) + "}";
    }

    private static boolean sameColumn(Block target, Block answer) {
        return target.getX() == answer.getX() && target.getZ() == answer.getZ()
            && target.getWorld().equals(answer.getWorld());
    }
}
