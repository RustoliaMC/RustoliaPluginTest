package org.rustoliamc.plugintest;

import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;
import org.bukkit.Bukkit;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.entity.EntityPotionEffectEvent;
import org.bukkit.event.player.PlayerItemHeldEvent;
import org.bukkit.potion.PotionEffect;
import org.bukkit.potion.PotionEffectType;

/** Apply a stable, infinite effect so a later read cannot race expiration. */
final class PotionProbe implements Listener {
    private static final Set<String> MODES = Set.of("potion_add", "potion_cancel", "potion_remove", "potion_veto",
        "potion_stronger", "potion_prevent", "potion_weaker", "potion_force");
    private record Session(Player actor, String run, String mode, AtomicInteger step) {}
    private final RustoliaProbe plugin;
    private volatile Session active;

    PotionProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    void prepare(Player actor, String run, String mode) {
        if (actor.getInventory().getHeldItemSlot() != 0 || !actor.getActivePotionEffects().isEmpty()
                || actor.isInvisible() || actor.hasPotionEffect(PotionEffectType.INVISIBILITY)) {
            throw new IllegalStateException("Expected fresh player without effects");
        }
        for (var listener : EntityPotionEffectEvent.getHandlerList().getRegisteredListeners()) {
            if (listener.getPlugin() == plugin) {
                active = new Session(actor, run, mode, new AtomicInteger());
                return;
            }
        }
        throw new IllegalStateException("Missing effect listener");
    }

    private static String describe(PotionEffect effect) {
        if (effect == null) return "null";
        return "{\"invisibility\":" + effect.getType().equals(PotionEffectType.INVISIBILITY)
            + ",\"amplifier\":" + effect.getAmplifier() + ",\"duration\":" + effect.getDuration()
            + ",\"infinite\":" + effect.isInfinite() + ",\"ambient\":" + effect.isAmbient()
            + ",\"particles\":" + effect.hasParticles() + ",\"icon\":" + effect.hasIcon() + "}";
    }

    private static String state(Player p) {
        var effect = p.getPotionEffect(PotionEffectType.INVISIBILITY);
        var effects = p.getActivePotionEffects();
        return "{\"has\":" + p.hasPotionEffect(PotionEffectType.INVISIBILITY)
            + ",\"effect\":" + describe(effect) + ",\"count\":" + effects.size()
            + ",\"listed\":" + (effect != null && effects.contains(effect))
            + ",\"invisible\":" + p.isInvisible() + "}";
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(EntityPotionEffectEvent event) { observe(event, "LOWEST"); }

    @EventHandler(priority = EventPriority.NORMAL)
    public void normal(EntityPotionEffectEvent event) { observe(event, "NORMAL"); }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void onlyActive(EntityPotionEffectEvent event) { observe(event, "HIGH_IGNORE"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(EntityPotionEffectEvent event) { observe(event, "MONITOR"); }

    private void observe(EntityPotionEffectEvent event, String priority) {
        var s = active;
        if (s == null || s.step.get() == 0) return;
        try {
            if (!s.actor.getUniqueId().equals(event.getEntity().getUniqueId())) return;
            boolean changing = event.getAction() == EntityPotionEffectEvent.Action.CHANGED;
            if (priority.equals("NORMAL")) {
                if (s.mode.equals("potion_cancel") || (s.mode.equals("potion_veto") && s.step.get() == 2)) {
                    event.setCancelled(true);
                }
                if (changing && s.mode.equals("potion_prevent")) event.setOverride(false);
                if (changing && s.mode.equals("potion_force")) event.setOverride(true);
            }
            plugin.emit("\"type\":\"potion_event\",\"run\":\"%s\",\"step\":%d,\"priority\":\"%s\","
                + "\"action\":\"%s\",\"plugin\":%b,\"source\":%b,\"modified\":%b,\"old\":%s,\"new\":%s,"
                + "\"override\":%s,\"cancelled\":%b,\"owned\":%b,\"handlers\":%b",
                s.run, s.step.get(), priority, event.getAction().name(),
                event.getCause() == EntityPotionEffectEvent.Cause.PLUGIN, event.getSource() != null,
                event.getModifiedType().equals(PotionEffectType.INVISIBILITY), describe(event.getOldEffect()),
                describe(event.getNewEffect()), changing ? Boolean.toString(event.isOverride()) : "null",
                event.isCancelled(), Bukkit.isOwnedByCurrentRegion(s.actor),
                event.getHandlers() == EntityPotionEffectEvent.getHandlerList());
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(s.run, e);
        }
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void select(PlayerItemHeldEvent event) {
        var s = active;
        if (s == null || !s.actor.getUniqueId().equals(event.getPlayer().getUniqueId())) return;
        int step = event.getNewSlot();
        if ((step != 1 && step != 2) || event.getPreviousSlot() != step - 1
                || !s.step.compareAndSet(step - 1, step)) {
            plugin.failed(s.run, new IllegalStateException("Unexpected potion trigger"));
            return;
        }
        plugin.onPlayer(s.actor, () -> {
            if (s.actor.getInventory().getHeldItemSlot() != step) throw new IllegalStateException("Unexpected slot");
            String result;
            try {
                if (step == 2 && (s.mode.equals("potion_remove") || s.mode.equals("potion_veto"))) {
                    s.actor.removePotionEffect(PotionEffectType.INVISIBILITY);
                    result = "void";
                } else {
                    boolean weaker = s.mode.equals("potion_weaker") || s.mode.equals("potion_force");
                    int amplifier = (step == 1) == weaker ? 1 : 0;
                    var effect = new PotionEffect(PotionEffectType.INVISIBILITY,
                        PotionEffect.INFINITE_DURATION, amplifier, false, false, true);
                    result = Boolean.toString(s.actor.addPotionEffect(effect));
                }
            } catch (UnsupportedOperationException unsupported) {
                result = "unsupported";
            }
            plugin.emit("\"type\":\"potion_action\",\"run\":\"%s\",\"step\":%d,\"result\":\"%s\",\"state\":%s",
                s.run, step, result, state(s.actor));
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(s.run, failure);
        });
    }

    void inspect(String run) {
        var s = active;
        if (s == null || !s.run.equals(run) || s.step.get() < 1) throw new IllegalStateException("No potion action");
        plugin.onPlayer(s.actor, () -> {
            plugin.emit("\"type\":\"potion_inspected\",\"run\":\"%s\",\"step\":%d,\"state\":%s",
                run, s.step.get(), state(s.actor));
            return true;
        }).whenComplete((ignored, failure) -> {
            if (failure != null) plugin.failed(run, failure);
        });
    }
}
