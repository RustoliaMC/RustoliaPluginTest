package org.rustoliamc.plugintest;

import java.util.Set;
import java.util.StringJoiner;
import java.util.function.Supplier;
import org.bukkit.entity.HumanEntity;
import org.bukkit.inventory.EntityEquipment;
import org.bukkit.inventory.EquipmentSlot;

/** Non-mob players have fixed drop chances. Check each method on the player scheduler. */
@SuppressWarnings("deprecation")
final class DropChances {
    private static final Set<String> MODES = Set.of("chance_named", "chance_slots", "chance_legacy",
        "chance_setnamed", "chance_setslots", "chance_setlegacy");
    private static final EquipmentSlot[] SLOTS = {EquipmentSlot.HAND, EquipmentSlot.OFF_HAND,
        EquipmentSlot.FEET, EquipmentSlot.LEGS, EquipmentSlot.CHEST, EquipmentSlot.HEAD,
        EquipmentSlot.BODY, EquipmentSlot.SADDLE};
    private static final float CHANCE = 0.25f;

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    private static String attempt(Supplier<String> operation) {
        try {
            return operation.get();
        } catch (UnsupportedOperationException e) {
            return "\"unsupported\"";
        } catch (IllegalArgumentException e) {
            return "\"invalid\"";
        } catch (AbstractMethodError | NoSuchMethodError e) {
            return "\"missing\"";
        }
    }

    private static String read(Supplier<Float> getter) {
        return attempt(() -> {
            float value = getter.get();
            return Float.isFinite(value) ? Float.toString(value) : "\"nonfinite\"";
        });
    }

    private static String write(Runnable setter) {
        return attempt(() -> {
            setter.run();
            return "\"accepted\"";
        });
    }

    private static String chances(EntityEquipment eq, String mode) {
        var values = new StringJoiner(",", "[", "]");
        if (mode.endsWith("slots")) {
            for (var slot : SLOTS) values.add(read(() -> eq.getDropChance(slot)));
        } else if (mode.endsWith("legacy")) {
            values.add(read(eq::getItemInHandDropChance));
        } else {
            values.add(read(eq::getItemInMainHandDropChance)).add(read(eq::getItemInOffHandDropChance));
            values.add(read(eq::getBootsDropChance)).add(read(eq::getLeggingsDropChance));
            values.add(read(eq::getChestplateDropChance)).add(read(eq::getHelmetDropChance));
        }
        return values.toString();
    }

    private static String change(EntityEquipment eq, String mode) {
        var actions = new StringJoiner(",", "[", "]");
        switch (mode) {
            case "chance_setslots" -> {
                for (var slot : SLOTS) actions.add(write(() -> eq.setDropChance(slot, CHANCE)));
            }
            case "chance_setlegacy" -> actions.add(write(() -> eq.setItemInHandDropChance(CHANCE)));
            case "chance_setnamed" -> {
                actions.add(write(() -> eq.setItemInMainHandDropChance(CHANCE)));
                actions.add(write(() -> eq.setItemInOffHandDropChance(CHANCE)));
                actions.add(write(() -> eq.setBootsDropChance(CHANCE)));
                actions.add(write(() -> eq.setLeggingsDropChance(CHANCE)));
                actions.add(write(() -> eq.setChestplateDropChance(CHANCE)));
                actions.add(write(() -> eq.setHelmetDropChance(CHANCE)));
            }
        }
        return actions.toString();
    }

    static String observe(HumanEntity actor, String mode, boolean first) {
        var eq = actor.getEquipment();
        if (!first) return chances(eq, mode);
        return "{\"before\":" + chances(eq, mode) + ",\"actions\":" + change(eq, mode)
            + ",\"after\":" + chances(eq, mode) + "}";
    }
}
