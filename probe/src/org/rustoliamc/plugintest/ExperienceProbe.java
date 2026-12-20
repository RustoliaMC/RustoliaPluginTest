package org.rustoliamc.plugintest;

import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import org.bukkit.Bukkit;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerItemHeldEvent;
import org.bukkit.event.player.PlayerLevelChangeEvent;

/** Trigger one experience operation from a fresh player's hotbar selection. */
final class ExperienceProbe implements Listener {
    private static final Set<String> MODES = Set.of("xp_points", "xp_mending", "xp_levels", "xp_level",
        "xp_progress", "xp_lifetime", "xp_convert", "xp_display", "xp_fake");
    private record Session(Player actor, String run, String mode, AtomicBoolean started,
                           AtomicBoolean returned) {}

    private final RustoliaProbe plugin;
    private volatile Session active;

    ExperienceProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    void prepare(Player actor, String run, String mode) {
        if (actor.getInventory().getHeldItemSlot() != 0 || actor.getLevel() != 0
                || actor.getExp() != 0f || actor.getTotalExperience() != 0) {
            throw new IllegalStateException("Expected fresh player experience and selection");
        }
        for (var listener : PlayerLevelChangeEvent.getHandlerList().getRegisteredListeners()) {
            if (listener.getPlugin() == plugin) {
                active = new Session(actor, run, mode, new AtomicBoolean(), new AtomicBoolean());
                return;
            }
        }
        throw new IllegalStateException("Missing level change listener");
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void level(PlayerLevelChangeEvent event) {
        var s = active;
        if (s == null || !s.started.get() || !s.actor.getUniqueId().equals(event.getPlayer().getUniqueId())) return;
        try {
            plugin.emit("\"type\":\"xp_event\",\"run\":\"%s\",\"before\":%d,\"after\":%d,"
                + "\"level\":%d,\"owned\":%b,\"handlers\":%b,\"returned\":%b",
                s.run, event.getOldLevel(), event.getNewLevel(),
                s.actor.getLevel(), Bukkit.isOwnedByCurrentRegion(s.actor),
                event.getHandlers() == PlayerLevelChangeEvent.getHandlerList(), s.returned.get());
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(s.run, e);
        }
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void select(PlayerItemHeldEvent event) {
        var s = active;
        if (s == null || !s.actor.getUniqueId().equals(event.getPlayer().getUniqueId())
                || event.getPreviousSlot() != 0 || event.getNewSlot() != 1) return;
        plugin.onPlayer(s.actor, () -> {
            Player player = s.actor;
            if (!s.started.compareAndSet(false, true) || player.getInventory().getHeldItemSlot() != 1
                    || player.getLevel() != 0 || player.getExp() != 0f || player.getTotalExperience() != 0) {
                throw new IllegalStateException("Unexpected experience trigger");
            }
            String result = "ok";
            try {
                switch (s.mode) {
                    case "xp_points" -> player.giveExp(19);
                    case "xp_mending" -> player.giveExp(19, true);
                    case "xp_levels" -> player.giveExpLevels(2);
                    case "xp_level" -> player.setLevel(4);
                    case "xp_progress" -> player.setExp(0.5f);
                    case "xp_lifetime" -> player.setTotalExperience(123);
                    case "xp_convert" -> player.setExperienceLevelAndProgress(19);
                    case "xp_display" -> player.sendExperienceChange(0.25f);
                    case "xp_fake" -> player.sendExperienceChange(0.5f, 9);
                    default -> throw new IllegalStateException("Unknown experience operation");
                }
            } catch (UnsupportedOperationException unsupported) {
                result = "unsupported";
            }
            s.returned.set(true);
            plugin.emit("\"type\":\"xp_applied\",\"run\":\"%s\",\"result\":\"%s\",\"state\":%s",
                s.run, result, snapshot(s));
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(s.run, failure);
        });
    }

    private String snapshot(Session s) {
        Player p = s.actor;
        float progress = p.getExp();
        if (!Float.isFinite(progress)) throw new IllegalStateException("Invalid experience progress");
        String conversion = "";
        if (s.mode.equals("xp_convert")) {
            conversion = ",\"calculated\":" + p.calculateTotalExperiencePoints()
                + ",\"needed\":" + p.getExperiencePointsNeededForNextLevel() + ",\"bar\":" + p.getExpToLevel();
        }
        return "{\"level\":" + p.getLevel() + ",\"progress\":" + Math.round(progress * 1000)
            + ",\"points\":" + p.getTotalExperience() + conversion + "}";
    }

    void inspect(String run) {
        var s = active;
        if (s == null || !s.run.equals(run) || !s.started.get()) {
            throw new IllegalStateException("No experience trigger");
        }
        plugin.onPlayer(s.actor, () -> {
            plugin.emit("\"type\":\"xp_inspected\",\"run\":\"%s\",\"state\":%s", run, snapshot(s));
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
