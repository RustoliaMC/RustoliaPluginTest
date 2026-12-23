'use strict'

const assert = require('node:assert/strict')
const { EventEmitter } = require('node:events')
const test = require('node:test')
const { Vec3 } = require('vec3')
const { Controller } = require('./controller')

const target = { x: 7, y: 201, z: -9, material: 'stone' }
const point = new Vec3(target.x, target.y, target.z)
const request = (action, fields = {}) => JSON.stringify({ id: 1, action, ...fields })

async function hotbarFixture () {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  actor.entity.id = 5
  actor.QUICK_BAR_START = 36
  actor.quickBarSlot = observer.quickBarSlot = 0
  actor.inventory = { slots: {
    36: { name: 'stick', count: 1 }, 37: { name: 'diamond', count: 1 },
    40: { name: 'stick', count: 4 }, 44: { name: 'diamond', count: 8 }
  } }
  actor.heldItem = actor.inventory.slots[36]
  observer.entities = { 5: { heldItem: actor.heldItem } }
  actor.setQuickBarSlot = slot => {
    actor.quickBarSlot = slot
    actor.heldItem = observer.entities[5].heldItem = actor.inventory.slots[36 + slot]
  }
  controller.sleep = async () => {}
  return { controller, actor, observer }
}

test('separate the initial player selection from plugin slot packets', async () => {
  const { controller, actor, observer } = await hotbarFixture()
  const initial = await controller.request(request('hotbar-start'))
  assert.deepEqual(initial.result, { actor: 'diamond', observer: 'diamond', selected: 1, corrections: [] })
  actor.quickBarSlot = 8
  actor.heldItem = actor.inventory.slots[44]
  actor._client.emit('held_item_slot', { slot: 8 })
  observer._client.emit('held_item_slot', { slot: 0 })
  const later = await controller.request(request('hotbar-finish'))
  assert.deepEqual(later.result, {
    selected: 8, actor: 'diamond x8', observer: 'diamond x1', otherSlot: 0, packets: [8], other: [0]
  })
  for (const bot of [actor, observer]) assert.equal(bot._client.listenerCount('held_item_slot'), 0)
  await assert.rejects(controller.finishHotbar(), /monitor/)
})

test('record, withhold or repeat a slot reply without interfering with other packets', async () => {
  for (const reply of ['reply', 'noreply', 'repeat']) {
    const { controller, actor } = await hotbarFixture()
    const writes = []
    const write = function (name, packet) {
      assert.equal(this, actor._client)
      writes.push([name, packet])
    }
    actor._client.write = write
    const initial = await controller.request(request('hotbar-start', { reply }))
    assert.equal(initial.result.selected, 1)
    actor._client.write('other', { id: 12 })
    if (reply !== 'repeat') {
      actor._client.emit('held_item_slot', { slot: 0 })
      actor.setQuickBarSlot(0)
      actor._client.write('held_item_slot', { slotId: 0 })
    }
    const { result } = await controller.request(request('hotbar-finish'))
    assert.deepEqual(result.sent, reply === 'noreply' ? [] : [reply === 'reply' ? 0 : 1])
    assert.deepEqual(result.withheld, reply === 'noreply' ? [0] : [])
    assert.deepEqual(writes, [['other', { id: 12 }], ...result.sent.map(slotId => ['held_item_slot', { slotId }])])
    assert.equal(actor._client.write, write)
  }
})

test('hold one real slot response until the player and observer have been sampled', async () => {
  const { controller, actor, observer } = await hotbarFixture()
  const writes = []
  const write = function (name, packet) { writes.push([name, packet]) }
  actor._client.write = write
  await controller.startHotbar({ reply: 'delayed' })
  const delays = []
  controller.sleep = async delay => { delays.push(delay) }
  const packet = { slotId: 0 }
  actor.quickBarSlot = 0
  actor.heldItem = actor.inventory.slots[36]
  actor._client.emit('held_item_slot', { slot: 0 })
  actor._client.write('held_item_slot', packet)
  const waiting = await controller.request(request('hotbar-wait'))
  assert.deepEqual(writes, [])
  assert.deepEqual(delays, [3000])
  assert.equal(waiting.result.observer, 'diamond x1')
  observer.entities[5].heldItem = actor.heldItem
  const final = await controller.finishHotbar()
  assert.equal(final.observer, 'stick x1')
  assert.deepEqual(waiting.result.sent, [])
  assert.deepEqual(final.sent, [0])
  assert.deepEqual(writes, [['held_item_slot', packet]])
  assert.equal(writes[0][1], packet)
  assert.equal(actor._client.write, write)
  await assert.rejects(controller.waitHotbar(), /monitor/)
})

test('restore outgoing traffic after an interrupted selection check', async () => {
  const { controller, actor } = await hotbarFixture()
  const write = actor._client.write
  await controller.startHotbar({ reply: 'noreply' })
  controller.sleep = async () => { throw new Error('Disconnected') }
  await assert.rejects(controller.finishHotbar(), /Disconnected/)
  assert.equal(actor._client.write, write)
  assert.equal(actor._client.listenerCount('held_item_slot'), 0)
})

test('watch a server close on the original window without sending a client close', async () => {
  for (const mode of ['open', 'closed', 'wrong']) {
    const controller = new Controller()
    controller.bots = [0, 1].map(() =>
      Object.assign(new EventEmitter(), { _client: new EventEmitter() }))
    const [alice, bob] = controller.bots
    controller.sleep = async () => {}
    const opened = { id: 3 }
    alice.currentWindow = opened
    controller.chestAttempt = { player: 'Alice', bot: alice, opened }
    assert.deepEqual(controller.watchChestClose(), {})
    assert.throws(() => controller.watchChestClose(), /viewer/)
    if (mode !== 'open') {
      alice.currentWindow = null
      alice._client.emit('close_window', { windowId: mode === 'wrong' ? 2 : 3 })
      alice.emit('windowClose', opened)
    }
    if (mode === 'wrong') {
      bob._client.emit('close_window', { windowId: 0 })
      bob.emit('windowOpen', {})
    }
    const count = Number(mode !== 'open')
    assert.deepEqual(await controller.readChestClose(), {
      packets: count, callbacks: count, matched: mode !== 'wrong', closed: mode !== 'open',
      otherPackets: Number(mode === 'wrong'), otherClosed: mode !== 'wrong'
    })
    assert.equal(alice._client.listenerCount('close_window'), 0)
    assert.equal(bob.listenerCount('windowOpen'), 0)
    await assert.rejects(controller.readChestClose(), /monitor/)
  }
})

