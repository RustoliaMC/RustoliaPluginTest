package org.rustoliamc.plugintest;

import java.util.Map;
import java.util.Set;
import java.util.StringJoiner;
import java.util.TreeMap;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.atomic.AtomicBoolean;
import org.bukkit.Bukkit;
import org.bukkit.GameMode;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerItemHeldEvent;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.PlayerInventory;

/** Inspect every storage slot and the offhand before and after a single inventory operation. */
final class StorageProbe implements Listener {
    private static final Set<String> WRITES = Set.of("writes_single", "writes_forward", "writes_reverse",
        "writes_repeat", "writes_split", "writes_light", "writes_paced", "writes_empty");
    private static final Set<String> MODES = Set.of("storage_merge", "storage_full", "storage_remove",
        "storage_any", "storage_exact", "storage_material", "storage_slot", "storage_clear", "storage_lookup",
        "storage_assign", "storage_limit", "storage_invalid", "storage_nullfirst", "storage_nullarray",
        "storage_contents", "storage_blank", "storage_one", "storage_equipment");
    private record Session(Player actor, String run, String mode, AtomicBoolean selected) {}
    private final RustoliaProbe plugin;
    private volatile Session active;

    StorageProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode) || WRITES.contains(mode) || InventoryInfo.supports(mode)
            || ArmorProbe.supports(mode) || ExtraProbe.supports(mode) || HandEquipment.supports(mode)
            || DropChances.supports(mode) || PersonalView.supports(mode) || ViewWrite.supports(mode)
            || CursorProbe.supports(mode) || StackProbe.supports(mode) || StackQuantity.supports(mode);
    }

    void reset() {
        active = null;
    }

    private static ItemStack diamond(int n) {
        return ItemStack.of(Material.DIAMOND, n);
    }

    private static ItemStack stick(int n) {
        return ItemStack.of(Material.STICK, n);
    }

    private static void checkEmpty(Player actor) {
        var inv = actor.getInventory();
        if (inv.getHeldItemSlot() != 0) throw new IllegalStateException("Expected starting slot zero");
        for (int i = 0; i < 36; ++i) {
            if (inv.getItem(i) != null) throw new IllegalStateException("Expected empty storage");
        }
    }

    private CompletableFuture<Void> pause(Player actor) {
        var ready = new CompletableFuture<Void>();
        Runnable retired = () -> ready.completeExceptionally(new IllegalStateException("Player retired"));
        var wait = actor.getScheduler().runDelayed(plugin, task -> ready.complete(null), retired, 20L);
        if (wait == null) retired.run();
        return ready;
    }

    // Keep the addItem test independent of the write failures tested by writes.forward.
    CompletableFuture<Void> prepareFull(Player actor, String run) {
        CompletableFuture<Void> ready = CompletableFuture.completedFuture(null);
        for (int start = 0; start < 36; start += 9) {
            int first = start;
            if (first > 0) ready = ready.thenCompose(ignored -> pause(actor));
            ready = ready.thenCompose(ignored -> plugin.onPlayer(actor, () -> {
                if (!Bukkit.isOwnedByCurrentRegion(actor)) throw new IllegalStateException("Lost player region");
                if (first == 0) checkEmpty(actor);
                var inv = actor.getInventory();
                for (int i = first; i < first + 9; i++) inv.setItem(i, i == 1 ? diamond(61) : stick(64));
                if (first == 27) {
                    inv.setItemInOffHand(diamond(4));
                    active = new Session(actor, run, "storage_full", new AtomicBoolean());
                }
                return null;
            }));
        }
        return ready;
    }

    private static GameMode requiredMode(String mode) {
        if (mode.equals("personal_creative")) return GameMode.CREATIVE;
        if (PersonalView.supports(mode) || ViewWrite.supports(mode) || CursorProbe.supports(mode)
                || StackProbe.supports(mode) || StackQuantity.supports(mode)) {
            return GameMode.SURVIVAL;
        }
        return null;
    }

    private static void checkMode(Session s) {
        var expected = requiredMode(s.mode);
        if (expected != null && s.actor.getGameMode() != expected) {
            throw new IllegalStateException("Player game mode changed during inventory check");
        }
    }

    void prepare(Player actor, String run, String mode) {
        if (mode.equals("storage_full")) throw new IllegalStateException("Use prepareFull");
        checkEmpty(actor);
        var expected = requiredMode(mode);
        if (expected != null && actor.getGameMode() != expected) actor.setGameMode(expected);
        var inv = actor.getInventory();
        if (WRITES.contains(mode) || mode.equals("storage_blank") || mode.equals("storage_one")
                || mode.equals("info_iter_first") || ArmorProbe.supports(mode) || ExtraProbe.supports(mode)) {
            if (mode.equals("storage_one")) inv.setItem(1, stick(1));
            if (ExtraProbe.supports(mode)) ExtraProbe.prepare(inv, mode);
            active = new Session(actor, run, mode, new AtomicBoolean());
            return;
        }
        if (mode.equals("storage_merge")) {
            inv.setItem(1, diamond(61));
            inv.setItem(2, stick(62));
        } else {
            inv.setItem(1, diamond(3));
            inv.setItem(2, stick(2));
            inv.setItem(5, diamond(2));
            inv.setItem(8, diamond(3));
        }
        inv.setItemInOffHand(diamond(4));
        active = new Session(actor, run, mode, new AtomicBoolean());
    }

    static String item(ItemStack stack) {
        if (stack == null) return "null";
        if (stack.getType() == Material.AIR) return "air";
        if (stack.getType() == Material.STICK) return "stick x" + stack.getAmount();
        if (stack.getType() == Material.DIAMOND) return "diamond x" + stack.getAmount();
        return "other";
    }

    static String entries(Map<Integer, ? extends ItemStack> map) {
        var result = new StringJoiner(",", "{", "}");
        new TreeMap<>(map).forEach((slot, stack) -> result.add("\"" + slot + "\":\"" + item(stack) + "\""));
        return result.toString();
    }

    private static String state(PlayerInventory inv) {
        var contents = new TreeMap<Integer, ItemStack>();
        for (int i = 0; i < 36; ++i) {
            var stack = inv.getItem(i);
            if (stack != null) contents.put(i, stack);
        }
        return "{\"storage\":" + entries(contents) + ",\"off\":\"" + item(inv.getItemInOffHand()) + "\"}";
    }

    private static String query(PlayerInventory inv) {
        return "{\"first\":" + inv.first(Material.DIAMOND) + ",\"first_exact\":" + inv.first(diamond(2))
            + ",\"empty\":" + inv.firstEmpty() + ",\"missing\":" + inv.first(diamond(7))
            + ",\"all\":" + entries(inv.all(Material.DIAMOND)) + ",\"exact\":" + entries(inv.all(diamond(3)))
            + ",\"eight\":" + inv.contains(Material.DIAMOND, 8) + ",\"nine\":" + inv.contains(Material.DIAMOND, 9)
            + ",\"pair\":" + inv.contains(diamond(3), 2) + ",\"triple\":" + inv.contains(diamond(3), 3)
            + ",\"total\":" + inv.containsAtLeast(diamond(3), 8)
            + ",\"short\":" + inv.containsAtLeast(diamond(3), 9) + "}";
    }

    private static String apply(Player actor, PlayerInventory inv, String mode) {
        try {
            return switch (mode) {
                case "storage_merge", "storage_full" -> entries(inv.addItem(diamond(5), stick(2)));
                case "storage_remove" -> entries(inv.removeItem(diamond(10), stick(1)));
                case "storage_any" -> entries(inv.removeItemAnySlot(diamond(10), stick(1)));
                case "storage_lookup" -> query(inv);
                case "storage_assign" -> {
                    inv.setStorageContents(new ItemStack[] {null, stick(5), diamond(1)});
                    yield "\"void\"";
                }
                case "storage_limit" -> {
                    var items = new ItemStack[37];
                    items[1] = stick(5);
                    items[36] = diamond(1);
                    inv.setStorageContents(items);
                    yield "\"void\"";
                }
                case "storage_invalid" -> entries(inv.addItem(stick(2), null));
                case "storage_nullfirst" -> entries(inv.addItem(null, stick(2)));
                case "storage_nullarray" -> entries(inv.addItem((ItemStack[]) null));
                case "storage_contents" -> {
                    var items = inv.getStorageContents();
                    var occupied = new TreeMap<Integer, ItemStack>();
                    for (int i = 0; i < items.length; i++) {
                        if (items[i] != null) occupied.put(i, items[i]);
                    }
                    yield "{\"length\":" + items.length + ",\"occupied\":" + entries(occupied) + "}";
                }
                case "storage_exact" -> { inv.remove(diamond(3)); yield "\"void\""; }
                case "storage_material" -> { inv.remove(Material.DIAMOND); yield "\"void\""; }
                case "storage_slot" -> { inv.clear(1); yield "\"void\""; }
                case "storage_clear", "storage_blank", "storage_one" -> { inv.clear(); yield "\"void\""; }
                case "storage_equipment" -> { actor.getEquipment().clear(); yield "\"void\""; }
                default -> throw new IllegalStateException("Unknown inventory operation");
            };
        } catch (UnsupportedOperationException unsupported) {
            return "\"unsupported\"";
        } catch (IllegalArgumentException invalid) {
            return "\"invalid\"";
        } catch (NullPointerException unexpectedNull) {
            if (!mode.equals("storage_invalid") && !mode.equals("storage_nullfirst")
                    && !mode.equals("storage_nullarray")) throw unexpectedNull;
            return "\"null_pointer\"";
        } catch (IndexOutOfBoundsException bounds) {
            if (!mode.equals("storage_limit")) throw bounds;
            return "\"bounds\"";
        }
    }

    // Stop at the first rejection. Keep exact progress and slot contents in private per-run logs.
    private CompletableFuture<Boolean> write(Session s, int start, String original) {
        int count = s.mode.equals("writes_single") ? 1 : 36;
        boolean paced = s.mode.equals("writes_paced");
        int end = s.mode.equals("writes_split") || paced ? start + 9 : count;
        return plugin.onPlayer(s.actor, () -> {
            var inv = s.actor.getInventory();
            if (!Bukkit.isOwnedByCurrentRegion(s.actor) || inv.getHeldItemSlot() != 1) {
                throw new IllegalStateException("Lost player region or selection");
            }
            String before = start == 0 ? state(inv) : original;
            int i = start;
            String result = "complete";
            for (; i < end; ++i) {
                int slot = switch (s.mode) {
                    case "writes_single" -> 17;
                    case "writes_reverse" -> 35 - i;
                    case "writes_repeat", "writes_empty" -> 1;
                    default -> i;
                };
                var stack = switch (s.mode) {
                    case "writes_empty" -> null;
                    case "writes_repeat" -> stick(i + 1);
                    case "writes_light" -> stick(1);
                    default -> slot == 1 ? diamond(61) : stick(64);
                };
                try {
                    inv.setItem(slot, stack);
                } catch (IllegalArgumentException rejected) {
                    result = "invalid";
                    break;
                } catch (UnsupportedOperationException unsupported) {
                    result = "unsupported";
                    break;
                } catch (IndexOutOfBoundsException bounds) {
                    result = "bounds";
                    break;
                }
            }
            if (i == end && end < count) return before;
            plugin.emit("\"type\":\"storage_action\",\"run\":\"%s\",\"before\":%s,\"result\":"
                + "{\"completed\":%d,\"status\":\"%s\"},\"after\":%s", s.run, before, i, result, state(inv));
            return (String) null;
        }).thenCompose(next -> {
            if (next == null) return CompletableFuture.completedFuture(true);
            if (!paced) return write(s, end, next);
            return pause(s.actor).thenCompose(ignored -> write(s, end, next));
        });
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void select(PlayerItemHeldEvent event) {
        var s = active;
        if (s == null || !s.actor.getUniqueId().equals(event.getPlayer().getUniqueId())) return;
        if (event.isCancelled() || event.getPreviousSlot() != 0 || event.getNewSlot() != 1
                || !s.selected.compareAndSet(false, true)) {
            plugin.failed(s.run, new IllegalStateException("Unexpected inventory input"));
            return;
        }
        if (WRITES.contains(s.mode)) {
            plugin.onPlayer(s.actor, () -> Bukkit.isOwnedByCurrentRegion(s.actor)).thenCompose(owned -> {
                if (!owned) throw new IllegalStateException("Task outside player region");
                return write(s, 0, null);
            }).whenComplete((ignored, failure) -> {
                if (failure != null) plugin.failed(s.run, failure);
            });
            return;
        }
        plugin.onPlayer(s.actor, () -> Bukkit.isOwnedByCurrentRegion(s.actor)).thenCompose(owned ->
            plugin.onPlayer(s.actor, () -> {
                var inv = s.actor.getInventory();
                if (!owned || !Bukkit.isOwnedByCurrentRegion(s.actor) || inv.getHeldItemSlot() != 1) {
                    throw new IllegalStateException("Unexpected player region or selection");
                }
                checkMode(s);
                String before = state(inv);
                String result;
                if (ArmorProbe.supports(s.mode)) result = ArmorProbe.observe(s.actor, inv, s.mode, true);
                else if (ExtraProbe.supports(s.mode)) result = ExtraProbe.sample(s.actor, inv, s.mode, true);
                else if (HandEquipment.supports(s.mode)) result = HandEquipment.observe(s.actor, inv, s.mode, true);
                else if (DropChances.supports(s.mode)) result = DropChances.observe(s.actor, s.mode, true);
                else if (PersonalView.supports(s.mode)) result = PersonalView.read(s.actor, inv, s.mode);
                else if (ViewWrite.supports(s.mode)) result = ViewWrite.apply(s.actor, s.mode);
                else if (CursorProbe.supports(s.mode)) result = CursorProbe.apply(s.actor, s.mode);
                else if (StackProbe.supports(s.mode)) result = StackProbe.create(s.mode);
                else if (StackQuantity.supports(s.mode)) result = StackQuantity.apply(s.mode);
                else if (InventoryInfo.supports(s.mode)) result = InventoryInfo.observe(s.actor, inv, s.mode, true);
                else result = apply(s.actor, inv, s.mode);
                plugin.emit("\"type\":\"storage_action\",\"run\":\"%s\",\"before\":%s,\"result\":%s,\"after\":%s",
                    s.run, before, result, state(inv));
                return true;
            })
        ).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(s.run, failure);
        });
    }

    void inspect(String run) {
        var s = active;
        if (s == null || !s.run.equals(run) || !s.selected.get()) throw new IllegalStateException("No inventory action");
        plugin.onPlayer(s.actor, () -> {
            var inv = s.actor.getInventory();
            if (!Bukkit.isOwnedByCurrentRegion(s.actor) || inv.getHeldItemSlot() != 1) {
                throw new IllegalStateException("Lost player region or selection");
            }
            checkMode(s);
            String extra = "";
            if (ArmorProbe.supports(s.mode)) extra = ",\"readback\":" + ArmorProbe.observe(s.actor, inv, s.mode, false);
            if (ExtraProbe.supports(s.mode)) extra = ",\"readback\":" + ExtraProbe.sample(s.actor, inv, s.mode, false);
            if (HandEquipment.supports(s.mode)) extra = ",\"readback\":" + HandEquipment.observe(s.actor, inv, s.mode, false);
            if (DropChances.supports(s.mode)) extra = ",\"readback\":" + DropChances.observe(s.actor, s.mode, false);
            if (PersonalView.supports(s.mode)) extra = ",\"readback\":" + PersonalView.read(s.actor, inv, s.mode);
            if (CursorProbe.supports(s.mode)) extra = ",\"readback\":" + CursorProbe.read(s.actor);
            if (InventoryInfo.supports(s.mode)) extra = ",\"readback\":" + InventoryInfo.observe(s.actor, inv, s.mode, false);
            plugin.emit("\"type\":\"storage_inspected\",\"run\":\"%s\",\"state\":%s%s", run, state(inv), extra);
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
