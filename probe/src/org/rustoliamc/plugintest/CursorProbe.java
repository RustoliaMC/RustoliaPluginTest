package org.rustoliamc.plugintest;

import java.util.Set;
import java.util.function.Supplier;
import org.bukkit.Material;
import org.bukkit.entity.HumanEntity;
import org.bukkit.inventory.ItemStack;

/** Distinguish writes through the personal view from client inventory clicks. */
final class CursorProbe {
    private static final Set<String> MODES = Set.of("cursor_read", "cursor_player", "cursor_view",
        "cursor_emptyplayer", "cursor_emptyview");

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    private static String attempt(Supplier<String> operation) {
        try {
            return "\"" + operation.get() + "\"";
        } catch (UnsupportedOperationException e) {
            return "\"unsupported\"";
        } catch (IllegalArgumentException e) {
            return "\"invalid\"";
        } catch (NullPointerException e) {
            return "\"null_pointer\"";
        } catch (IllegalStateException e) {
            return "\"state\"";
        } catch (AbstractMethodError | NoSuchMethodError e) {
            return "\"missing\"";
        }
    }

    static String read(HumanEntity actor) {
        var view = actor.getOpenInventory();
        if (view == null) throw new IllegalStateException("No personal view");
        return "{\"player\":" + attempt(() -> StorageProbe.item(actor.getItemOnCursor()))
            + ",\"view\":" + attempt(() -> StorageProbe.item(view.getCursor())) + "}";
    }

    static String apply(HumanEntity actor, String mode) {
        String before = read(actor);
        var view = actor.getOpenInventory();
        if (view == null) throw new IllegalStateException("No personal view");
        var stack = mode.startsWith("cursor_empty") ? null : ItemStack.of(Material.STICK, 5);
        String action = attempt(() -> {
            switch (mode) {
                case "cursor_read" -> { return "read"; }
                case "cursor_player", "cursor_emptyplayer" -> actor.setItemOnCursor(stack);
                case "cursor_view", "cursor_emptyview" -> view.setCursor(stack);
                default -> throw new AssertionError("Unexpected cursor mode");
            }
            return "accepted";
        });
        return "{\"before\":" + before + ",\"action\":" + action + ",\"after\":" + read(actor) + "}";
    }
}
