package org.rustoliamc.plugintest;

import java.util.Arrays;
import java.util.List;
import java.util.Set;
import org.bukkit.Bukkit;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.command.PluginCommand;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerCommandPreprocessEvent;

/** Observe plugin.yml dispatch separately from event delivery. Never log command text. */
final class CommandProbe implements Listener {
    private static final Set<String> MODES = Set.of("command_allow", "command_cancel", "command_replace",
        "command_alias", "command_metadata", "command_usage", "arrival_allow", "arrival_pending");
    private record Session(Player actor, String run, String mode) {
        boolean observeEvent() {
            return mode.startsWith("arrival_") || mode.equals("command_allow") || mode.equals("command_cancel")
                || mode.equals("command_replace");
        }
    }
    private final RustoliaProbe plugin;
    private volatile Session active;

    CommandProbe(RustoliaProbe plugin) {
        this.plugin = plugin;
    }

    static boolean supports(String mode) {
        return MODES.contains(mode);
    }

    void reset() {
        active = null;
    }

    void prepare(Player player, String run, String mode) {
        active = new Session(player, run, mode);
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void first(PlayerCommandPreprocessEvent event) { observe(event, "LOWEST"); }

    @EventHandler(priority = EventPriority.NORMAL)
    public void normal(PlayerCommandPreprocessEvent event) { observe(event, "NORMAL"); }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void onlyActive(PlayerCommandPreprocessEvent event) { observe(event, "HIGH_IGNORE"); }

    @EventHandler(priority = EventPriority.MONITOR)
    public void last(PlayerCommandPreprocessEvent event) { observe(event, "MONITOR"); }

    private void observe(PlayerCommandPreprocessEvent event, String priority) {
        var s = active;
        if (s == null || !s.observeEvent()) return;
        try {
            if (!event.getPlayer().getUniqueId().equals(s.actor.getUniqueId())) return;
            if (priority.equals("NORMAL")) {
                if (s.mode.equals("command_cancel")) event.setCancelled(true);
                if (s.mode.equals("command_replace")) event.setMessage("/rptcheck Blue 8");
            }
            String message = switch (event.getMessage()) {
                case "/rptcheck Move 1" -> s.mode.startsWith("arrival_") ? "move" : "other";
                case "/rptcheck Green 7" -> "green";
                case "/rptcheck Blue 8" -> "blue";
                default -> "other";
            };
            plugin.emit("\"type\":\"command_event\",\"run\":\"%s\",\"priority\":\"%s\",\"message\":\"%s\","
                + "\"cancelled\":%b,\"owned\":%b,\"handlers\":%b",
                s.run, priority, message, event.isCancelled(), Bukkit.isOwnedByCurrentRegion(event.getPlayer()),
                event.getHandlers() == PlayerCommandPreprocessEvent.getHandlerList());
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(s.run, e);
        }
    }

    private String metadata(Command command) {
        var primary = plugin.getCommand("rptcheck");
        var alias = plugin.getCommand("rptalias");
        return String.format(",\"primary\":%b,\"alias\":%b,\"plugin\":%b,\"aliases\":%b,"
            + "\"label\":%b,\"description\":%b,\"usage\":%b", primary == command, alias == command,
            command instanceof PluginCommand pc && pc.getPlugin() == plugin,
            command.getAliases().equals(List.of("rptalias")), command.getLabel().equals("rptcheck"),
            command.getDescription().equals("Check a test player command"), command.getUsage().equals("Probe reply usage"));
    }

    boolean execute(CommandSender sender, Command command, String label, String[] args) {
        var s = active;
        if (s == null || !(sender instanceof Player player)) return false;
        try {
            String input = Arrays.equals(args, new String[]{"Green", "7"}) ? "green"
                : s.mode.startsWith("arrival_") && Arrays.equals(args, new String[]{"Move", "1"}) ? "move"
                : Arrays.equals(args, new String[]{"Blue", "8"}) ? "blue" : "other";
            String route = label.equals("rptcheck") ? "main" : label.equals("rptalias") ? "alias" : "other";
            plugin.emit("\"type\":\"command_call\",\"run\":\"%s\",\"actor\":%b,\"sender\":%b,\"owned\":%b,"
                + "\"name\":%b,\"route\":\"%s\",\"args\":\"%s\"%s",
                s.run, player.getUniqueId().equals(s.actor.getUniqueId()), sender.getName().equals("Alice"),
                Bukkit.isOwnedByCurrentRegion(player), command.getName().equals("rptcheck"), route, input,
                s.mode.equals("command_metadata") ? metadata(command) : "");
            if (s.mode.equals("command_usage")) return false;
            sender.sendMessage("Probe reply " + input);
            if (input.equals("move")) {
                plugin.onPlayer(player, () -> player.teleportAsync(player.getLocation().add(3, 0, 0)))
                    .thenCompose(future -> future).whenComplete((success, error) -> {
                        if (error != null) plugin.failed(s.run, error);
                        else if (!Boolean.TRUE.equals(success)) plugin.failed(s.run, new IllegalStateException("Move failed"));
                        else plugin.emit("\"type\":\"arrival_done\",\"run\":\"%s\"", s.run);
                    });
            }
        } catch (RuntimeException | LinkageError e) {
            plugin.failed(s.run, e);
        }
        return true;
    }
}
