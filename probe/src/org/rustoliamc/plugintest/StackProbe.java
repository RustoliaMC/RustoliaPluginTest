package org.rustoliamc.plugintest;

import java.util.Locale;
import java.util.Set;
import java.util.function.Supplier;
import org.bukkit.Material;
import org.bukkit.inventory.ItemStack;

/** Detached values only. No items created here go into the player's inventory. */
final class StackProbe {
    private static final Set<String> MODES = Set.of(
        "stack_single", "stack_count", "stack_snowball", "stack_sword", "stack_over", "stack_empty",
        "stack_zero", "stack_negative", "stack_water", "stack_legacy", "stack_amount", "stack_air",
        "stack_noitems", "stack_copyofnull", "stack_nullmaterial");

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    // Keep failures in a getter distinct from failures creating the object.
    static String attempt(Supplier<String> command) {
        try {
            return command.get();
        } catch (IllegalArgumentException ex) {
            return "\"invalid\"";
        } catch (UnsupportedOperationException ex) {
            return "\"unsupported\"";
        } catch (IllegalStateException ex) {
            return "\"state\"";
        } catch (NullPointerException ex) {
            return "\"null_pointer\"";
        } catch (NoSuchMethodError | AbstractMethodError ex) {
            return "\"missing\"";
        }
    }

    private static String type(ItemStack item) {
        var material = item.getType();
        if (material == null) return "\"null\"";
        return switch (material.name()) {
            case "DIAMOND", "DIAMOND_SWORD", "SNOWBALL", "STICK", "WATER", "AIR" ->
                "\"" + material.name().toLowerCase(Locale.ROOT) + "\"";
            default -> "\"other\"";
        };
    }

    static String describe(ItemStack item) {
        if (item == null) return "\"null\"";
        return "{\"type\":" + attempt(() -> type(item))
            + ",\"amount\":" + attempt(() -> Integer.toString(item.getAmount()))
            + ",\"empty\":" + attempt(() -> Boolean.toString(item.isEmpty()))
            + ",\"limit\":" + attempt(() -> Integer.toString(item.getMaxStackSize())) + "}";
    }

    @SuppressWarnings({"deprecation", "removal"})
    static String create(String mode) {
        return attempt(() -> describe(switch (mode) {
            case "stack_single" -> ItemStack.of(Material.DIAMOND);
            case "stack_count" -> ItemStack.of(Material.DIAMOND, 5);
            case "stack_snowball" -> ItemStack.of(Material.SNOWBALL, 16);
            case "stack_sword" -> ItemStack.of(Material.DIAMOND_SWORD);
            case "stack_over" -> ItemStack.of(Material.DIAMOND, 65);
            case "stack_empty" -> ItemStack.empty();
            case "stack_zero" -> ItemStack.of(Material.DIAMOND, 0);
            case "stack_negative" -> ItemStack.of(Material.DIAMOND, -1);
            case "stack_water" -> ItemStack.of(Material.WATER);
            case "stack_legacy" -> new ItemStack(Material.DIAMOND);
            case "stack_amount" -> new ItemStack(Material.DIAMOND, 5);
            case "stack_air" -> new ItemStack(Material.AIR);
            case "stack_noitems" -> new ItemStack(Material.DIAMOND, 0);
            case "stack_copyofnull" -> new ItemStack((ItemStack) null);
            case "stack_nullmaterial" -> new ItemStack((Material) null);
            default -> throw new AssertionError("Unknown stack input");
        }));
    }
}
