# RustoliaProbe

This Java 25 plugin runs inside a disposable Minecraft 26.3 test world. It replaces a
small area of terrain and changes the game modes and positions of two players. Use
it only in the isolated server pair created by the harness. The same JAR must be
installed on Canvas and Rustolia.

## Build

The paired server build supplies the reference Canvas API and its compile
dependencies. To rebuild just the probe from the repository root, set `JAVA_HOME`
to JDK 25 and run

```sh
python probe/build.py --classpath-file "$BUILD/api-classpath.txt" --out "$BUILD/Probe.jar"
```

The classpath file contains one dependency JAR path per line. Relative paths
resolve from the file's parent directory. Alternatively, pass `--classpath`
with the platform's normal classpath separator. The builder disables annotation
processing, checks for common implementation JARs and bundles only the plugin
classes and descriptor. No server process is launched. Public plugin API use
must also be reviewed when extending the probe.

## Console and observations

The server console accepts `rpt prepare <run-id> <mode>` and
`rpt inspect <run-id>`. Use a fresh ID of 1–64 letters, digits, underscores
or hyphens for each trial. Run one trial at a time. Wait for the client
observations and final inspection before preparing the next trial.

The `write_quiet`, `write_default` and `write_physics` modes set supported air to stone, an
ender chest, a chest and a barrel, respectively at X offsets -1, 1, 2 and
4 one block south of the break target. Record each unsupported operation,
the immediate and delayed types and both clients' views. In `write_default`
and `write_physics`, the first stone is under test. A fifth position at
X offset 3 repeats the physics-disabled stone write. That control and the
separate player break must succeed on both servers.

In `ender_allow` and `ender_cancel`, Alice places an ender chest on stone.
After both clients see it, the players use it in turn. Alice has two
diamonds and Bob has three emeralds in their own storage. Each player's
entity scheduler prepares and inspects their private inventory. Compare
both windows, Java views, open and close callbacks and the stored contents.
The runner waits for a scheduled Java view sample after each interaction
before it lets that client close the window.
In the second mode, cancel only Alice's open at NORMAL.

The `window.*` tests use the ordinary chest with Alice viewing and Bob
watching. Leave the window alone in the control. On a player task, try
closing via the player's inventory, the player (with and without an
explicit reason) or the open view. Record the return value, inventory
viewers and close callback. Neither bot attempts to close the chest.
Record incoming close packets, the window ID match and the Mineflayer
callback before checking the viewers again on a later task.

In `chest_allow` and `chest_cancel`, Alice places a single ordinary chest.
Check each client's empty 27-slot window, the other player's window state,
event order, cancellation at NORMAL and final closure. Only Alice is denied
in the second case. The `chest_reason` case records the close reason after
each client sends its own close. The `chest_view` case compares the top
and bottom inventories during the callbacks and on each player's scheduler
while the client holds the chest open.

In `disconnect_idle` and `disconnect_chest`, only Alice disconnects.
In the second case she leaves a chest window open. The client sends no
separate close request. Bob must see Alice leave the player list. Collect
her inventory close and quit callbacks, then inspect the online players
on Bob's scheduler while the server is still running. The pinned Canvas
control closes the personal crafting inventory after the quit event.
With the chest open it also closes that inventory before the quit event.

In the `drop_*` cases Alice starts with three diamonds. Mineflayer predicts
the inventory debit and sends the drop action for one item or the entire
stack. Compare the hand during the event with the later selected slot
and total diamond count. Both clients observe the hand and dropped entities.
At NORMAL, `drop_cancel` cancels the event and `drop_replace` changes the
drop to two emeralds. The normal and whole-stack controls leave it alone.

The `sprint_*` cases send Mineflayer sprint actions while Alice is
stationary. Check that both players are grounded and Bob sees Alice at
the new position. Recheck 650 ms later before sending the action.
Bob checks her sprint metadata independently of Alice's
control state. For stop cases, compare both clients and a scheduled
Java read after the press and again after the release.

The `mend_*` cases use a single diamond pickaxe with Mending I and eight
points of damage. Compare the ordinary six-point grant with mending enabled,
direct repair, and a cancelled repair. Record the event, immediate and later
Java state, experience updates and tool damage on both clients.