async function fixture (correct, broadcast) {
  const bots = []
  const packets = []
  const controller = new Controller(options => {
    const index = bots.length
    const bot = new EventEmitter()
    bots.push(bot)
    bot.options = options
    bot.end = () => { bot.ended = true }
    bot.game = { gameMode: 'creative' }
    bot.entity = { position: index ? point.offset(3.5, -1, 0.5) : point.offset(0.5, -1, 3.5) }
    bot.block = 'stone'
    bot.blockAt = pos => pos.equals(point) && { name: bot.block }
    bot.lookAt = () => {}
    bot.canDigBlock = block => block.name === 'stone'
    bot._nextSequence = () => 9
    bot._updateBlockState = (pos, state) => {
      assert.ok(pos.equals(point))
      assert.equal(state, 0)
      bot.block = 'air'
    }
    bot.swingArm = () => {}
    bot._client = new EventEmitter()
    bot._client.write = (name, packet) => {
      packets.push({ name, packet })
      queueMicrotask(() => {
        if (correct) bots[0].block = 'stone'
        if (broadcast) bots[1].block = 'air'
        bot._client.emit('acknowledge_player_digging', { sequenceId: 9 })
      })
    }
    queueMicrotask(() => bot.emit('spawn'))
    return bot
  }, async () => {})
  const result = await controller.request(request('join', { port: 25565 }))
  assert.deepEqual(result, { id: 1, ok: true, result: { players: ['Alice', 'Bob'] } })
  for (const bot of bots) {
    assert.equal(bot.options.host, '127.0.0.1')
    assert.equal(bot.options.auth, 'offline')
    assert.equal(bot.options.version, '26.3')
  }
  return { controller, bots, packets }
}

for (const veto of [true, false]) {
  test('separate sprint control from observer metadata on release ' + veto, async () => {
    const { controller, bots: [actor, observer] } = await fixture(false, false)
    actor.entity.id = 7
    let held = false
    for (const bot of [actor, observer]) bot.entity.onGround = true
    observer.entities = { 7: { metadata: [2], position: actor.entity.position.clone() } }
    actor.getControlState = () => held
    actor.setControlState = (key, value) => {
      assert.equal(key, 'sprint')
      held = value
      observer.entities[7].metadata[0] = value || veto ? 8 : 2
    }
    for (const start of [true, false]) {
      const reply = await controller.request(request('sprint', { ...target, start }))
      assert.deepEqual(reply.result, { actor_input: start, observer: start || veto })
    }
  })
}

test('skip the sprint action when clients lose the settled baseline', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  for (const bot of [actor, observer]) bot.entity.onGround = true
  actor.entity.id = 7
  observer.entities = { 7: { metadata: [0], position: actor.entity.position.clone() } }
  actor.getControlState = () => false
  let selected = false
  actor.setControlState = () => { selected = true }
  controller.sleep = async () => { actor.entity.onGround = false }
  const reply = await controller.request(request('sprint', { ...target, start: true }))
  assert.equal(reply.ok, false)
  assert.equal(selected, false)
})

test('compare damage on the same tool after a grant from two clients', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  const tool = { name: 'diamond_pickaxe', count: 1, durabilityUsed: 8 }
  for (const bot of [actor, observer]) bot.experience = { level: 0, progress: 0, points: 0 }
  actor.entity.id = 7
  actor.quickBarSlot = 0
  actor.QUICK_BAR_START = 36
  actor.inventory = { slots: { 37: tool } }
  observer.entities = { 7: { equipment: [null] } }
  actor.setQuickBarSlot = slot => {
    actor.quickBarSlot = slot
    actor.heldItem = { ...tool, durabilityUsed: 0 }
    observer.entities[7].equipment[0] = tool
    actor.experience = { level: 0, progress: 2 / 7, points: 2 }
    actor.emit('experience')
  }
  const result = await controller.request(request('mending', target))
  assert.deepEqual(result.result, {
    actor: { level: 0, progress: 286, points: 2 }, observer_clear: true, tool: 0, observed_tool: 8
  })
})

for (const tab of [false, true]) {
  test('distinguish one-way hiding from tab listing ' + tab, async () => {
    const { controller, bots: [alice, bob] } = await fixture(false, false)
    alice.entity.id = 7
    bob.entity.id = 9
    alice.quickBarSlot = 0
    alice.entity.onGround = bob.entity.onGround = true
    alice.entities = { 9: bob.entity }
    bob.entities = { 7: alice.entity }
    alice.players = { Bob: { listed: true } }
    bob.players = { Alice: { listed: 1 } }
    alice.setQuickBarSlot = step => {
      alice.quickBarSlot = step
      if (step === 1) {
        if (tab) bob.players.Alice.listed = 0
        else {
          delete bob.players.Alice
          delete bob.entities[7]
        }
      } else {
        bob.entities[7] = alice.entity
        bob.players.Alice = { listed: true }
      }
    }
    for (const step of [1, 2]) {
      const reply = await controller.request(request('visibility', { ...target, step }))
      assert.deepEqual(reply.result, {
        bob_entity: tab || step === 2,
        bob_tab: step === 2 ? 'listed' : tab ? 'unlisted' : 'absent',
        alice_entity: true,
        alice_tab: 'listed'
      })
    }
  })
}

test('use the Speed registry entry and retain independent visibility checks', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  actor.registry = { effectsByName: { Invisibility: { id: 13 }, Speed: { id: 0 } } }
  for (const bot of [actor, observer]) {
    bot.entity.metadata = [0]
    bot.entity.effects = {}
    bot.entity.onGround = true
  }
  actor.entity.id = 7
  actor.quickBarSlot = 0
  observer.entities = { 7: { metadata: [0], effects: {} } }
  actor.setQuickBarSlot = step => {
    actor.quickBarSlot = step
    actor.entity.effects = { 0: { duration: -1, amplifier: 1 } }
  }
  const reply = await controller.request(request('potion', { ...target, step: 1, speed: true }))
  assert.deepEqual(reply.result, {
    actor: { duration: -1, amplifier: 1 }, actor_flag: false,
    observer: null, observer_flag: false, observer_clear: true
  })
})

