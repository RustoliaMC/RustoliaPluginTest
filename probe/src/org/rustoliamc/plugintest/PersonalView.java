package org.rustoliamc.plugintest;

import java.util.Set;
import java.util.StringJoiner;
import java.util.function.Supplier;
import org.bukkit.entity.HumanEntity;
import org.bukkit.event.inventory.InventoryType;
import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.InventoryView;
import org.bukkit.inventory.PlayerInventory;

/** The survival player's own crafting menu. View indices differ from player storage indices. */
final class PersonalView {
    private static final Set<String> MODES = Set.of("personal_identity", "personal_sizes", "personal_menu",
        "personal_inventory", "personal_convert", "personal_types", "personal_occupied", "personal_empty",
        "personal_titles", "personal_component", "personal_defaults", "personal_creative");
    private static final Set<Integer> OCCUPIED = Set.of(37, 38, 41, 44, 45);

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    private static String quoted(String value) {
        return "\"" + value + "\"";
    }

    private static String attempt(Supplier<String> call) {
        try {
            return call.get();
        } catch (UnsupportedOperationException e) {
            return quoted("unsupported");
        } catch (IllegalArgumentException e) {
            return quoted("invalid");
        } catch (IndexOutOfBoundsException e) {
            return quoted("bounds");
        } catch (AbstractMethodError | NoSuchMethodError e) {
            return quoted("missing");
        }
    }

    private static String identity(Object value, Object expected) {
        return quoted(value == null ? "null" : value == expected ? "same" : "other");
    }

    private static String size(Inventory inventory) {
        return inventory == null ? quoted("null") : Integer.toString(inventory.getSize());
    }

    private static String location(InventoryView view, int raw) {
        var inventory = view.getInventory(raw);
        if (inventory == null) return quoted("null");
        if (inventory == view.getTopInventory()) return quoted("top");
        return quoted(inventory == view.getBottomInventory() ? "bottom" : "other");
    }

    private static String type(InventoryView view, int raw) {
        var type = view.getSlotType(raw);
        if (type == null) return quoted("null");
        return quoted(switch (type.name()) {
            case "ARMOR", "CONTAINER", "CRAFTING", "FUEL", "OUTSIDE", "QUICKBAR", "RESULT" -> type.name();
            default -> "other";
        });
    }

    private static String slot(InventoryView view, int raw, String mode) {
        return attempt(() -> switch (mode) {
            case "personal_inventory" -> location(view, raw);
            case "personal_convert" -> Integer.toString(view.convertSlot(raw));
            case "personal_types" -> type(view, raw);
            case "personal_occupied", "personal_empty" -> quoted(StorageProbe.item(view.getItem(raw)));
            default -> throw new IllegalStateException("Unknown slot operation");
        });
    }

    private static String slots(InventoryView view, String mode) {
        var result = new StringJoiner(",", "{", "}");
        for (int raw = 0; raw <= 45; ++raw) {
            if (mode.equals("personal_occupied") && !OCCUPIED.contains(raw)) continue;
            if (mode.equals("personal_empty") && OCCUPIED.contains(raw)) continue;
            result.add(quoted(Integer.toString(raw)) + ":" + slot(view, raw, mode));
        }
        if (mode.equals("personal_inventory") || mode.equals("personal_types")) {
            result.add("\"outside\":" + slot(view, InventoryView.OUTSIDE, mode));
        }
        return result.toString();
    }

    private static String label(String value) {
        if (value == null) return quoted("null");
        return quoted(switch (value) {
            case "Crafting", "Inventory", "container.crafting", "container.inventory" -> value;
            case "" -> "empty";
            default -> "other";
        });
    }

    @SuppressWarnings("deprecation")
    private static String titles(InventoryView view) {
        return "{\"current\":" + attempt(() -> label(view.getTitle()))
            + ",\"original\":" + attempt(() -> label(view.getOriginalTitle())) + "}";
    }

    @SuppressWarnings("deprecation")
    private static String defaults() {
        var type = InventoryType.CRAFTING;
        return "{\"size\":" + attempt(() -> Integer.toString(type.getDefaultSize()))
            + ",\"creatable\":" + attempt(() -> Boolean.toString(type.isCreatable()))
            + ",\"menu\":" + attempt(() -> quoted(type.getMenuType() == null ? "null" : "present"))
            + ",\"legacy\":" + attempt(() -> label(type.getDefaultTitle()))
            + ",\"component\":" + attempt(() -> quoted(ViewTitle.describe(type.defaultTitle()))) + "}";
    }

    static String read(HumanEntity actor, PlayerInventory inventory, String mode) {
        return attempt(() -> {
            var view = actor.getOpenInventory();
            if (view == null) return quoted("null");
            return switch (mode) {
                case "personal_identity" -> "{\"player\":" + attempt(() -> identity(view.getPlayer(), actor))
                    + ",\"type\":" + attempt(() -> identity(view.getType(), InventoryType.CRAFTING))
                    + ",\"bottom\":" + attempt(() -> identity(view.getBottomInventory(), inventory))
                    + ",\"top\":" + attempt(() -> quoted(view.getTopInventory() == null ? "null" : "present")) + "}";
                case "personal_sizes" -> "{\"top\":" + attempt(() -> size(view.getTopInventory()))
                    + ",\"bottom\":" + attempt(() -> size(view.getBottomInventory()))
                    + ",\"count\":" + attempt(() -> Integer.toString(view.countSlots())) + "}";
                case "personal_menu" -> "{\"menu\":" + attempt(() ->
                    quoted(view.getMenuType() == null ? "null" : "present")) + "}";
                case "personal_creative" -> "{\"type\":" + attempt(() -> {
                    var type = view.getType();
                    if (type == null) return quoted("null");
                    if (type == InventoryType.CREATIVE) return quoted("creative");
                    return quoted(type == InventoryType.CRAFTING ? "crafting" : "other");
                }) + "}";
                case "personal_titles" -> titles(view);
                case "personal_component" -> "{\"component\":" + attempt(() ->
                    quoted(ViewTitle.describe(view.title()))) + "}";
                case "personal_defaults" -> defaults();
                default -> slots(view, mode);
            };
        });
    }
}