The `vis_*` cases put two mutually visible players in one owned chunk.
Alice selects slots one and two. Bob hides and shows Alice, or changes
her tab listing, on his entity scheduler. Check both canSee overloads,
visibility events, both clients' tracked entities and both tab lists.

The `potion_*` cases schedule infinite invisibility from a real slot
change. A first player task checks region ownership and schedules the
effect task. The effect task checks ownership and the selected slot
before calling any potion method. The separate `scheduled_empty` case
checks the slot in both tasks independently of potion behavior.
Compare event delivery, cancellation, replacement, removal and
the active effects before and after the clients settle. Check each client's
invisibility flags separately from the effects delivered to that client.
Read `isInvisible()` within the original task as well as later. The Canvas
effect list can already have changed while the immediate flag still reflects
the previous state.

The separate `potion_speed_*` controls run the same transitions with
Speed. Verify the effect and its amplifier on the actor and require
the player to stay visible. Each family has its own uncancelled control.

For `perm_*`, use a private permission node for Alice only. Trigger one
operation at a time by changing slots. Compare string and Permission
queries, the backing attachment, effective entries, callbacks and a
direct yes or no message to Alice. Bob must receive neither the node
nor the message. Repeat each Java read once both clients have settled.

For `info.roundtrip`, call InventoryHolder.getInventory through the
actor and the holders returned by Inventory and PlayerInventory. Check
identity with the player's original inventory. The `info.iterable`
case uses Java's enhanced for loop and counts empty slots as well as
occupied slots. These cases leave compiler-generated bridge descriptors
unassigned. In `storage.equipment`, clear the disposable player's
equipment and check the selected stack, offhand and other storage.

Storage tests start in Creative. Before testing a personal view, a view
write or a direct cursor change, put the actor in Survival. Keep the
actor in Creative for the separate `personal.creative` control. Require
the mode on the client before selection and after the observations,
and on the player scheduler for each Java read. The observer stays
in Creative.

The `cursor.*` cases use the personal inventory with no client clicks.
In a player task after a hotbar event, read both cursor getters and
try a stack or null through the player or the view. Read both again
immediately and in a later task. Check both clients' cursors and hands.
The null inputs here start with empty cursors.

The `quantity.*` cases compare copies with the source stack and change
the count on each nonempty copy to catch shared state. For in-place
changes, check the returned object, the original and limits from both
ends of the valid count range. No items are inserted into the inventory.

The `stack.*` cases construct detached items after a Survival player
changes hotbar slots. Check factory methods and constructors, including
invalid inputs. Record the type, count, maximum size and emptiness of
each returned item. The player inventory and both clients' views should
stay unchanged. These cases do not transfer items to any container.

The `viewwrite.*` cases change one raw slot on the personal survival
view. Compare indexed storage and offhand contents in two player tasks
with the actor's inventory and the observer's view of both hands.
Separate cases try to reopen the personal view, set a legacy title or
update a furnace property on the crafting menu. These cases check the
outcome and player inventory. They do not assert menu packets or events.

The `personal.*` cases inspect the survival player's own crafting
view after a natural hotbar change. Compare inventory identity, sizes,
menu presence, raw slot mapping, conversions, slot types and items in
two player tasks. Read visible raw slots 0–45. Check OUTSIDE separately
for inventory and slot type. Keep the visible slots distinct from
countSlots(), which sums the top and bottom inventory sizes on Canvas.
Check the personal view's legacy and Adventure titles separately from
the defaults on InventoryType.CRAFTING. Compare entire components to a
fixed set of titles. Keep arbitrary title content out of the observations.

The `chance.*` cases read player equipment drop chances before and
after each group of calls and in a later player task. The named order is
main hand, offhand, feet, legs, chest and head. Slot-based checks append
body and saddle. The deprecated methods use the main hand. Canvas
returns 1.0 for each and rejects changes on a player. These tests do
not measure mob drops or actual drops on death.

The `hands.*` cases replace an occupied main hand and offhand after
a real selection. Check each setter separately for exceptions and read
back through both inventory and equipment interfaces, immediately and
in another player task. Compare the actor's inventory and both hands
on the observer. Legacy setters must preserve the offhand. Boolean
overload checks cover changes to the items. They do not test sound.