test('check invisibility flags independently from the effect on each client', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  actor.registry = { effectsByName: { Invisibility: { id: 13 } } }
  for (const bot of [actor, observer]) {
    bot.entity.metadata = [0]
    bot.entity.effects = {}
    bot.entity.onGround = true
  }
  actor.entity.id = 7
  actor.quickBarSlot = 0
  const other = { metadata: [0], effects: {} }
  observer.entities = { 7: other }
  actor.setQuickBarSlot = step => {
    actor.quickBarSlot = step
    actor.entity.effects = step === 1 ? { 13: { duration: -1, amplifier: 1 } } : {}
    actor.entity.metadata[0] = step === 1 ? 32 : 0
    other.metadata[0] = 32
  }
  for (const step of [1, 2]) {
    const reply = await controller.request(request('potion', { ...target, step }))
    assert.deepEqual(reply.result, {
      actor: step === 1 ? { duration: -1, amplifier: 1 } : null, actor_flag: step === 1,
      observer: null, observer_flag: true, observer_clear: true
    })
  }
})

test('permission messages check both recipients and retain no unrelated text', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  for (const bot of [actor, observer]) bot.entity.onGround = true
  actor.entity.id = 7
  actor.quickBarSlot = 0
  observer.entities = { 7: {} }
  actor.setQuickBarSlot = slot => {
    actor.quickBarSlot = slot
    actor.emit('messagestr', 'irrelevant')
    actor.emit('messagestr', slot === 1 ? 'Probe node yes' : 'Probe node no')
    if (slot === 2) observer.emit('messagestr', 'Probe node private')
  }
  for (const step of [1, 2, 3]) {
    const reply = await controller.request(request('permission', { ...target, step }))
    assert.deepEqual(reply.result, { actor: [step === 1 ? 'yes' : 'no'], observer: step === 2 ? ['other'] : [] })
    for (const bot of [actor, observer]) assert.equal(bot.listenerCount('messagestr'), 0)
  }
  assert.equal((await controller.request(request('permission', { ...target, step: 0 }))).ok, false)
})

test('read armor in boots-to-helmet order on each client independently', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  for (const bot of [actor, observer]) bot.entity.onGround = true
  actor.entity.id = 7
  actor.quickBarSlot = 0
  actor.QUICK_BAR_START = 36
  actor.inventory = { slots: {} }
  actor.getEquipmentDestSlot = slot => ({ feet: 8, legs: 7, torso: 6, head: 5 })[slot]
  const equipment = []
  observer.entities = { 7: { equipment } }
  actor.setQuickBarSlot = slot => {
    actor.quickBarSlot = slot
    equipment[2] = actor.inventory.slots[8] = { name: 'diamond_boots', count: 1 }
    equipment[3] = { name: 'diamond_leggings', count: 1 }
    actor.inventory.slots[6] = { name: 'diamond_chestplate', count: 1 }
    equipment[5] = { name: 'private', count: 1 }
    actor.inventory.slots[5] = { name: 'diamond_helmet', count: 1 }
  }
  const before = { storage: {}, off: 'air' }
  controller.sleep = async () => {}
  const reply = await controller.request(request('storage', { ...target, before, armor: true }))
  assert.deepEqual(reply.result.armor, ['boots', 'air', 'chestplate', 'helmet'])
  assert.deepEqual(reply.result.observer_armor, ['boots', 'leggings', 'air', 'other'])
})

test('indexed writes begin with empty storage and compare remote hands', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  for (const bot of [actor, observer]) bot.entity.onGround = true
  actor.entity.id = 7
  actor.quickBarSlot = 0
  actor.QUICK_BAR_START = 36
  actor.inventory = { slots: {} }
  observer.entities = { 7: { equipment: [null, null] } }
  actor.setQuickBarSlot = slot => {
    actor.quickBarSlot = slot
    actor.inventory.slots[17] = { name: 'stick', count: 64 }
  }
  const before = { storage: {}, off: 'air' }
  const waits = []
  controller.sleep = async ms => { waits.push(ms) }
  const reply = await controller.request(request('storage', { ...target, before }))
  assert.deepEqual(waits, [500, 1050, 350])
  assert.deepEqual(reply.result, {
    actor: { storage: { 17: 'stick x64' }, off: 'air' },
    actor_hand: 'air', observer: 'air', observer_off: 'air'
  })
  actor.quickBarSlot = 0
  actor.inventory.slots = {}
  waits.length = 0
  const paced = await controller.request(request('storage', { ...target, before, paced: true }))
  assert.deepEqual(paced.result, reply.result)
  assert.deepEqual(waits, [500, 4850, 350])
})

test('personal inventory waits for the requested mode and rejects a later switch', async () => {
  for (const expected of ['creative', 'survival']) {
    for (const change of [false, true]) {
      const { controller, bots: [actor, observer] } = await fixture(false, false)
      for (const bot of [actor, observer]) bot.entity.onGround = true
      actor.entity.id = 7
      actor.quickBarSlot = 0
      actor.QUICK_BAR_START = 36
      actor.inventory = { slots: {} }
      actor.heldItem = null
      observer.entities = { 7: { equipment: [null, null] } }
      const other = expected === 'survival' ? 'creative' : 'survival'
      actor.game = { gameMode: other }
      controller.sleep = async ms => {
        if (ms === 50) actor.game.gameMode = expected
      }
      actor.setQuickBarSlot = slot => {
        assert.equal(actor.game.gameMode, expected)
        actor.quickBarSlot = slot
        if (change) actor.game.gameMode = other
      }
      const before = { storage: {}, off: 'air' }
      const reply = await controller.request(request('storage', { ...target, before, gameMode: expected }))
      assert.equal(actor.quickBarSlot, 1)
      assert.equal(reply.ok, !change)
    }
  }
})

