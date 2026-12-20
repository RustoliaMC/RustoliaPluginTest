package org.rustoliamc.plugintest;

import java.util.Locale;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Supplier;
import org.bukkit.Bukkit;
import org.bukkit.GameMode;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.block.Block;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.command.ConsoleCommandSender;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.BlockBreakEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.plugin.java.JavaPlugin;

/** Run only in disposable test worlds. The two clients, not this plugin, cause a break. */
public final class RustoliaProbe extends JavaPlugin implements Listener {
    private static final int Y = 201;
    private final AtomicBoolean preparing = new AtomicBoolean();
    private volatile Trial active;
    private volatile String writes;
    private final HeldSlotProbe slots = new HeldSlotProbe(this);
    private final SwapProbe swaps = new SwapProbe(this);
    private final PlaceProbe placements = new PlaceProbe(this);
    private final InteractProbe interactions = new InteractProbe(this);
    private final SneakProbe sneaks = new SneakProbe(this);
    private final StorageProbe storage = new StorageProbe(this);
    private final PermissionProbe permissions = new PermissionProbe(this);
    private final EmptyHandProbe emptyHands = new EmptyHandProbe(this);
    private final ScheduledSlotProbe scheduledSlots = new ScheduledSlotProbe(this);
    private final PotionProbe potions = new PotionProbe(this);
    private final VisibilityProbe visibility = new VisibilityProbe(this);
    private final MendingProbe mends = new MendingProbe(this);
    private final SprintProbe sprints = new SprintProbe(this);
    private final EnderChestProbe ender = new EnderChestProbe(this);
    private final ChestProbe chest = new ChestProbe(this);
    private final DisconnectProbe disconnect = new DisconnectProbe(this);
    private final DropProbe drops = new DropProbe(this);
    private final GameModeProbe modes = new GameModeProbe(this);
    private final CommandProbe commands = new CommandProbe(this);
    private final ClickProbe clicks = new ClickProbe(this);
    private final TeleportProbe teleports = new TeleportProbe(this);
    private final ExperienceProbe experience = new ExperienceProbe(this);

    private record Trial(String run, String mode, World world, int x, int z) {
        Block target() {
            return world.getBlockAt(x, Y, z);
        }

        Block support() {
            boolean pedestal = EnderChestProbe.supports(mode) || ChestProbe.supports(mode) || mode.equals("disconnect_chest");
            return pedestal ? target().getRelative(0, -1, 0) : target();
        }

        boolean ownsChunk() {
            return Bukkit.isOwnedByCurrentRegion(world, x >> 4, z >> 4);
        }

        boolean matches(Block block) {
            return block.getWorld().equals(world) && block.getX() == x
                && block.getY() == Y && block.getZ() == z;
        }
    }

    // Only enum names, validated identifiers, literals, booleans and integers enter the protocol.
    void emit(String format, Object... args) {
        getLogger().info("RPT {" + String.format(Locale.ROOT, format, args) + "}");
    }

    private void error(String run, String reason) {
        emit("\"type\":\"error\",\"run\":\"%s\",\"reason\":\"%s\"", run, reason);
    }

    void failed(String run, Throwable failure) {
        error(run, "probe-failure");
        getLogger().log(java.util.logging.Level.WARNING, "Probe failed for " + run, failure);
    }