The `extra.*` tests compare the three extra player inventory slots in
offhand, body and saddle order. Check the array, indices 40–42,
equipment slots and all 36 storage slots immediately and later via
Java. Use both Mineflayer clients for hand observations. The body and
saddle have no visible slots in the player menu. The pinned client
maps updates for inventory indices 41 and 42 into window slots 41 and
42, so its hotbar is unreliable for those writes. Include exceptions
from overlong arrays and writes just outside the player inventory.
The additional indexed offhand control, EquipmentSlot writes and
null-padded arrays (including body or saddle alone) use indexed reads and getExtraContents for
confirmation. This isolates each write from empty equipment slot
getter behavior. The original cases still compare both sets of
equipment getters.

The `hotbar.*` cases start with a natural selection from slot 0 to 1.
Wait for the actor and observer to agree before requesting a selection
from Java. On the player's scheduler call `setHeldItemSlot` with a valid
slot, the same slot, or an out-of-range index. Compare incoming selection
packets on each client, held counts, Java reads and any extra callbacks.
Use `hotbar.watch` to check the setup without a plugin write.
Compare `hotbar.reply` and `hotbar.noreply` to isolate the client's
reply to a plugin switch back to slot zero. The latter withholds that
outgoing selection while allowing Mineflayer to process the incoming
packet normally. In `hotbar.repeat` a client sends its current slot
again after a read-only task. Require the expected packet exchange on
both servers and count callbacks before and after the first task read.
In `hotbar.delayed` the client holds its original reply for three
seconds and until both clients and another player task have been
sampled. Release it once, then compare the clients and Java again.

The `armor.*` cases use an empty player inventory, a real slot selection
and two player tasks. Compare indices 36–39, armor arrays, named getters
and equipment slots through both PlayerInventory and EntityEquipment.
Test each setter family independently. Both clients report the four
pieces in boots-to-helmet order. Keep empty stacks distinct from null in
Java. Exercise the boolean overloads with both true and false. These
cases make no claim about sound delivery.

The `iterator.*` cases distinguish replacing a slot after moving
forwards or backwards from resizing a fixed inventory or writing
before moving. Check the returned stack and construct the replacement
before classifying any exception from the mutation. Inspect slot 0 in
an otherwise empty inventory and slot 1 while both clients see it.

The `contents.*` cases compare replacing the full inventory with replacing
only storage. Start with occupied hotbar slots and four diamonds offhand.
Check both clients and read the complete array immediately after the
write and again later. Use short, empty and exact-length arrays. A separate overlength
case observes whether a 44th entry is rejected or ignored. The Java
contract calls for an exception. Keep the pinned reference behavior
explicit in the comparison.

The `info_*` cases use the storage controls for player inventory metadata,
iteration and stack limits. Check all holder overloads, viewer membership,
location, size and the 43-slot contents. Traverse forwards, from an offset
and backwards. Check both cursor indices and the actual items, including
the offhand at index 40. A separate iterator edit must update the selected
item on both clients. Repeat the reads on the owning player task after
the clients settle. Mutating calls run only once. For stack limits compare
the default, 16 and zero. Check rejection of -1 on a new inventory and
of -2 after explicitly setting and verifying a limit of 16.

The `writes_*` cases start with an empty inventory and offhand. Write
slot 17 once, write the selected slot repeatedly, or fill 36 slots in
ascending or descending order. The light fill places one stick in each
slot. The empty case clears the same empty slot 36 times. Compare a
single task with four tasks of nine writes each, either consecutive
or with a 20 tick delay between groups. Stop on the first rejected
call. All agreement
fields compare against the exact sequence of successful writes. Public
progress distinguishes all, none and partial completion, with exact
counts and slot contents retained privately. Invalid denotes an
IllegalArgumentException from setItem.