test('cursor observation tracks each client and removes the packet listeners', async () => {
  class Item {
    constructor (name, count) {
      this.name = name
      this.count = count
    }

    static fromNotch (data) { return data ? new Item(data.name, data.count) : null }
  }
  for (const mode of ['actor', 'observer', 'clear', 'failure', 'occupied']) {
    const { controller, bots: [actor, observer] } = await fixture(false, false)
    for (const bot of [actor, observer]) bot.entity.onGround = true
    actor.entity.id = 7
    actor.quickBarSlot = 0
    actor.QUICK_BAR_START = 36
    actor.inventory = { slots: { 37: new Item('diamond', 3) } }
    actor.heldItem = null
    observer.entities = { 7: { equipment: [null, null] } }
    observer.inventory = { selectedItem: mode === 'occupied' ? new Item('stick', 1) : null }
    actor.setQuickBarSlot = slot => {
      actor.quickBarSlot = slot
      actor.heldItem = observer.entities[7].equipment[0] = actor.inventory.slots[37]
      if (mode === 'failure') throw new Error('selection failed')
      const recipient = mode === 'observer' ? observer : actor
      recipient._client.emit('set_cursor_item', { contents: { name: 'stick', count: 5 } })
      if (mode === 'clear') recipient._client.emit('set_cursor_item', { contents: null })
    }
    const before = { storage: { 1: 'diamond x3' }, off: 'air' }
    const reply = await controller.request(request('storage', { ...target, before, cursor: true }))
    for (const bot of [actor, observer]) assert.equal(bot._client.listenerCount('set_cursor_item'), 0)
    if (mode === 'failure' || mode === 'occupied') {
      assert.equal(reply.ok, false)
      if (mode === 'occupied') assert.equal(actor.quickBarSlot, 0)
    } else {
      assert.equal(reply.result.actor_cursor, mode === 'actor' ? 'stick x5' : 'air')
      assert.equal(reply.result.observer_cursor, mode === 'observer' ? 'stick x5' : 'air')
    }
  }
})

test('storage maps the hotbar and checks the observer equipment independently', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  for (const bot of [actor, observer]) bot.entity.onGround = true
  actor.entity.id = 7
  actor.quickBarSlot = 0
  actor.QUICK_BAR_START = 36
  const item = (name, count) => ({ name, count })
  actor.inventory = { slots: { 37: item('diamond', 3), 9: item('stick', 1), 45: item('diamond', 4) } }
  actor.heldItem = null
  observer.entities = { 7: { equipment: [null, item('diamond', 4)] } }
  actor.setQuickBarSlot = slot => {
    actor.quickBarSlot = slot
    actor.inventory.slots[37] = actor.heldItem = item('diamond', 2)
    observer.entities[7].equipment[0] = item('diamond', 3)
  }
  const before = { storage: { 1: 'diamond x3', 9: 'stick x1' }, off: 'diamond x4' }
  const reply = await controller.request(request('storage', { ...target, before }))
  assert.deepEqual(reply.result, {
    actor: { storage: { 1: 'diamond x2', 9: 'stick x1' }, off: 'diamond x4' },
    actor_hand: 'diamond x2', observer: 'diamond x3', observer_off: 'diamond x4'
  })
  assert.equal((await controller.request(request('storage', target))).ok, false)
})

test('empty slot reads include a change from one to two without equipment', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  for (const bot of [actor, observer]) bot.entity.onGround = true
  actor.entity.id = 7
  actor.quickBarSlot = 0
  actor.QUICK_BAR_START = 36
  actor.inventory = { slots: {} }
  actor.heldItem = null
  observer.entities = { 7: {} }
  actor.setQuickBarSlot = slot => { actor.quickBarSlot = slot }
  for (const slot of [1, 2, 0]) {
    const response = await controller.request(request('alternate-slot', { ...target, slot, first: slot === 1, empty: true }))
    assert.deepEqual(response.result, { actor: 'air', observer: 'air' })
  }
  const delays = []
  controller.sleep = async delay => { delays.push(delay) }
  for (const sample of [1, 2, 3]) {
    const input = { ...target, slot: sample % 3, sample, first: sample === 1, empty: true }
    assert.equal((await controller.request(request('alternate-slot', input))).ok, true)
  }
  assert.deepEqual(delays, [350, 124, 137, 150])
  const invalid = { ...target, slot: 1, sample: 2, first: true, empty: true }
  assert.equal((await controller.request(request('alternate-slot', invalid))).ok, false)
})

test('a slot snapshot waits for observer delivery and forwards one selection', async () => {
  const { controller, actor, observer } = await hotbarFixture()
  for (const bot of [actor, observer]) bot.entity.onGround = true
  const sent = []
  const original = actor._client.write = (type, packet) => sent.push([type, packet.slotId])
  actor.setQuickBarSlot = slot => {
    actor._client.write('held_item_slot', { slotId: slot })
    actor.quickBarSlot = slot
    actor.heldItem = actor.inventory.slots[36 + slot]
  }
  // Deliver the new hand only after the initial sample.
  const delays = []
  controller.sleep = async ms => { delays.push(ms) }
  let settled = 0
  const waitUntil = controller.waitUntil.bind(controller)
  controller.waitUntil = async (ready, ms, message) => {
    if (ms === 5000) {
      assert.equal(ready(), false)
      observer.entities[5].heldItem = actor.heldItem
      settled++
    }
    await waitUntil(ready, ms, message)
  }
  for (const sample of [1, 2, 959, 960]) {
    const slot = sample % 2
    const input = { ...target, slot, first: sample === 1, empty: false, sample }
    const view = await controller.request(request('snapshot-slot', input))
    const name = slot ? 'diamond' : 'stick'
    assert.deepEqual(view.result, { actor: name, observer: name })
    assert.equal(actor._client.write, original)
    assert.equal(actor._client.listenerCount('held_item_slot'), 0)
  }
  assert.equal(settled, 4)
  assert.deepEqual(delays, [600, ...[1, 2, 959, 960].map(n => 111 + (n * 13) % 47)])
  assert.deepEqual(sent, [1, 0, 1, 0].map(slot => ['held_item_slot', slot]))
  for (const sample of [0, -1, 2, 961, null]) {
    const invalid = { ...target, slot: 1, first: true, empty: false, sample }
    assert.equal((await controller.request(request('snapshot-slot', invalid))).ok, false)
  }
  assert.equal(sent.length, 4)
})

test('a slot snapshot rejects missing, duplicate and corrected inputs and cleans up', async () => {
  for (const mode of ['missing', 'duplicate', 'correction']) {
    const { controller, actor, observer } = await hotbarFixture()
    for (const bot of [actor, observer]) bot.entity.onGround = true
    const original = actor._client.write = () => {}
    const select = actor.setQuickBarSlot
    actor.setQuickBarSlot = slot => {
      select(slot)
      if (mode !== 'missing') actor._client.write('held_item_slot', { slotId: slot })
      if (mode === 'duplicate') actor._client.write('held_item_slot', { slotId: slot })
      if (mode === 'correction') actor._client.emit('held_item_slot', { slot })
    }
    const input = { ...target, slot: 1, first: true, empty: false, sample: 1 }
    await assert.rejects(controller.snapshotSlot(input), /Unexpected input/)
    assert.equal(actor._client.write, original)
    assert.equal(actor._client.listenerCount('held_item_slot'), 0)
  }
})

