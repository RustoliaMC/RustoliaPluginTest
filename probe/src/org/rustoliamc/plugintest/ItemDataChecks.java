package org.rustoliamc.plugintest;

import io.papermc.paper.persistence.PersistentDataContainerView;
import java.io.IOException;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.stream.Collectors;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.inventory.ItemStack;
import org.bukkit.persistence.PersistentDataType;

/** A tagged inventory item crosses the plugin boundary twice during a real hand swap. */
final class ItemDataChecks {
    private final NamespacedKey count;
    private final NamespacedKey missing;
    private final Map<String, Boolean> checks = new TreeMap<>();

    ItemDataChecks(RustoliaProbe plugin) {
        count = new NamespacedKey(plugin, "count");
        missing = new NamespacedKey(plugin, "other");
    }

    private boolean hasCount(ItemStack item, int value) {
        return Integer.valueOf(value).equals(item.getPersistentDataContainer().get(count, PersistentDataType.INTEGER));
    }

    ItemStack create() {
        ItemStack original = ItemStack.of(Material.STICK, 3);
        var detached = original.getItemMeta();
        var pdc = detached.getPersistentDataContainer();
        checks.put("initial_empty", pdc.isEmpty() && pdc.getSize() == 0);
        pdc.set(count, PersistentDataType.INTEGER, 7);
        checks.put("detached_meta", original.getPersistentDataContainer().isEmpty());
        checks.put("set_meta", original.setItemMeta(detached));
        pdc.set(count, PersistentDataType.INTEGER, 9);
        checks.put("meta_independent", hasCount(original, 7));
        var data = original.getPersistentDataContainer();
        checks.put("typed", data.has(count) && data.has(count, PersistentDataType.INTEGER)
                && !data.has(count, PersistentDataType.STRING));
        checks.put("keys", data.getSize() == 1 && data.getKeys().equals(Set.of(count)));
        checks.put("absent", data.get(missing, PersistentDataType.STRING) == null
                && "fallback".equals(data.getOrDefault(missing, PersistentDataType.STRING, "fallback")));
        try {
            data.get(count, PersistentDataType.STRING);
            checks.put("wrong_type_rejected", false);
        } catch (IllegalArgumentException expected) {
            checks.put("wrong_type_rejected", true);
        }
        var copy = data.getAdapterContext().newPersistentDataContainer();
        copy.set(count, PersistentDataType.INTEGER, 99);
        data.copyTo(copy, false);
        checks.put("copy_preserve", Integer.valueOf(99).equals(copy.get(count, PersistentDataType.INTEGER)));
        data.copyTo(copy, true);
        checks.put("copy_replace", Integer.valueOf(7).equals(copy.get(count, PersistentDataType.INTEGER)));
        copy.remove(count);
        checks.put("removed", copy.isEmpty() && data.has(count));
        try {
            byte[] bytes = data.serializeToBytes();
            copy.set(missing, PersistentDataType.STRING, "preserve");
            copy.readFromBytes(bytes, false);
            checks.put("merge", copy.has(missing) && hasValue(copy));
            copy.readFromBytes(bytes);
            checks.put("clear", !copy.has(missing) && hasValue(copy));
        } catch (IOException failure) {
            throw new IllegalStateException("Cannot round-trip the item tags", failure);
        }
        ItemStack clone = original.clone();
        clone.setAmount(1);
        checks.put("amount_independent", clone.getAmount() == 1 && original.getAmount() == 3
                && clone.isSimilar(original) && !clone.equals(original));
        checks.put("edited", clone.editPersistentDataContainer(c -> c.set(count, PersistentDataType.INTEGER, 21)));
        checks.put("clone_isolated", hasCount(clone, 21) && hasCount(original, 7) && !clone.isSimilar(original));
        ItemStack decoded = ItemStack.deserializeBytes(original.serializeAsBytes());
        checks.put("stack_roundtrip", decoded.equals(original) && hasCount(decoded, 7));
        return original;
    }

    private boolean hasValue(PersistentDataContainerView container) {
        return Integer.valueOf(7).equals(container.get(count, PersistentDataType.INTEGER));
    }

    void inspect(String key, ItemStack item) {
        checks.put(key, item != null && item.getType() == Material.STICK && item.getAmount() == 3 && hasCount(item, 7));
    }

    String observations() {
        return checks.entrySet().stream()
            .map(entry -> "\"" + entry.getKey() + "\":" + entry.getValue())
            .collect(Collectors.joining(",", "{", "}"));
    }
}
