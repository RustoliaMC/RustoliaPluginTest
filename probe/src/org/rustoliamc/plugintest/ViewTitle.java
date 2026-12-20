package org.rustoliamc.plugintest;

import net.kyori.adventure.text.Component;

/** Compare the whole component with known values without logging custom text or styles. */
final class ViewTitle {
    static String describe(Component title) {
        if (title == null) return "null";
        if (Component.empty().equals(title)) return "empty";
        if (Component.text("Crafting").equals(title)) return "text_crafting";
        if (Component.text("Inventory").equals(title)) return "text_inventory";
        if (Component.translatable("container.crafting").equals(title)) return "key_crafting";
        if (Component.translatable("container.inventory").equals(title)) return "key_inventory";
        return "other";
    }
}