test('alternating slots compare the held item on each client', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  for (const bot of [actor, observer]) bot.entity.onGround = true
  const stick = { name: 'stick' }
  const diamond = { name: 'diamond' }
  actor.entity.id = 7
  actor.quickBarSlot = 0
  actor.QUICK_BAR_START = 36
  actor.inventory = { slots: { 36: stick, 37: diamond } }
  actor.heldItem = stick
  observer.entities = { 7: { heldItem: stick } }
  actor.setQuickBarSlot = slot => {
    actor.quickBarSlot = slot
    actor.heldItem = actor.inventory.slots[36 + slot]
    observer.entities[7].heldItem = diamond
  }
  for (const slot of [1, 0]) {
    const response = await controller.request(request('alternate-slot', { ...target, slot, first: slot === 1 }))
    assert.deepEqual(response.result, { actor: slot ? 'diamond' : 'stick', observer: 'diamond' })
  }
  const invalid = await controller.request(request('alternate-slot', { ...target, slot: 0, first: false }))
  assert.equal(invalid.ok, false)
})

for (const update of [true, false]) {
  test('experience records packet delivery and other player isolation ' + update, async () => {
    const { controller, bots: [actor, observer] } = await fixture(false, false)
    for (const bot of [actor, observer]) bot.experience = { level: null, progress: null, points: null }
    actor.quickBarSlot = 0
    actor.setQuickBarSlot = slot => {
      actor.quickBarSlot = slot
      if (update) {
        actor.experience = { level: 2, progress: 3 / 11, points: 19 }
        actor.emit('experience')
      } else {
        observer.experience = { level: 2, progress: 0, points: 16 }
        observer.emit('experience')
        observer.experience = { level: 0, progress: 0, points: 0 }
        observer.emit('experience')
      }
    }
    const reply = await controller.request(request('experience', target))
    assert.deepEqual(reply.result, {
      actor: update ? { level: 2, progress: 273, points: 19 } : null, observer_clear: update
    })
    for (const bot of [actor, observer]) assert.equal(bot.listenerCount('experience'), 0)
  })
}

for (const [name, dx, dz] of [['start', 0, 0], ['requested', 3, 0], ['redirected', 2, -1]]) {
  test('compare both client positions after teleport to ' + name, async () => {
    const { controller, bots: [actor, observer] } = await fixture(false, false)
    actor.entity.id = 7
    actor.quickBarSlot = 0
    observer.entities = { 7: { position: actor.entity.position.clone() } }
    actor.setQuickBarSlot = slot => {
      actor.quickBarSlot = slot
      actor.entity.position = actor.entity.position.offset(dx, 0, dz)
      if (name !== 'requested') observer.entities[7].position = actor.entity.position.clone()
    }
    const reply = await controller.request(request('teleport', target))
    assert.deepEqual(reply.result, { actor: name, observer: name === 'requested' ? 'start' : name, bob: 'bob' })
  })
}

test('deposit sends a second click on the empty neighboring slot', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  actor.entity.id = 7
  actor.quickBarSlot = 0
  actor.inventory = {
    id: 0,
    slots: {},
    selectedItem: { name: 'diamond', type: 1012, count: 5 },
    acceptClick (click) {
      assert.equal(click.slot, 37)
      this.slots[37] = this.selectedItem
      this.selectedItem = null
    }
  }
  actor._client.emit('window_items', { windowId: 0, stateId: 11 })
  observer.entities = { 7: { equipment: [null] } }
  actor._client.write = (name, packet) => {
    assert.equal(name, 'window_click')
    assert.equal(packet.slot, 37)
    assert.equal(packet.stateId, 11)
    assert.equal(packet.cursorItem, null)
    assert.equal(packet.changedSlots[0].item.itemCount, 5)
  }
  const reply = await controller.request(request('inventory-deposit'))
  assert.deepEqual(reply.result.second, { item: 'diamond', count: 5 })
  assert.equal(reply.result.carried.count, 0)
  assert.equal((await controller.request(request('inventory-deposit'))).ok, false)
})

for (const [right, cancel] of [[false, false], [true, false], [false, true]]) {
  test('inventory pickup records the predicted and corrected cursor, right=' + right + ', cancel=' + cancel, async () => {
    const { controller, bots: [actor, observer] } = await fixture(false, false)
    class Stack {
      constructor (count) {
        this.count = count
        this.name = 'diamond'
        this.type = 1012
      }
      static fromNotch (contents) { return contents.itemCount ? new Stack(contents.itemCount) : null }
    }
    actor.game.gameMode = 'survival'
    actor.entity.id = 7
    actor.quickBarSlot = 0
    actor.QUICK_BAR_START = 36
    actor.heldItem = new Stack(5)
    observer.entities = { 7: { equipment: [new Stack(5)] } }
    actor.inventory = {
      id: 0,
      slots: { 36: actor.heldItem },
      acceptClick (click) {
        assert.equal(click.slot, 36)
        assert.equal(click.mouseButton, right ? 1 : 0)
        this.slots[36] = right ? new Stack(2) : null
        this.selectedItem = new Stack(right ? 3 : 5)
      }
    }
    actor._client.emit('window_items', { windowId: 0, stateId: 8 })
    actor._client.emit('set_slot', { windowId: 0, stateId: 9 })
    actor._client.emit('set_slot', { windowId: 1, stateId: 10 })
    actor._client.write = (name, packet) => {
      assert.equal(name, 'window_click')
      assert.equal(packet.stateId, 9)
      assert.equal(packet.cursorItem.itemCount, right ? 3 : 5)
      if (right) assert.equal(packet.changedSlots[0].item.itemCount, 2)
      else assert.equal(packet.changedSlots[0].item, null)
      if (cancel) {
        actor.inventory.slots[36] = new Stack(5)
        actor._client.emit('set_cursor_item', { contents: { itemCount: 0 } })
      }
      observer.entities[7].equipment[0] = actor.inventory.slots[36]
    }
    const reply = await controller.request(request('inventory-click', { ...target, right }))
    assert.equal(reply.ok, true, reply.error)
    assert.equal(reply.result.actor.count, cancel ? 5 : right ? 2 : 0)
    assert.equal(reply.result.carried.count, cancel ? 0 : right ? 3 : 5)
    assert.deepEqual(reply.result.actor, reply.result.observer)
    assert.equal(actor._client.listenerCount('set_cursor_item'), 0)
  })
}

