package org.rustoliamc.plugintest;

import java.util.Set;
import java.util.function.Supplier;
import org.bukkit.Material;
import org.bukkit.entity.HumanEntity;
import org.bukkit.inventory.EntityEquipment;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.PlayerInventory;

/** Replace an occupied selected slot and offhand, keeping each overload independently observable. */
@SuppressWarnings("deprecation")
final class HandEquipment {
    private static final Set<String> MODES = Set.of("hands_watch", "hands_inventory", "hands_equipment",
        "hands_quiet", "hands_audible", "hands_slots", "hands_silent", "hands_normal", "hands_legacy", "hands_old");

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    private static String attempt(Supplier<String> call) {
        try {
            return call.get();
        } catch (IllegalArgumentException e) {
            return "\"invalid\"";
        } catch (UnsupportedOperationException e) {
            return "\"unsupported\"";
        } catch (AbstractMethodError | NoSuchMethodError e) {
            return "\"missing\"";
        }
    }

    private static String item(Supplier<ItemStack> method) {
        return attempt(() -> "\"" + StorageProbe.item(method.get()) + "\"");
    }

    private static String write(Runnable method) {
        return attempt(() -> {
            method.run();
            return "\"accepted\"";
        });
    }

    private static String read(PlayerInventory inv, EntityEquipment eq, String mode) {
        boolean legacy = mode.equals("hands_legacy") || mode.equals("hands_old");
        return "{\"main\":" + item(inv::getItemInMainHand)
            + ",\"off\":" + item(inv::getItemInOffHand)
            + ",\"equipment_main\":" + item(eq::getItemInMainHand)
            + ",\"equipment_off\":" + item(eq::getItemInOffHand)
            + ",\"slot\":" + item(() -> inv.getItem(EquipmentSlot.HAND))
            + ",\"off_slot\":" + item(() -> inv.getItem(EquipmentSlot.OFF_HAND))
            + ",\"equipment_slot\":" + item(() -> eq.getItem(EquipmentSlot.HAND))
            + ",\"equipment_off_slot\":" + item(() -> eq.getItem(EquipmentSlot.OFF_HAND))
            + (legacy ? ",\"legacy\":" + item(inv::getItemInHand) + ",\"old\":" + item(eq::getItemInHand) : "")
            + "}";
    }

    private static String writeBoth(Runnable main, Runnable off) {
        return "[" + write(main) + "," + write(off) + "]";
    }

    private static String change(PlayerInventory inv, EntityEquipment eq, String mode) {
        if (mode.equals("hands_watch")) return "[]";
        var main = ItemStack.of(Material.STICK, 5);
        var off = ItemStack.of(Material.STICK, 7);
        boolean silent = mode.equals("hands_quiet") || mode.equals("hands_silent");
        return switch (mode) {
            case "hands_inventory" -> writeBoth(() -> inv.setItemInMainHand(main), () -> inv.setItemInOffHand(off));
            case "hands_equipment" -> writeBoth(() -> eq.setItemInMainHand(main), () -> eq.setItemInOffHand(off));
            case "hands_quiet", "hands_audible" ->
                writeBoth(() -> eq.setItemInMainHand(main, silent), () -> eq.setItemInOffHand(off, silent));
            case "hands_slots" ->
                writeBoth(() -> eq.setItem(EquipmentSlot.HAND, main), () -> eq.setItem(EquipmentSlot.OFF_HAND, off));
            case "hands_silent", "hands_normal" -> writeBoth(() -> eq.setItem(EquipmentSlot.HAND, main, silent),
                () -> eq.setItem(EquipmentSlot.OFF_HAND, off, silent));
            case "hands_legacy" -> "[" + write(() -> inv.setItemInHand(main)) + "]";
            case "hands_old" -> "[" + write(() -> eq.setItemInHand(main)) + "]";
            default -> throw new IllegalStateException("Unknown hands mode");
        };
    }

    static String observe(HumanEntity actor, PlayerInventory inv, String mode, boolean first) {
        var eq = actor.getEquipment();
        if (!first) return read(inv, eq, mode);
        return "{\"actions\":" + change(inv, eq, mode) + ",\"value\":" + read(inv, eq, mode) + "}";
    }
}