The `storage_*` cases compare all 36 general storage slots and the
offhand before and after an inventory operation. Use a second player to
observe both equipped stacks independently. Partial and full inventories
exercise addItem and its returned leftovers. To isolate addItem from
the rapid writes in `writes.forward`, prepare `storage.full` in groups
of nine with a 20 tick pause between groups. All 36 storage slots and
the offhand must match the initial state before adding items.
Separate removeItem and
removeItemAnySlot runs distinguish the offhand from general storage.
The lookup case compares exact stacks with aggregate counts. Also check
short and oversized storage arrays and the indices returned by
getStorageContents. For addItem, distinguish a null array, a leading
null and a trailing null. Canvas retains the earlier valid stack when
it rejects a trailing null. Require that effect on both Java reads
and the actor's client.

For the no-argument clear call, compare an empty player, one stick in
the selected slot and a populated inventory including the offhand.
Check for exceptions even when clearing an already empty inventory.

For `empty_hands`, select slot one from slot zero once. Compare the
indexed slot, both direct hand accessors and the corresponding equipment
slots on PlayerInventory and EntityEquipment. Read during the event and
again on the player scheduler after both clients have been sampled. An
AIR stack must have amount zero and report isEmpty to count as air.

For `scheduled_slot`, alternate a stick and a diamond 48 times. Record
the hand and slot during PlayerItemHeldEvent at MONITOR, from a task
scheduled by that listener, and from a second task scheduled by the first.
Wait for both tasks and both clients before the next input. A mixed reading
means some samples still had the previous value while others had the
requested value. Raw per-selection values remain in the private logs.
For `scheduled_empty`, cycle slots 0, 1 and 2 with no stacks. Check the
slot index independently of equipment. Both clients should see an empty
hand throughout. The first selection follows the same settling delay as
the potion cases. Subsequent samples use 237 ms to vary tick alignment.
Record a Java null main hand separately from an AIR stack. Mixed hand
samples for empty slots mean some reads returned each of these values.
For `scheduled_index`, check the slot number over 480 independent
changes without reading Java hand stacks. The delay before sampling the
clients varies between 111 and 157 ms. Wait for both Java tasks on
every selection, even if they take longer than the client delay.

The `xp_*` cases compare grants, levels, progress, lifetime totals, point
conversion and client-only displays. Each fresh player starts at zero.
Alice selects the next hotbar slot. Her entity task invokes one method,
then records state immediately and after the clients settle. Compare level
events, the last experience packet seen by Alice and any nonzero update
seen by Bob. Progress is rounded to thousandths of the bar. A null client
reading means the actor received no experience update after the trigger.

The `teleport_*` cases start with a real hotbar selection. The next player
task requests a destination three blocks east, in the same loaded chunk.
Test the default cause, an explicit command cause, cancellation or a new
destination two blocks east and one north. Record event order, the future
result, the next scheduled position read and the positions on both clients.
Check listener registration before the request. Track Canvas pre- and
post-teleport events separately from Bukkit PlayerTeleportEvent.
Record whether the post-event listener has run when the callback on the
original teleport future begins. Log order alone cannot establish this.

The `click_*` cases give a Survival player five diamonds in hotbar slot
zero and request a full inventory update before the click. Mineflayer uses
the latest state ID for one left or right pickup in the personal inventory.
Record the click and action, local and raw slots, cancellation and result at
each listener. Compare the later hand and cursor on the player scheduler
with the inventory and carried item seen by Alice and the hand seen by Bob.

The transfer cases add a second click on the empty neighboring slot after
an intermediate inspection. One compares the two Java cursor reads with
the client's prediction and the result of the deposit. The other records
all raw click slots without filtering by player or inspecting the cursor
during the move. Both inspect the actual destination slot on the server.

The player command `/rptcheck Green 7` and alias `/rptalias Green 7` are for
the `command_*` cases. The event cases compare preprocessing with the
executor call. The alias, metadata and usage cases isolate dispatch.
Alice sends one fixed command. Both clients listen for the probe reply.
The report uses labels for the known arguments and replies. Unrecognized
values appear as `other`. The `rpt` control command stays console-only.

In the `interact_*` cases Alice right clicks the center of the south face of
stone with eight dirt blocks in hand. Compare the two use results separately
with cancellation and delivery to a listener that ignores cancelled events.
Record when placement occurs, the block on the owning region and each
client's final view. The hit case also compares relative and absolute points.

In the `mode_*` cases Alice selects the second hotbar slot. The plugin
requests a game mode change on her entity scheduler. Compare the immediate
and later modes with Alice's client and Bob's player list. The cases cover
survival, cancellation, adventure and requesting creative while already in
creative. Only the survival request in `mode_cancel` is cancelled.