async function arrivalFixture (wrongId = false, duplicate = false) {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  actor.entity.id = 7
  observer.entities = { 7: { position: actor.entity.position.clone() } }
  controller.sleep = async () => {}
  const writes = []
  const write = function (name, packet) {
    assert.equal(this, actor._client)
    writes.push(name === 'teleport_confirm' ? 'ack' : packet.command)
  }
  actor._client.serializer = { writable: true }
  actor._client.write = write
  actor.chat = text => {
    actor._client.write('chat_command', { command: text.slice(1) })
    if (text === '/rptcheck Move 1') {
      actor.emit('messagestr', 'Probe reply move')
      actor.entity.position = actor.entity.position.offset(3, 0, 0)
      observer.entities[7].position = actor.entity.position.clone()
      actor._client.emit('position', { teleportId: 39 })
      actor._client.write('teleport_confirm', { teleportId: wrongId ? 38 : 39 })
      actor.emit('forcedMove')
      if (duplicate) actor.emit('forcedMove')
    } else if (text === '/rptcheck Blue 8') actor.emit('messagestr', 'Probe reply blue')
    else observer.emit('messagestr', 'Probe reply private message')
  }
  function cleaned () {
    assert.equal(actor._client.write, write)
    assert.equal(actor._client.listenerCount('position'), 0)
    assert.equal(actor.listenerCount('forcedMove'), 0)
    assert.equal(actor.listenerCount('messagestr') + observer.listenerCount('messagestr'), 0)
  }
  return { controller, writes, cleaned }
}

for (const pending of [false, true]) {
  test('observe arrival command writes and the normal confirmation, pending=' + pending, async () => {
    const { controller, writes, cleaned } = await arrivalFixture()
    const reply = await controller.request(request('arrival', { ...target, pending }))
    const middle = pending ? ['rptcheck Green 7', 'ack'] : ['ack', 'rptcheck Green 7']
    assert.deepEqual(writes, ['rptcheck Move 1', ...middle, 'rptcheck Blue 8'])
    assert.deepEqual(reply.result, {
      order: pending ? ['move', 'green', 'ack', 'blue'] : ['move', 'ack', 'green', 'blue'],
      actor: ['move', 'blue'], observer: ['other']
    })
    cleaned()
  })
}

test('an unrelated confirmation cannot satisfy the arrival control', async () => {
  const { controller, cleaned } = await arrivalFixture(true)
  const result = await controller.arrival({ ...target, pending: true })
  assert.deepEqual(result.order, ['move', 'green', 'other', 'blue'])
  cleaned()
})

test('duplicate forced movement invalidates arrival and removes listeners', async () => {
  const { controller, cleaned } = await arrivalFixture(false, true)
  await assert.rejects(controller.arrival({ ...target, pending: false }), /Unstable teleport/)
  cleaned()
})

for (const alias of [false, true]) {
  test('send one plugin command and isolate observed replies, alias=' + alias, async () => {
    const { controller, bots: [actor, observer] } = await fixture(false, false)
    const sent = []
    actor.chat = text => {
      sent.push(text)
      actor.emit('messagestr', 'unrelated')
      actor.emit('messagestr', 'Probe reply green')
      observer.emit('messagestr', 'Probe reply blue')
      actor.emit('messagestr', 'Probe reply private data')
    }
    const reply = await controller.request(request('player-command', { ...target, alias }))
    assert.deepEqual(reply.result, { actor: ['green', 'other'], observer: ['blue'] })
    assert.deepEqual(sent, [alias ? '/rptalias Green 7' : '/rptcheck Green 7'])
    assert.equal(actor.listenerCount('messagestr') + observer.listenerCount('messagestr'), 0)
  })
}

for (const [name, code] of [['creative', 1], ['survival', 0], ['adventure', 2]]) {
  test(`read the game mode from both the actor and the remote list for ${name}`, async () => {
    const { controller, bots: [actor, observer] } = await fixture(false, false)
    actor.quickBarSlot = 0
    observer.players = { Alice: { gamemode: 1 } }
    actor.setQuickBarSlot = slot => {
      actor.quickBarSlot = slot
      actor.game.gameMode = name
      observer.players.Alice.gamemode = code
    }
    const reply = await controller.request(request('change-mode', target))
    assert.deepEqual(reply.result, { actor: name, observer: name, bob: 'creative' })
    assert.equal(actor.quickBarSlot, 1)
  })
}

test('require the game mode platform before changing slots', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  actor.quickBarSlot = 0
  observer.players = { Alice: { gamemode: 1 } }
  observer.block = 'air'
  controller.waitUntil = async predicate => {
    assert.equal(predicate(), false)
    observer.block = 'stone'
    assert.equal(predicate(), true)
  }
  actor.setQuickBarSlot = slot => { actor.quickBarSlot = slot }
  assert.equal((await controller.request(request('change-mode', target))).ok, true)
})

for (const mode of ['allow', 'stack', 'cancel', 'replace']) {
  test(`drop key debits the local stack before the server can correct it, mode=${mode}`, async () => {
    const { controller, bots: [actor, observer] } = await fixture(false, false)
    class Item {
      constructor (type, count) {
        this.type = type
        this.name = type
        this.count = count
      }
    }
    const initial = new Item('diamond', 3)
    actor.entity.id = 1
    actor.quickBarSlot = 0
    actor.QUICK_BAR_START = 36
    actor.heldItem = initial
    actor.inventory = {
      updateSlot: (index, item) => {
        assert.equal(index, 36)
        actor.heldItem = item
      }
    }
    actor.entities = {}
    observer.entities = { 1: { equipment: [initial] } }
    actor._client.write = (name, packet) => {
      assert.equal(name, 'block_dig')
      assert.equal(packet.status, mode === 'stack' ? 4 : 5)
      assert.equal(actor.heldItem?.count ?? 0, mode === 'stack' ? 0 : 2)
      if (mode === 'cancel') {
        actor.inventory.updateSlot(36, initial)
        return
      }
      observer.entities[1].equipment[0] = actor.heldItem
      for (const bot of [actor, observer]) {
        const entity = {
          id: 42,
          name: 'item',
          position: point,
          getDroppedItem: () => mode === 'replace' ? new Item('emerald', 2) : new Item('diamond', mode === 'stack' ? 3 : 1)
        }
        bot.entities[42] = entity
        bot.emit('entitySpawn', entity)
      }
    }
    const reply = await controller.request(request('drop', { ...target, stack: mode === 'stack' }))
    assert.ok(reply.ok, reply.error)
    assert.ok(reply.result.same_entities)
    for (const view of reply.result.clients) {
      assert.equal(view.spawned, mode === 'cancel' ? 0 : 1)
      assert.equal(view.hand.count, mode === 'cancel' ? 3 : mode === 'stack' ? 0 : 2)
      assert.equal(view.drops[0]?.item, mode === 'cancel' ? undefined : mode === 'replace' ? 'emerald' : 'diamond')
    }
    assert.equal(actor.listenerCount('entitySpawn') + observer.listenerCount('entitySpawn'), 0)
  })
}

