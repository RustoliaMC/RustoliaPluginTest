package org.rustoliamc.plugintest;

import java.util.ListIterator;
import java.util.Set;
import java.util.TreeMap;
import java.util.function.Supplier;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.InventoryHolder;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.PlayerInventory;

/** Player inventory metadata and traversal, observed before and after a client round trip. */
final class InventoryInfo {
    private static final Set<String> ITERATE = Set.of("info_edit", "info_iter_first", "info_iter_back",
        "info_iter_start", "info_iter_add", "info_iter_remove");
    private static final Set<String> REPLACE = Set.of("info_replace_empty", "info_replace_short",
        "info_replace_full", "info_replace_over", "info_replace_storage", "info_replace_trim");
    private static final Set<String> MODES = Set.of("info_owners", "info_viewers", "info_location", "info_limit",
        "info_lower", "info_negative", "info_zero", "info_previous", "info_contents", "info_iterator",
        "info_offset", "info_reverse", "info_roundtrip", "info_iterable");

    static boolean supports(String mode) {
        return MODES.contains(mode) || REPLACE.contains(mode) || ITERATE.contains(mode);
    }

    private static String attempt(Supplier<String> call) {
        try {
            return call.get();
        } catch (UnsupportedOperationException unsupported) {
            return "\"unsupported\"";
        } catch (IllegalArgumentException argument) {
            return "\"invalid\"";
        } catch (IndexOutOfBoundsException bounds) {
            return "\"bounds\"";
        } catch (IllegalStateException illegal) {
            return "\"illegal_state\"";
        } catch (java.util.NoSuchElementException exhausted) {
            return "\"exhausted\"";
        }
    }

    private static String holder(Player player, Supplier<InventoryHolder> get) {
        return attempt(() -> {
            var owner = get.get();
            return owner == player ? "\"actor\"" : owner == null ? "\"null\"" : "\"other\"";
        });
    }

    private static String owners(Player actor, PlayerInventory inventory) {
        Inventory base = inventory;
        return "{\"player\":" + holder(actor, inventory::getHolder)
            + ",\"base\":" + holder(actor, base::getHolder)
            + ",\"snapshot\":" + holder(actor, () -> base.getHolder(true))
            + ",\"live\":" + holder(actor, () -> base.getHolder(false)) + "}";
    }

    private static String fromHolder(Inventory original, InventoryHolder holder) {
        if (holder == null) return "\"no_holder\"";
        var found = holder.getInventory();
        return original == found ? "\"same\"" : found == null ? "\"null\"" : "\"other\"";
    }

    private static String roundTrip(Player actor, PlayerInventory inventory) {
        Inventory base = inventory;
        return "{\"actor\":" + attempt(() -> fromHolder(inventory, actor))
            + ",\"player\":" + attempt(() -> fromHolder(inventory, inventory.getHolder()))
            + ",\"base\":" + attempt(() -> fromHolder(inventory, base.getHolder())) + "}";
    }

    private static String iterable(InventoryHolder holder) {
        Iterable<ItemStack> items = holder.getInventory();
        if (items == null) return "\"null\"";
        var occupied = new TreeMap<Integer, ItemStack>();
        int slot = 0;
        for (var stack : items) {
            if (slot >= 64) return "\"overflow\"";
            if (stack != null) occupied.put(slot, stack);
            ++slot;
        }
        return "{\"length\":" + slot + ",\"occupied\":" + StorageProbe.entries(occupied) + "}";
    }

    private static String contents(PlayerInventory inventory) {
        var stacks = inventory.getContents();
        if (stacks == null) return "\"null\"";
        var occupied = new TreeMap<Integer, ItemStack>();
        for (int slot = 0; slot < stacks.length; slot++) {
            if (stacks[slot] != null) occupied.put(slot, stacks[slot]);
        }
        return "{\"length\":" + stacks.length + ",\"occupied\":" + StorageProbe.entries(occupied) + "}";
    }

    private static String traverse(ListIterator<ItemStack> items, int start, boolean reverse) {
        if (items == null) return "\"null\"";
        var occupied = new TreeMap<Integer, ItemStack>();
        int cursor = start;
        boolean indices = true;
        int visited = 0;
        while (reverse ? items.hasPrevious() : items.hasNext()) {
            if (visited >= 64) return "\"overflow\"";
            indices &= items.nextIndex() == cursor && items.previousIndex() == cursor - 1;
            int slot = reverse ? --cursor : cursor++;
            var stack = reverse ? items.previous() : items.next();
            if (stack != null) occupied.put(slot, stack);
            ++visited;
        }
        indices &= items.nextIndex() == cursor && items.previousIndex() == cursor - 1;
        return "{\"visited\":" + visited + ",\"indices\":" + indices
            + ",\"occupied\":" + StorageProbe.entries(occupied) + "}";
    }

