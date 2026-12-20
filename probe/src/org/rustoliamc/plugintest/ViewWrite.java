package org.rustoliamc.plugintest;

import java.util.Set;
import org.bukkit.Material;
import org.bukkit.entity.HumanEntity;
import org.bukkit.inventory.InventoryView;
import org.bukkit.inventory.ItemStack;

/** Check the setter separately from InventoryView reads. StorageProbe captures both indexed snapshots. */
final class ViewWrite {
    private static final Set<String> MODES = Set.of("viewwrite_selected", "viewwrite_inactive", "viewwrite_storage",
        "viewwrite_offhand", "viewwrite_clear", "viewwrite_empty", "viewwrite_open", "viewwrite_opendirect",
        "viewwrite_rename", "viewwrite_property", "viewwrite_direct");

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    @SuppressWarnings({"deprecation", "removal"})
    static String apply(HumanEntity actor, String mode) {
        var view = actor.getOpenInventory();
        if (view == null) throw new IllegalStateException("Expected a personal view");
        ItemStack sticks = ItemStack.of(Material.STICK, 5);
        try {
            switch (mode) {
                case "viewwrite_selected" -> view.setItem(37, sticks);
                case "viewwrite_inactive" -> view.setItem(44, sticks);
                case "viewwrite_storage" -> view.setItem(9, sticks);
                case "viewwrite_offhand" -> view.setItem(45, sticks);
                case "viewwrite_clear" -> view.setItem(37, null);
                case "viewwrite_empty" -> view.setItem(9, null);
                case "viewwrite_open" -> view.open();
                case "viewwrite_opendirect" -> actor.openInventory(view);
                case "viewwrite_rename" -> view.setTitle("New");
                case "viewwrite_property" -> {
                    return Boolean.toString(view.setProperty(InventoryView.Property.BURN_TIME, 17));
                }
                case "viewwrite_direct" -> {
                    return Boolean.toString(actor.setWindowProperty(InventoryView.Property.BURN_TIME, 17));
                }
                default -> throw new AssertionError("Unknown view operation");
            }
            return "\"accepted\"";
        } catch (IllegalArgumentException e) {
            return "\"invalid\"";
        } catch (UnsupportedOperationException e) {
            return "\"unsupported\"";
        } catch (IllegalStateException e) {
            return "\"state\"";
        } catch (IndexOutOfBoundsException e) {
            return "\"bounds\"";
        } catch (AbstractMethodError | NoSuchMethodError e) {
            return "\"missing\"";
        }
    }
}