for (const chest of [true, false]) {
  test(`Alice disconnects while Bob watches, chest=${chest}`, async () => {
    const { controller, bots: [alice, bob] } = await fixture(false, false)
    alice.players = { Bob: {} }
    bob.players = { Alice: { username: 'Alice' }, Bob: {} }
    if (chest) {
      alice.currentWindow = { slots: [] }
      controller.chestAttempt = { bot: alice, player: 'Alice', opened: alice.currentWindow }
    }
    alice.end = () => {
      alice.emit('end')
      const player = bob.players.Alice
      delete bob.players.Alice
      bob.emit('playerLeft', player)
    }
    const { result } = await controller.request(request('disconnect', { chest }))
    assert.deepEqual(result, { ended: true, seen: true, chest })
    assert.equal(bob.listenerCount('playerLeft'), 0)
    assert.deepEqual(controller.bots, [bob])
    bob.emit('end')
    assert.throws(() => controller.check(), /Bob end/)
  })
}

for (const [label, correct, broadcast, actor, observer] of [
  ['allow', false, true, 'air', 'air'],
  ['cancel', true, false, 'stone', 'stone'],
  ['missing correction', false, false, 'air', 'stone'],
  ['observer desync', true, true, 'stone', 'air']
]) {
  test(label + ' uses independent client replicas', async () => {
    const { controller, bots, packets } = await fixture(correct, broadcast)
    const response = await controller.request(request('break', target))
    assert.deepEqual(response, { id: 1, ok: true, result: { actor, observer } })
    assert.deepEqual(packets, [{
      name: 'block_dig', packet: { status: 0, face: 3, location: point, sequence: 9 }
    }])
    assert.equal(bots[0]._client.listenerCount('acknowledge_player_digging'), 0)
    await controller.request(request('quit'))
    assert.ok(bots.every(bot => bot.ended))
  })
}

for (const accept of [false, true]) {
  test(`placement against the south face, accepted=${accept}`, async () => {
    const { controller, bots: [actor, observer] } = await fixture(false, false)
    const placed = point.offset(0, 0, 1)
    for (const bot of [actor, observer]) {
      bot.target = 'air'
      bot.blockAt = pos => pos.equals(point) ? { name: 'stone' } : pos.equals(placed) && { name: bot.target }
    }
    actor.heldItem = { name: 'dirt', count: 8 }
    actor.registry = { blocksByName: { dirt: { defaultState: 26 } } }
    actor._updateBlockState = (pos, state) => {
      assert.ok(pos.equals(placed))
      assert.equal(state, 26)
      actor.target = 'dirt'
    }
    const sent = []
    actor._client.write = (type, packet) => {
      sent.push({ type, packet })
      queueMicrotask(() => {
        if (accept) observer.target = 'dirt'
        else actor.target = 'air'
        actor._client.emit('acknowledge_player_digging', { sequenceId: packet.sequence })
      })
    }
    const expected = accept ? 'dirt' : 'air'
    assert.deepEqual(await controller.placeBlock(target), { actor: expected, observer: expected })
    assert.equal(sent.length, 1)
    assert.equal(sent[0].type, 'block_place')
    assert.equal(sent[0].packet.direction, 3)
    assert.equal(sent[0].packet.hand, 'main_hand')
    assert.equal(sent[0].packet.sequence, 9)
    assert.equal(actor._client.listenerCount('acknowledge_player_digging'), 0)
  })
}

test('invalid or disconnected client does not produce evidence', async () => {
  const { controller, bots, packets } = await fixture(false, false)
  assert.equal((await controller.request('bad')).ok, false)
  assert.equal((await controller.request(request('break', {}))).ok, false)
  bots[1].emit('end', 'disconnect')
  const response = await controller.request(request('break', target))
  assert.equal(response.ok, false)
  assert.match(response.error, /Bob end/)
  assert.equal(packets.length, 0)
})

test('reject invalid ports before creating clients', async () => {
  const controller = new Controller(() => { throw new Error('unexpected client') })
  assert.match((await controller.request(request('join', { port: 0 }))).error, /port/)
})

test('physics runs also sample a separate stone at the fifth offset', async () => {
  const { controller, bots } = await fixture(false, true)
  for (const bot of bots) {
    const anchor = bot.blockAt
    bot.blockAt = pos => pos.equals(point) ? anchor(pos) : { name: pos.equals(point.offset(3, 0, 1)) ? 'stone' : 'air' }
  }
  const { result } = await controller.request(request('break-write-control', target))
  assert.deepEqual(result.alice, ['air', 'air', 'air', 'air', 'stone'])
  assert.deepEqual(result.bob, result.alice)
})

test('writes are read at four independent offsets on both clients', async () => {
  const { controller, bots } = await fixture(false, true)
  const names = ['stone', 'ender_chest', 'chest', 'barrel']
  bots.forEach((bot, i) => {
    const original = bot.blockAt
    bot.blockAt = position => {
      const index = [-1, 1, 2, 4].findIndex(dx => point.offset(dx, 0, 1).equals(position))
      if (index < 0) return original(position)
      return { name: i && index === 1 ? 'air' : names[index] }
    }
  })
  const { result } = await controller.request(request('break-write', target))
  assert.deepEqual(result.alice, names)
  assert.deepEqual(result.bob, ['stone', 'air', 'chest', 'barrel'])
  assert.equal(result.actor, 'air')
})