    private static String read(Player player, PlayerInventory inventory, String mode) {
        return attempt(() -> switch (mode) {
            case "info_owners" -> owners(player, inventory);
            case "info_roundtrip" -> roundTrip(player, inventory);
            case "info_iterable" -> iterable(player);
            case "info_viewers" -> {
                var viewers = inventory.getViewers();
                if (viewers == null) yield "\"null\"";
                yield "{\"count\":" + viewers.size() + ",\"actor\":" + viewers.contains(player) + "}";
            }
            case "info_location" -> {
                var loc = inventory.getLocation();
                yield loc == null ? "\"null\"" : loc.equals(player.getLocation()) ? "\"actor\"" : "\"other\"";
            }
            case "info_limit", "info_lower", "info_negative", "info_zero", "info_previous" ->
                Integer.toString(inventory.getMaxStackSize());
            case "info_contents" -> "{\"size\":" + attempt(() -> Integer.toString(inventory.getSize()))
                + ",\"contents\":" + attempt(() -> contents(inventory)) + "}";
            case "info_iterator" -> traverse(inventory.iterator(), 0, false);
            case "info_reverse" -> traverse(inventory.iterator(-1), 43, true);
            case "info_offset", "info_edit" -> traverse(inventory.iterator(1), 1, false);
            default -> throw new IllegalArgumentException("Unexpected inventory mode");
        });
    }

    private static String change(PlayerInventory inv, String mode) {
        boolean first = mode.equals("info_iter_first"), back = mode.equals("info_iter_back");
        var it = first ? inv.iterator() : inv.iterator(back ? 2 : 1);
        if (!mode.equals("info_iter_start")) {
            var before = back ? it.previous() : it.next();
            if (first ? before != null : !"diamond x3".equals(StorageProbe.item(before))) {
                throw new IllegalStateException("Iterator returned unexpected slot contents");
            }
        }
        var stack = ItemStack.of(Material.STICK, first ? 1 : 5);
        return attempt(() -> {
            switch (mode) {
                case "info_iter_add" -> it.add(stack);
                case "info_iter_remove" -> it.remove();
                default -> it.set(stack);
            }
            return "\"accepted\"";
        });
    }

    private static String replace(PlayerInventory inv, String mode) {
        switch (mode) {
            case "info_replace_empty" -> inv.setContents(new ItemStack[0]);
            case "info_replace_short" -> inv.setContents(new ItemStack[] {
                null, ItemStack.of(Material.STICK, 5), ItemStack.of(Material.DIAMOND, 1)
            });
            case "info_replace_full", "info_replace_over" -> {
                var items = new ItemStack[mode.equals("info_replace_full") ? 43 : 44];
                items[1] = ItemStack.of(Material.STICK, 5);
                items[35] = ItemStack.of(Material.DIAMOND, 1);
                items[40] = ItemStack.of(Material.STICK, 7);
                if (items.length == 44) items[43] = ItemStack.of(Material.DIAMOND, 2);
                inv.setContents(items);
            }
            case "info_replace_storage" -> {
                var items = new ItemStack[36];
                for (int i = 0; i < 36; i++) {
                    items[i] = i == 1 ? ItemStack.of(Material.DIAMOND, 61) : ItemStack.of(Material.STICK, 64);
                }
                inv.setStorageContents(items);
            }
            case "info_replace_trim" -> inv.setStorageContents(new ItemStack[0]);
            default -> throw new IllegalStateException("Unknown replacement");
        }
        return "\"accepted\"";
    }

    static String observe(Player actor, PlayerInventory inv, String mode, boolean first) {
        if (!supports(mode)) throw new IllegalStateException("Unexpected inventory mode");
        String action = "\"read\"";
        if (first && REPLACE.contains(mode)) action = attempt(() -> replace(inv, mode));
        if (first && ITERATE.contains(mode)) action = change(inv, mode);
        if (first && mode.equals("info_previous")) {
            inv.setMaxStackSize(16);
            if (inv.getMaxStackSize() != 16) throw new IllegalStateException("Invalid initial stack size");
        }
        if (first && (mode.equals("info_lower") || mode.equals("info_negative") || mode.equals("info_zero")
                || mode.equals("info_previous"))) {
            action = attempt(() -> {
                int limit = switch (mode) {
                    case "info_lower" -> 16;
                    case "info_zero" -> 0;
                    case "info_previous" -> -2;
                    default -> -1;
                };
                inv.setMaxStackSize(limit);
                return "\"accepted\"";
            });
        }
        String query = REPLACE.contains(mode) ? "info_contents" : mode.startsWith("info_iter_") ? "info_iterator" : mode;
        return "{\"action\":" + action + ",\"value\":" + read(actor, inv, query) + "}";
    }
}