    @Override
    public void onEnable() {
        var manager = getServer().getPluginManager();
        manager.registerEvents(this, this);
        manager.registerEvents(slots, this);
        manager.registerEvents(swaps, this);
        manager.registerEvents(placements, this);
        manager.registerEvents(interactions, this);
        manager.registerEvents(sneaks, this);
        manager.registerEvents(storage, this);
        manager.registerEvents(permissions, this);
        manager.registerEvents(emptyHands, this);
        manager.registerEvents(scheduledSlots, this);
        manager.registerEvents(potions, this);
        manager.registerEvents(visibility, this);
        manager.registerEvents(mends, this);
        manager.registerEvents(sprints, this);
        manager.registerEvents(ender, this);
        manager.registerEvents(chest, this);
        manager.registerEvents(disconnect, this);
        manager.registerEvents(drops, this);
        manager.registerEvents(modes, this);
        manager.registerEvents(commands, this);
        manager.registerEvents(clicks, this);
        manager.registerEvents(teleports, this);
        manager.registerEvents(experience, this);
        for (var priority : EventPriority.values()) {
            manager.registerEvent(BlockBreakEvent.class, this, priority,
                (listener, event) -> observe((BlockBreakEvent) event, priority.name()), this);
        }
        manager.registerEvent(BlockBreakEvent.class, this, EventPriority.HIGH,
            (listener, event) -> observe((BlockBreakEvent) event, "HIGH_IGNORE"), this, true);
        emit("\"type\":\"ready\"");
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void joined(PlayerJoinEvent event) {
        String name = event.getPlayer().getName();
        if (name.equals("Alice") || name.equals("Bob")) {
            emit("\"type\":\"join\",\"player\":\"%s\"", name);
        }
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        if (command.getName().equals("rptcheck")) return commands.execute(sender, command, label, args);
        if (!(sender instanceof ConsoleCommandSender)) return false;
        if (args.length < 2 || !args[1].matches("[a-zA-Z0-9_-]{1,64}")) return false;
        String run = args[1];
        try {
            if (args.length == 3 && args[0].equals("prepare")
                    && (args[2].equals("cancel") || args[2].equals("allow") || args[2].equals("restore")
                        || args[2].equals("height") || HeldSlotProbe.supports(args[2]) || SwapProbe.supports(args[2])
                        || PlaceProbe.supports(args[2]) || SneakProbe.supports(args[2])
                        || StorageProbe.supports(args[2])
                        || PermissionProbe.supports(args[2])
                        || EmptyHandProbe.supports(args[2])
                        || ScheduledSlotProbe.supports(args[2])
                        || PotionProbe.supports(args[2])
                        || VisibilityProbe.supports(args[2])
                        || MendingProbe.supports(args[2])
                        || SprintProbe.supports(args[2])
                        || InteractProbe.supports(args[2])
                        || EnderChestProbe.supports(args[2]) || ChestProbe.supports(args[2])
                        || DisconnectProbe.supports(args[2]) || DropProbe.supports(args[2])
                        || GameModeProbe.supports(args[2]) || CommandProbe.supports(args[2])
                        || ClickProbe.supports(args[2]) || TeleportProbe.supports(args[2])
                        || ExperienceProbe.supports(args[2]) || BlockWrites.supports(args[2]))) {
                prepare(run, args[2]);
            } else if (args.length == 3 && args[0].equals("view")) {
                Trial trial = active;
                if (trial == null || !run.equals(trial.run)) error(run, "not-prepared");
                else if (ChestProbe.supports(trial.mode)) chest.view(run, args[2]);
                else ender.view(run, args[2]);
            } else if (args.length == 2 && args[0].equals("inspect")) {
                Trial trial = active;
                if (trial == null || !run.equals(trial.run)) error(run, "not-prepared");
                else if (HeldSlotProbe.supports(trial.mode)) slots.inspect(run);
                else if (SwapProbe.supports(trial.mode)) swaps.inspect(run);
                else if (SneakProbe.supports(trial.mode)) sneaks.inspect(run);
                else if (StorageProbe.supports(trial.mode)) storage.inspect(run);
                else if (PermissionProbe.supports(trial.mode)) permissions.inspect(run);
                else if (EmptyHandProbe.supports(trial.mode)) emptyHands.inspect(run);
                else if (ScheduledSlotProbe.supports(trial.mode)) scheduledSlots.inspect(run);
                else if (PotionProbe.supports(trial.mode)) potions.inspect(run);
                else if (VisibilityProbe.supports(trial.mode)) visibility.inspect(run);
                else if (MendingProbe.supports(trial.mode)) mends.inspect(run);
                else if (SprintProbe.supports(trial.mode)) sprints.inspect(run);
                else if (EnderChestProbe.supports(trial.mode)) ender.inspect(run);
                else if (ChestProbe.supports(trial.mode)) chest.inspect(run);
                else if (DisconnectProbe.supports(trial.mode)) disconnect.inspect(run);
                else if (DropProbe.supports(trial.mode)) drops.inspect(run);
                else if (GameModeProbe.supports(trial.mode)) modes.inspect(run);
                else if (ClickProbe.supports(trial.mode)) clicks.inspect(run);
                else if (TeleportProbe.supports(trial.mode)) teleports.inspect(run);
                else if (ExperienceProbe.supports(trial.mode)) experience.inspect(run);
                else sample(trial, "inspected", 1);
            } else {
                return false;
            }
        } catch (RuntimeException | LinkageError e) {
            failed(run, e);
        }
        return true;
    }

    private void prepare(String run, String mode) {
        Player alice = Bukkit.getPlayerExact("Alice");
        Player bob = Bukkit.getPlayerExact("Bob");
        if (alice == null || bob == null) {
            error(run, "players-missing");
            return;
        }
        if (!preparing.compareAndSet(false, true)) {
            error(run, "busy");
            return;
        }
        active = null;
        writes = null;
        slots.reset();
        swaps.reset();
        placements.reset();
        interactions.reset();
        sneaks.reset();
        storage.reset();
        permissions.reset();
        emptyHands.reset();
        scheduledSlots.reset();
        potions.reset();
        visibility.reset();
        mends.reset();
        sprints.reset();
        ender.reset();
        chest.reset();
        disconnect.reset();
        drops.reset();
        modes.reset();
        commands.reset();
        clicks.reset();
        teleports.reset();
        experience.reset();
        onPlayer(alice, () -> platform(run, mode, alice)).thenCompose(trial -> {
            var a = move(alice, new Location(trial.world, trial.x + 0.5, Y - 1, trial.z + 3.5));
            var b = move(bob, new Location(trial.world, trial.x + 3.5, Y - 1, trial.z + 0.5));
            return a.thenCombine(b, (movedA, movedB) -> {
                if (!movedA || !movedB) throw new IllegalStateException("Teleport rejected");
                return trial;
            });
        }).thenCompose(trial -> {
            if (EnderChestProbe.supports(mode)) {
                return ender.prepare(alice, bob, run, mode).thenApply(ignored -> trial);
            }
            if (mode.equals("storage_full")) {
                return storage.prepareFull(alice, run).thenApply(ignored -> trial);
            }
            if (!HeldSlotProbe.supports(mode) && !SwapProbe.supports(mode) && !PlaceProbe.supports(mode)
                    && !InteractProbe.supports(mode)
                    && !SneakProbe.supports(mode) && !ChestProbe.supports(mode) && !DisconnectProbe.supports(mode)
                    && !StorageProbe.supports(mode)
                    && !PermissionProbe.supports(mode)
                    && !EmptyHandProbe.supports(mode)
                    && !ScheduledSlotProbe.supports(mode)
                    && !PotionProbe.supports(mode)
                    && !VisibilityProbe.supports(mode)
                    && !MendingProbe.supports(mode)
                    && !SprintProbe.supports(mode)
                    && !DropProbe.supports(mode) && !GameModeProbe.supports(mode) && !CommandProbe.supports(mode)
                    && !ClickProbe.supports(mode) && !TeleportProbe.supports(mode)
                    && !ExperienceProbe.supports(mode)) {
                return CompletableFuture.completedFuture(trial);
            }
            return onPlayer(alice, () -> {
                if (HeldSlotProbe.supports(mode)) slots.prepare(alice, run, mode);
                else if (SwapProbe.supports(mode)) swaps.prepare(alice, run, mode);
                else if (SneakProbe.supports(mode)) sneaks.prepare(alice, run, mode);
                else if (StorageProbe.supports(mode)) storage.prepare(alice, run, mode);
                else if (PermissionProbe.supports(mode)) permissions.prepare(alice, bob, run, mode);
                else if (EmptyHandProbe.supports(mode)) emptyHands.prepare(alice, run, mode);
                else if (ScheduledSlotProbe.supports(mode)) scheduledSlots.prepare(alice, run, mode);
                else if (PotionProbe.supports(mode)) potions.prepare(alice, run, mode);
                else if (VisibilityProbe.supports(mode)) visibility.prepare(alice, bob, run, mode);
                else if (MendingProbe.supports(mode)) mends.prepare(alice, run, mode);
                else if (SprintProbe.supports(mode)) sprints.prepare(alice, run, mode);
                else if (ChestProbe.supports(mode)) chest.prepare(alice, bob, run, mode);
                else if (DisconnectProbe.supports(mode)) disconnect.prepare(alice, bob, run, mode);
                else if (DropProbe.supports(mode)) drops.prepare(alice, run, mode);
                else if (GameModeProbe.supports(mode)) modes.prepare(alice, run, mode);
                else if (CommandProbe.supports(mode)) commands.prepare(alice, run, mode);
                else if (ClickProbe.supports(mode)) clicks.prepare(alice, run, mode);
                else if (TeleportProbe.supports(mode)) teleports.prepare(alice, run, mode);
                else if (ExperienceProbe.supports(mode)) experience.prepare(alice, run, mode);
                else if (InteractProbe.supports(mode)) interactions.prepare(alice, run, mode);
                else placements.prepare(alice, run, mode);
                return trial;
            });
        }).whenComplete((trial, failure) -> {
            if (failure == null) active = trial;
            preparing.set(false);
            if (failure != null) failed(run, failure);
            else emit("\"type\":\"prepared\",\"run\":\"%s\",\"mode\":\"%s\","
                + "\"x\":%d,\"y\":%d,\"z\":%d,\"material\":\"stone\"", run, mode, trial.x, Y, trial.z);
        });
    }

    private Trial platform(String run, String mode, Player alice) {
        Location at = alice.getLocation();
        // Center the platform inside Alice's loaded chunk, including at negative coordinates.
        int x = (at.getBlockX() & ~15) + 6;
        int z = (at.getBlockZ() & ~15) + 6;
        World world = at.getWorld();
        Trial trial = new Trial(run, mode, world, x, z);
        if (!trial.ownsChunk()) throw new IllegalStateException("Fixture outside owning region");
        for (int i = x - 1; i <= x + 4; i++) {
            for (int j = z - 1; j <= z + 4; j++) {
                world.getBlockAt(i, Y - 2, j).setType(Material.STONE, false);
                for (int y = Y - 1; y <= Y + 1; y++) {
                    Block b = world.getBlockAt(i, y, j);
                    if (b.getType() != Material.AIR) b.setType(Material.AIR, false);
                }
            }
        }
        trial.support().setType(Material.STONE, false);
        if (trial.support().getType() != Material.STONE) throw new IllegalStateException("Target missing");
        if (BlockWrites.supports(mode)) writes = BlockWrites.prepare(trial.target(), mode);
        return trial;
    }

    private CompletableFuture<Boolean> move(Player player, Location location) {
        return onPlayer(player, () -> {
            if (player.getGameMode() != GameMode.CREATIVE) player.setGameMode(GameMode.CREATIVE);
            if (player.getGameMode() != GameMode.CREATIVE) throw new IllegalStateException("Creative required");
            return player.teleportAsync(location);
        }).thenCompose(future -> future);
    }

    <T> CompletableFuture<T> onPlayer(Player player, Supplier<T> work) {
        var result = new CompletableFuture<T>();
        Runnable retired = () -> result.completeExceptionally(new IllegalStateException("Player retired"));
        try {
            var task = player.getScheduler().run(this, ignored -> {
                try {
                    result.complete(work.get());
                } catch (RuntimeException | LinkageError e) {
                    result.completeExceptionally(e);
                }
            }, retired);
            if (task == null) retired.run();
        } catch (RuntimeException | LinkageError e) {
            result.completeExceptionally(e);
        }
        return result;
    }

    private static String material(Block block) {
        return block.getType().name().toLowerCase(Locale.ROOT);
    }

    private void observe(BlockBreakEvent event, String priority) {
        Trial trial = active;
        if (trial == null || HeldSlotProbe.supports(trial.mode) || SwapProbe.supports(trial.mode)
                || PlaceProbe.supports(trial.mode) || SneakProbe.supports(trial.mode)
                || StorageProbe.supports(trial.mode)
                || PermissionProbe.supports(trial.mode)
                || EmptyHandProbe.supports(trial.mode)
                || ScheduledSlotProbe.supports(trial.mode)
                || PotionProbe.supports(trial.mode)
                || VisibilityProbe.supports(trial.mode)
                || MendingProbe.supports(trial.mode)
                || SprintProbe.supports(trial.mode)
                || InteractProbe.supports(trial.mode)
                || EnderChestProbe.supports(trial.mode) || ChestProbe.supports(trial.mode)
                || DisconnectProbe.supports(trial.mode) || DropProbe.supports(trial.mode)
                || GameModeProbe.supports(trial.mode) || CommandProbe.supports(trial.mode)
                || ClickProbe.supports(trial.mode) || TeleportProbe.supports(trial.mode)
                || ExperienceProbe.supports(trial.mode)) return;
        try {
            Block block = event.getBlock();
            if (!trial.matches(block)) return;
            boolean restore = trial.mode.equals("restore");
            if (priority.equals("NORMAL") && (trial.mode.equals("cancel") || restore)) event.setCancelled(true);
            if (priority.equals("HIGHEST") && restore) event.setCancelled(false);
            String player = event.getPlayer().getName();
            if (!player.matches("[a-zA-Z0-9_]{1,16}")) player = "invalid";
            if (trial.mode.equals("height") && priority.equals("LOWEST")) {
                if (!trial.ownsChunk()) throw new IllegalStateException("Height query outside owning region");
                emit("\"type\":\"height_before\",\"run\":\"%s\",\"table\":%s", trial.run, ColumnHeights.read(block));
            }
            emit("\"type\":\"event\",\"run\":\"%s\",\"priority\":\"%s\",\"player\":\"%s\","
                + "\"cancelled\":%b,\"owned\":%b,\"material\":\"%s\",\"x\":%d,\"y\":%d,\"z\":%d",
                trial.run, priority, player, event.isCancelled(), trial.ownsChunk(), material(block),
                block.getX(), block.getY(), block.getZ());
            if (priority.equals("MONITOR")) sample(trial, "world", 5);
        } catch (RuntimeException | LinkageError e) {
            failed(trial.run, e);
        }
    }

    private void sample(Trial trial, String type, long ticks) {
        Bukkit.getRegionScheduler().runDelayed(this, trial.world, trial.x >> 4, trial.z >> 4, task -> {
            if (trial != active) return;
            try {
                if (!trial.ownsChunk()) throw new IllegalStateException("Read outside owning region");
                if (BlockWrites.supports(trial.mode) && type.equals("inspected")) {
                    emit("\"type\":\"writes\",\"run\":\"%s\",\"writes\":%s,\"later\":%s",
                        trial.run, writes, BlockWrites.inspect(trial.target(), trial.mode));
                }
                if (trial.mode.equals("height") && type.equals("inspected")) {
                    emit("\"type\":\"height_after\",\"run\":\"%s\",\"table\":%s",
                        trial.run, ColumnHeights.read(trial.target()));
                }
                emit("\"type\":\"%s\",\"run\":\"%s\",\"material\":\"%s\"",
                    type, trial.run, material(PlaceProbe.supports(trial.mode) || InteractProbe.supports(trial.mode)
                        ? trial.target().getRelative(0, 0, 1) : trial.target()));
            } catch (RuntimeException | LinkageError e) {
                failed(trial.run, e);
            }
        }, ticks);
    }
}