In `height`, an uncancelled break changes the highest stone in the column
from Y=201 to Y=199. The plugin compares the default and four live heightmaps
at LOWEST and again on the owning region. It checks Y and block lookups by
X/Z and by a fractional Location in that column, including argument mutation.

In `sneak_allow` and `sneak_cancel`, Alice holds only the sneak key. The
probe records PlayerInputEvent separately from PlayerToggleSneakEvent.
The latter is cancelled at NORMAL in the second mode. Compare the key
mask (32 for sneak alone) with the later player state and Bob's view.

The placement modes are `place_allow`, `place_cancel` and `place_deny`. Alice
uses dirt on the south face of the stone support. The probe checks the
placed block, the snapshot of the previous block and the block clicked.
At NORMAL, `place_cancel` cancels the event and `place_deny` calls
`setBuild(false)`. The latter should still reach a listener that ignores
cancelled events. The independent region read samples the adjacent block.

`place_snapshot` isolates the replaced state's world and block at LOWEST.
It reports `isPlaced()` and compares both lookups to the placement, recording
an `IllegalStateException` separately for each. Placement permission tests
check the numeric coordinates of the replaced state independently.

The ordinary hand-swap modes are `swap_allow`, `swap_cancel` and `swap_replace`. Alice
starts with a stick in her main hand and a diamond in her off hand. Her client
sends the swap action once. The replacement listener sets the main-hand
destination to an emerald and the off-hand destination to null. Compare
the proposed items seen by each listener with the eventual hands seen by
both clients and the plugin.

In `swap_data` the stick stack has size three and an integer tag with value
7. The probe checks detached metadata, typed lookup, copying, clone isolation
and byte serialization. It reads the value before the swap, on the proposed
off-hand item at LOWEST and from the off hand after the swap. Both clients
independently check the item types and amounts.

The `slot_` modes equip Alice with a stick and a diamond in slots 0 and 1.
After both clients see the initial equipment, Alice selects slot 1.
The probe records `slot_event` at LOWEST, NORMAL, HIGH with ignoreCancelled
and MONITOR. The `slot_cancel` mode cancels at NORMAL. A later
`slot_inspected` observation reads her inventory on her entity scheduler.

The plugin logs one JSON object per observation after the marker `RPT `.
The runner should treat a timeout, failed preparation or plugin exception as
an infrastructure or probe error until independently diagnosed.

| Type | Meaning |
| --- | --- |
| `ready` | Probe enabled and listeners registered |
| `join` | A natural join for `player` Alice or Bob |
| `prepared` | Both teleports completed. Includes `run`, `mode`, `x`, `y`, `z` and `material` |
| `event` | A listener saw the target break. Includes `run`, `priority`, `player`, `cancelled`, `owned`, `material`, `x`, `y` and `z` |
| `world` | Target material read five region ticks after MONITOR, tagged by `run` |
| `inspected` | Target material read on the owning region after an explicit inspect, independent of event delivery |
| `error` | Failed operation with `run` and `reason`. Full exception details stay in local server logs |

### Block breaking

The player scheduler prepares a platform in Alice's current chunk at Y=199.
The players stand at Y=200. Alice is three blocks south of the target, Bob
three blocks east. The target is stone at Y=201. Both clients must see the
correct position and block before Alice digs. Use the actual `prepared`
coordinates for each server.

The plugin observes all six Bukkit priorities. At NORMAL, `cancel` calls
`setCancelled(true)` before recording that listener's observation.
`restore` also cancels at NORMAL, then clears the flag at HIGHEST. The
expected block is air after the break and the listener that ignores
cancelled events at HIGH should have been skipped.
`allow` leaves the event untouched. A second HIGH listener, labeled
`HIGH_IGNORE`, registers with `ignoreCancelled=true`. Order within HIGH
is unspecified. MONITOR is read-only. The explicit inspect also works when
a listener or the entire event is missing.

Only player input initiates a break. The probe never constructs a synthetic
event or forces a client-side correction. Compare event delivery, post-action
world state and both client observations separately. Repeat with a clean
world for independent confirmation.