for (const [prefix, cancel] of [['ender', false], ['ender', true], ['chest', false], ['chest', true]]) {
  const type = prefix === 'ender' ? 'ender_chest' : 'chest'
  test(`two users open and close one ${type} independently, denial=${cancel}`, async () => {
    const { controller, bots } = await fixture(false, false)
    const actions = []
    bots.forEach((bot, i) => {
      bot.block = 'air'
      bot.blockAt = pos => pos.equals(point.offset(0, -1, 0)) ? { name: 'stone' } : { name: bot.block }
      if (!i) bot.heldItem = { name: type }
      bot.setQuickBarSlot = slot => {
        assert.equal(slot, 1)
        bot.heldItem = null
      }
      bot.currentWindow = null
      bot.closeWindow = async window => {
        assert.equal(window, bot.currentWindow)
        actions.push('close ' + i)
        bot.currentWindow = null
      }
      bot._client.write = (name, packet) => {
        assert.equal(name, 'block_place')
        assert.equal(packet.hand, 'main_hand')
        if (packet.direction === 1) {
          assert.equal(i, 0)
          assert.ok(packet.location.equals(point.offset(0, -1, 0)))
          for (const player of bots) player.block = type
          return
        }
        assert.equal(packet.direction, i ? 5 : 3)
        assert.ok(packet.location.equals(point))
        actions.push('open ' + i)
        if (!cancel || i) {
          const slots = Array(63).fill(null)
          if (prefix === 'ender') slots[0] = i ? { name: 'emerald', count: 3 } : { name: 'diamond', count: 2 }
          slots[27] = { name: 'stick', count: 1 }
          bot.currentWindow = { slots, inventoryStart: 27 }
          bot.emit('windowOpen', bot.currentWindow)
        }
        bot._client.emit('acknowledge_player_digging', { sequenceId: packet.sequence })
      }
    })
    assert.ok((await controller.request(request(prefix + '-place', target))).ok)
    const clients = []
    for (const [i, player] of ['Alice', 'Bob'].entries()) {
      const open = await controller.request(request(prefix + '-open', { player, ...target }))
      assert.ok(open.ok, open.error)
      clients.push(open.result)
      assert.equal(!!bots[i].currentWindow, !cancel || i === 1)
      assert.ok((await controller.request(request(prefix + '-close', { player }))).ok)
    }
    assert.deepEqual(actions, cancel ? ['open 0', 'open 1', 'close 1'] : ['open 0', 'close 0', 'open 1', 'close 1'])
    assert.deepEqual(clients.map(x => x.item), prefix === 'ender' ? [cancel ? 'air' : 'diamond', 'emerald'] : ['air', 'air'])
    assert.ok(clients.every(x => x.rest_empty && x.other_closed))
    assert.ok(bots.every(bot => bot.listenerCount('windowOpen') === 0))
  })
}

for (const flags of [0, 2, 8]) {
  test(`only the observer sneak flag counts, shared flags ${flags}`, async () => {
    const { controller, bots: [actor, observer] } = await fixture(false, false)
    actor.entity.id = 5
    observer.entities = { 5: { metadata: [0] } }
    let held = false
    actor.getControlState = () => held
    actor.setControlState = (key, value) => {
      assert.equal(key, 'sneak')
      held = value
      observer.entities[5].metadata[0] = flags
    }
    const { result } = await controller.request(request('sneak', { ...point, material: 'stone' }))
    assert.deepEqual(result, { actor_input: true, observer: flags === 2 })
  })
}

test('the observer can see the right item but the wrong amount', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  actor.entity.id = 5
  const stick = { name: 'stick', count: 3 }
  const diamond = { name: 'diamond', count: 1 }
  actor.heldItem = stick
  actor.inventory = { slots: { 45: diamond } }
  observer.entities = { 5: { equipment: [stick, diamond] } }
  actor._client.write = () => {
    actor.heldItem = diamond
    actor.inventory.slots[45] = stick
    observer.entities[5].equipment = [diamond, { name: 'stick', count: 1 }]
  }
  const { result } = await controller.request(request('swap-tagged'))
  assert.deepEqual(result.actor, result.observer)
  assert.equal(result.actor_amounts, true)
  assert.equal(result.observer_amounts, false)
})

test('swap uses the 26.3 action and never guesses a remote equipment update', async () => {
  const { controller, bots: [actor, observer] } = await fixture(false, false)
  actor.entity.id = 5
  actor.heldItem = { name: 'stick' }
  actor.inventory = { slots: { 45: { name: 'diamond' } } }
  observer.entities = { 5: { equipment: [{ name: 'stick' }, { name: 'diamond' }] } }
  const sent = []
  actor._client.write = (type, packet) => {
    sent.push({ type, packet })
    actor.heldItem = { name: 'emerald' }
    actor.inventory.slots[45] = null
  }
  const result = await controller.request(request('swap-hands'))
  assert.deepEqual(sent, [{ type: 'block_dig', packet: { status: 7, location: new Vec3(0, 0, 0), face: 0, sequence: 0 } }])
  assert.deepEqual(result.result, { actor: ['emerald', 'air'], observer: ['stick', 'diamond'] })
})

for (const [cancelled, update, selected, seen] of [
  [false, true, 1, 'diamond'],
  [true, false, 0, 'stick'],
  [false, false, 1, 'stick']
]) {
  test(`hotbar selection and independent equipment, cancel=${cancelled} update=${update}`, async () => {
    const { controller, bots: [actor, observer] } = await fixture(false, false)
    actor.entity.id = 5
    actor.QUICK_BAR_START = 36
    actor.quickBarSlot = 0
    actor.inventory = { slots: { 36: { name: 'stick' }, 37: { name: 'diamond' } } }
    actor.heldItem = actor.inventory.slots[36]
    observer.entities = { 5: { heldItem: { name: 'stick' } } }
    actor.setQuickBarSlot = slot => {
      assert.equal(slot, 1)
      actor.quickBarSlot = cancelled ? 0 : 1
      actor.heldItem = actor.inventory.slots[36 + actor.quickBarSlot]
      if (cancelled) actor._client.emit('held_item_slot', { slot: 0 })
      if (update) observer.entities[5].heldItem = { name: 'diamond' }
    }
    const result = await controller.selectSlot()
    assert.deepEqual(result, {
      actor: cancelled ? 'stick' : 'diamond', selected, observer: seen, corrections: cancelled ? [0] : []
    })
    assert.equal(actor._client.listenerCount('held_item_slot'), 0)
  })
}
