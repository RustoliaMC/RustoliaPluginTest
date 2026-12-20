package org.rustoliamc.plugintest;

import java.util.Set;
import java.util.StringJoiner;
import java.util.function.Supplier;
import org.bukkit.Material;
import org.bukkit.entity.HumanEntity;
import org.bukkit.inventory.EntityEquipment;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.PlayerInventory;

/** Compare the same four slots through the inventory and equipment APIs, in boots-to-helmet order. */
final class ArmorProbe {
    private static final Set<String> MODES = Set.of("armor_empty", "armor_index", "armor_named", "armor_wear",
        "armor_quiet", "armor_slots", "armor_equip", "armor_silent", "armor_array", "armor_outfit",
        "armor_namedfalse", "armor_slotfalse");
    private static final EquipmentSlot[] SLOTS = {
        EquipmentSlot.FEET, EquipmentSlot.LEGS, EquipmentSlot.CHEST, EquipmentSlot.HEAD
    };

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    private static String describe(ItemStack item) {
        if (item == null) return "\"null\"";
        if (item.getType() == Material.AIR) return "\"air\"";
        if (item.getAmount() != 1) return "\"other\"";
        if (item.getType() == Material.DIAMOND_BOOTS) return "\"boots\"";
        if (item.getType() == Material.DIAMOND_LEGGINGS) return "\"leggings\"";
        if (item.getType() == Material.DIAMOND_CHESTPLATE) return "\"chestplate\"";
        if (item.getType() == Material.DIAMOND_HELMET) return "\"helmet\"";
        return "\"other\"";
    }

    private static String attempt(Supplier<String> call) {
        try {
            return call.get();
        } catch (UnsupportedOperationException e) {
            return "\"unsupported\"";
        } catch (IllegalArgumentException e) {
            return "\"invalid\"";
        } catch (IndexOutOfBoundsException e) {
            return "\"bounds\"";
        } catch (AbstractMethodError | NoSuchMethodError e) {
            return "\"missing\"";
        }
    }

    private static String contents(ItemStack[] items) {
        if (items == null) return "\"null\"";
        var result = new StringJoiner(",", "[", "]");
        for (ItemStack item : items) result.add(describe(item));
        return result.toString();
    }

    private static String items(java.util.function.IntFunction<ItemStack> get) {
        var result = new StringJoiner(",", "[", "]");
        for (int i = 0; i < SLOTS.length; i++) {
            int slot = i;
            result.add(attempt(() -> describe(get.apply(slot))));
        }
        return result.toString();
    }

    private static String read(HumanEntity actor, PlayerInventory inv, EntityEquipment eq) {
        return "{\"same\":" + (inv == eq) + ",\"holder\":" + attempt(() -> Boolean.toString(eq.getHolder() == actor))
            + ",\"indices\":" + items(i -> inv.getItem(36 + i))
            + ",\"inventory\":" + items(i -> switch (i) {
                case 0 -> inv.getBoots();
                case 1 -> inv.getLeggings();
                case 2 -> inv.getChestplate();
                default -> inv.getHelmet();
            }) + ",\"equipment\":" + items(i -> switch (i) {
                case 0 -> eq.getBoots();
                case 1 -> eq.getLeggings();
                case 2 -> eq.getChestplate();
                default -> eq.getHelmet();
            }) + ",\"slots\":" + items(i -> inv.getItem(SLOTS[i]))
            + ",\"equip_slots\":" + items(i -> eq.getItem(SLOTS[i]))
            + ",\"array\":" + attempt(() -> contents(inv.getArmorContents()))
            + ",\"outfit\":" + attempt(() -> contents(eq.getArmorContents())) + "}";
    }

    private static String write(Runnable call) {
        return attempt(() -> {
            call.run();
            return "\"accepted\"";
        });
    }

    private static String equip(PlayerInventory inv, EntityEquipment eq, String mode) {
        if (mode.equals("armor_empty")) return "[]";
        var gear = new ItemStack[] {
            ItemStack.of(Material.DIAMOND_BOOTS, 1), ItemStack.of(Material.DIAMOND_LEGGINGS, 1),
            ItemStack.of(Material.DIAMOND_CHESTPLATE, 1), ItemStack.of(Material.DIAMOND_HELMET, 1)
        };
        var results = new StringJoiner(",", "[", "]");
        switch (mode) {
            case "armor_array" -> results.add(write(() -> inv.setArmorContents(gear)));
            case "armor_outfit" -> results.add(write(() -> eq.setArmorContents(gear)));
            case "armor_named" -> {
                results.add(write(() -> inv.setBoots(gear[0])));
                results.add(write(() -> inv.setLeggings(gear[1])));
                results.add(write(() -> inv.setChestplate(gear[2])));
                results.add(write(() -> inv.setHelmet(gear[3])));
            }
            case "armor_wear" -> {
                results.add(write(() -> eq.setBoots(gear[0])));
                results.add(write(() -> eq.setLeggings(gear[1])));
                results.add(write(() -> eq.setChestplate(gear[2])));
                results.add(write(() -> eq.setHelmet(gear[3])));
            }
            case "armor_quiet", "armor_namedfalse" -> {
                boolean silent = mode.equals("armor_quiet");
                results.add(write(() -> eq.setBoots(gear[0], silent)));
                results.add(write(() -> eq.setLeggings(gear[1], silent)));
                results.add(write(() -> eq.setChestplate(gear[2], silent)));
                results.add(write(() -> eq.setHelmet(gear[3], silent)));
            }
            default -> {
                for (int i = 0; i < SLOTS.length; i++) {
                    int index = i;
                    results.add(switch (mode) {
                        case "armor_index" -> write(() -> inv.setItem(36 + index, gear[index]));
                        case "armor_slots" -> write(() -> inv.setItem(SLOTS[index], gear[index]));
                        case "armor_equip" -> write(() -> eq.setItem(SLOTS[index], gear[index]));
                        case "armor_silent", "armor_slotfalse" ->
                            write(() -> eq.setItem(SLOTS[index], gear[index], mode.equals("armor_silent")));
                        default -> throw new IllegalStateException("Unexpected armor mode");
                    });
                }
            }
        }
        return results.toString();
    }

    static String observe(HumanEntity actor, PlayerInventory inv, String mode, boolean first) {
        var eq = actor.getEquipment();
        if (!first) return read(actor, inv, eq);
        for (int slot = 36; slot < 40; slot++) {
            if (inv.getItem(slot) != null) throw new IllegalStateException("Armor slot already occupied");
        }
        return "{\"actions\":" + equip(inv, eq, mode) + ",\"worn\":" + read(actor, inv, eq) + "}";
    }
}
