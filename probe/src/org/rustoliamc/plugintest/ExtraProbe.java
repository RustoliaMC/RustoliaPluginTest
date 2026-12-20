package org.rustoliamc.plugintest;

import java.util.Set;
import java.util.StringJoiner;
import java.util.function.Supplier;
import org.bukkit.Material;
import org.bukkit.entity.HumanEntity;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.PlayerInventory;

/** Keep slot indices and the inventory menu separate for body and saddle equipment. */
final class ExtraProbe {
    private static final Set<String> SEEDED = Set.of("extra_read", "extra_single", "extra_long", "extra_reset",
        "extra_padpair", "extra_padfull", "extra_emptyfull", "extra_overlong");
    private static final Set<String> FOCUSED = Set.of("extra_index_off", "extra_player_off", "extra_player_body",
        "extra_player_saddle", "extra_equipment_off", "extra_equipment_body", "extra_equipment_saddle",
        "extra_padpair", "extra_padfull", "extra_emptyfull", "extra_array_body", "extra_array_saddle",
        "extra_overlong");
    private static final Set<String> EMPTY = Set.of("extra_blank", "extra_full", "extra_body", "extra_saddle",
        "extra_lower", "extra_upper");
    private static final EquipmentSlot[] SLOTS = {EquipmentSlot.OFF_HAND, EquipmentSlot.BODY, EquipmentSlot.SADDLE};

    static boolean supports(String mode) {
        return SEEDED.contains(mode) || EMPTY.contains(mode) || FOCUSED.contains(mode);
    }

    static void prepare(PlayerInventory inventory, String mode) {
        if (SEEDED.contains(mode)) inventory.setItemInOffHand(ItemStack.of(Material.DIAMOND, 4));
    }

    private static String observe(Supplier<String> operation) {
        try {
            return operation.get();
        } catch (ArrayIndexOutOfBoundsException e) {
            return "\"array_bounds\"";
        } catch (IndexOutOfBoundsException e) {
            return "\"bounds\"";
        } catch (IllegalArgumentException e) {
            return "\"invalid\"";
        } catch (UnsupportedOperationException e) {
            return "\"unsupported\"";
        } catch (AbstractMethodError | NoSuchMethodError e) {
            return "\"missing\"";
        }
    }

    private static String name(ItemStack item) {
        return "\"" + StorageProbe.item(item) + "\"";
    }

    private static String array(PlayerInventory inv) {
        var items = inv.getExtraContents();
        if (items == null) return "\"null\"";
        var result = new StringJoiner(",", "[", "]");
        for (var item : items) result.add(name(item));
        return result.toString();
    }

    private static String triple(java.util.function.IntFunction<ItemStack> get) {
        var entries = new StringJoiner(",", "[", "]");
        for (int i = 0; i < SLOTS.length; i++) {
            int index = i;
            entries.add(observe(() -> name(get.apply(index))));
        }
        return entries.toString();
    }

    private static String read(HumanEntity actor, PlayerInventory inv, String mode) {
        String indexed = "{\"indexed\":" + triple(i -> inv.getItem(40 + i))
            + ",\"extra\":" + observe(() -> array(inv));
        if (FOCUSED.contains(mode)) return indexed + "}";
        var eq = actor.getEquipment();
        return indexed
            + ",\"inventory\":" + triple(i -> inv.getItem(SLOTS[i]))
            + ",\"equipment\":" + triple(i -> eq.getItem(SLOTS[i]))
            + ",\"offhand\":" + observe(() -> name(eq.getItemInOffHand())) + "}";
    }

    private static Runnable replace(PlayerInventory inv, ItemStack... items) {
        return () -> inv.setExtraContents(items);
    }

    private static Runnable put(PlayerInventory inv, int slot, Material type, int count) {
        var stack = ItemStack.of(type, count);
        return () -> inv.setItem(slot, stack);
    }

    private static Runnable bySlot(HumanEntity actor, PlayerInventory inv, String mode) {
        var slot = switch (mode) {
            case "extra_player_body", "extra_equipment_body" -> EquipmentSlot.BODY;
            case "extra_player_saddle", "extra_equipment_saddle" -> EquipmentSlot.SADDLE;
            case "extra_player_off", "extra_equipment_off" -> EquipmentSlot.OFF_HAND;
            default -> throw new IllegalStateException("Unknown extra slot");
        };
        var item = mode.endsWith("_saddle") ? ItemStack.of(Material.STICK, 3) : ItemStack.of(Material.DIAMOND, 2);
        if (mode.startsWith("extra_player_")) return () -> inv.setItem(slot, item);
        var eq = actor.getEquipment();
        return () -> eq.setItem(slot, item);
    }

    private static String change(HumanEntity actor, PlayerInventory inv, String mode) {
        if (mode.equals("extra_read") || mode.equals("extra_blank")) return "\"read\"";
        Runnable operation = switch (mode) {
            case "extra_reset" -> replace(inv);
            case "extra_index_off" -> put(inv, 40, Material.DIAMOND, 2);
            case "extra_player_off", "extra_player_body", "extra_player_saddle",
                 "extra_equipment_off", "extra_equipment_body", "extra_equipment_saddle" -> bySlot(actor, inv, mode);
            case "extra_padpair" -> replace(inv, ItemStack.of(Material.STICK, 5), null);
            case "extra_padfull" -> replace(inv, ItemStack.of(Material.STICK, 5), null, null);
            case "extra_overlong" -> replace(inv, ItemStack.of(Material.STICK, 5), null, null, null);
            case "extra_emptyfull" -> replace(inv, new ItemStack[3]);
            case "extra_array_body" -> replace(inv, null, ItemStack.of(Material.DIAMOND, 2), null);
            case "extra_array_saddle" -> replace(inv, null, null, ItemStack.of(Material.STICK, 3));
            case "extra_single" -> replace(inv, ItemStack.of(Material.STICK, 5));
            case "extra_full" -> replace(inv, ItemStack.of(Material.STICK, 5), ItemStack.of(Material.DIAMOND, 2),
                ItemStack.of(Material.STICK, 3));
            case "extra_long" -> replace(inv, ItemStack.of(Material.STICK, 5), ItemStack.of(Material.DIAMOND, 2),
                ItemStack.of(Material.STICK, 3), ItemStack.of(Material.DIAMOND, 1));
            case "extra_body" -> put(inv, 41, Material.DIAMOND, 2);
            case "extra_saddle" -> put(inv, 42, Material.STICK, 3);
            case "extra_lower" -> put(inv, -1, Material.STICK, 1);
            case "extra_upper" -> put(inv, 43, Material.STICK, 1);
            default -> throw new IllegalStateException("Unexpected extra test");
        };
        return observe(() -> {
            operation.run();
            return "\"accepted\"";
        });
    }

    static String sample(HumanEntity actor, PlayerInventory inv, String mode, boolean first) {
        if (!first) return read(actor, inv, mode);
        return "{\"action\":" + change(actor, inv, mode) + ",\"value\":" + read(actor, inv, mode) + "}";
    }
}
