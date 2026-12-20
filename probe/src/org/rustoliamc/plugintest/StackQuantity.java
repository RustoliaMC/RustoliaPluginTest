package org.rustoliamc.plugintest;

import java.util.Set;
import org.bukkit.Material;
import org.bukkit.inventory.ItemStack;

import static org.rustoliamc.plugintest.StackProbe.attempt;
import static org.rustoliamc.plugintest.StackProbe.describe;

/** Test object identity and observe both references during a single player task. */
final class StackQuantity {
    private static final Set<String> MODES = Set.of(
        "quantity_clone", "quantity_copy", "quantity_single", "quantity_three", "quantity_same",
        "quantity_more", "quantity_nothing", "quantity_type", "quantity_typematch", "quantity_air",
        "quantity_add", "quantity_increase", "quantity_limit", "quantity_full", "quantity_sword",
        "quantity_subtract", "quantity_decrease", "quantity_last", "quantity_under");

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    private static ItemStack initial(String mode) {
        return switch (mode) {
            case "quantity_limit" -> ItemStack.of(Material.DIAMOND, 63);
            case "quantity_full" -> ItemStack.of(Material.SNOWBALL, 16);
            case "quantity_sword" -> ItemStack.of(Material.DIAMOND_SWORD, 1);
            case "quantity_last" -> ItemStack.of(Material.DIAMOND, 1);
            default -> ItemStack.of(Material.DIAMOND, 5);
        };
    }

    @SuppressWarnings({"deprecation", "removal"})
    private static ItemStack operate(ItemStack source, String mode) {
        return switch (mode) {
            case "quantity_clone" -> source.clone();
            case "quantity_copy" -> new ItemStack(source);
            case "quantity_single" -> source.asOne();
            case "quantity_three" -> source.asQuantity(3);
            case "quantity_same" -> source.asQuantity(5);
            case "quantity_more" -> source.asQuantity(65);
            case "quantity_nothing" -> source.asQuantity(0);
            case "quantity_type" -> source.withType(Material.STICK);
            case "quantity_typematch" -> source.withType(Material.DIAMOND);
            case "quantity_air" -> source.withType(Material.AIR);
            case "quantity_add" -> source.add();
            case "quantity_increase" -> source.add(3);
            case "quantity_limit" -> source.add(3);
            case "quantity_full" -> source.add();
            case "quantity_sword" -> source.add(5);
            case "quantity_subtract" -> source.subtract();
            case "quantity_decrease" -> source.subtract(3);
            case "quantity_last" -> source.subtract();
            case "quantity_under" -> source.subtract(7);
            default -> throw new AssertionError("Unknown stack operation");
        };
    }

    static String apply(String mode) {
        var source = initial(mode);
        String before = describe(source);
        String result = attempt(() -> {
            var value = operate(source, mode);
            String snapshot = "{\"same\":" + (value == source)
                + ",\"value\":" + describe(value) + ",\"source\":" + describe(source);
            return snapshot + ",\"edited\":" + editCopy(value, mode) + "}";
        });
        return "{\"before\":" + before + ",\"operation\":" + result + ",\"after\":" + describe(source) + "}";
    }

    private static String editCopy(ItemStack value, String mode) {
        return switch (mode) {
            case "quantity_clone", "quantity_copy", "quantity_single", "quantity_three", "quantity_same",
                 "quantity_more", "quantity_type", "quantity_typematch" -> attempt(() -> {
                value.setAmount(7);
                return describe(value);
            });
            default -> "\"skipped\"";
        };
    }
}
