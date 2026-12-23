'use strict'

const { createInterface } = require('node:readline')
const { setTimeout: delay } = require('node:timers/promises')
const { Vec3 } = require('vec3')

function createBot (options) {
  const registry = require('minecraft-data')('26.3')
  if (registry?.version.version !== 777 || !registry.supportFeature('playerActionHasChangeDestroyDirection')) {
    throw new Error('Missing 26.3 registry. Install the pinned dependencies and run npm run data.')
  }
  return require('mineflayer').createBot(options)
}

class Controller {
  constructor (factory = createBot, sleep = delay) {
    this.factory = factory
    this.sleep = sleep
    this.bots = []
    this.inventoryStates = new WeakMap()
  }

  check () {
    if (this.failure) throw this.failure
  }

  async waitUntil (ready, milliseconds, reason) {
    const deadline = performance.now() + milliseconds
    for (;;) {
      this.check()
      if (ready()) return
      if (performance.now() >= deadline) throw new Error(reason)
      await this.sleep(50)
    }
  }

  async join (port) {
    if (this.bots.length) throw new Error('Already connected')
    if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Invalid loopback port')
    const spawned = new Set()
    for (const username of ['Alice', 'Bob']) {
      const bot = this.factory({
        host: '127.0.0.1', port, username, auth: 'offline', version: '26.3', logErrors: false
      })
      this.bots.push(bot)
      const remember = packet => {
        if (packet.windowId === 0) this.inventoryStates.set(bot, packet.stateId)
      }
      bot._client.on('window_items', remember)
      bot._client.on('set_slot', remember)
      bot.once('spawn', () => spawned.add(username))
      for (const event of ['error', 'kicked', 'end', 'death']) {
        bot.on(event, info => {
          if (event === 'end' && bot === this.departing) return
          this.failure ??= new Error(username + ' ' + event + ': ' + (info?.message ?? info ?? ''))
        })
      }
    }
    await this.waitUntil(() => spawned.size === 2, 53000, 'Spawn timeout')
    return { players: [...spawned].sort() }
  }

  async disconnectAlice ({ chest }) {
    const [alice, bob] = this.bots
    if (!bob || typeof chest !== 'boolean') throw new Error('Both players required')
    await this.waitUntil(() => alice.players.Bob && bob.players.Alice && bob.players.Bob,
      10000, 'Both players must see each other before disconnect')
    if (chest !== !!alice.currentWindow || bob.currentWindow ||
        (chest && this.chestAttempt?.opened !== alice.currentWindow)) {
      throw new Error('Unexpected window before disconnect')
    }
    let ended = false
    let seen = false
    const left = player => { if (player.username === 'Alice') seen = true }
    bob.on('playerLeft', left)
    alice.once('end', () => { ended = true })
    this.departing = alice
    try {
      alice.end('Deliberate test disconnect')
      await this.waitUntil(() => ended && seen && !bob.players.Alice, 10000, 'Alice did not leave cleanly')
      await this.sleep(1000)
      this.check()
      if (!bob.players.Bob || bob.players.Alice || bob.currentWindow) throw new Error('Observer state changed')
      this.bots.shift()
      this.chestAttempt = null
      return { ended, seen, chest }
    } finally {
      bob.off('playerLeft', left)
    }
  }

  async breakBlock ({ x, y, z, material }, offsets = null) {
    if (this.bots.length !== 2) throw new Error('Join first')
    if (![x, y, z].every(Number.isSafeInteger) || material !== 'stone') throw new Error('Invalid stone fixture')
    const [actor, observer] = this.bots
    const target = new Vec3(x, y, z)
    const ready = (bot, pos) => bot.game.gameMode === 'creative' &&
      bot.entity.position.distanceTo(pos) < 0.6 && bot.blockAt(target)?.name === material
    await this.waitUntil(
      () => ready(actor, target.offset(0.5, -1, 3.5)) && ready(observer, target.offset(3.5, -1, 0.5)),
      10000, 'Both clients must see the prepared stone from their assigned positions'
    )
    await actor.lookAt(target.offset(0.5, 0.5, 0.5), true)
    await this.sleep(150)
    this.check()
    if (!actor.canDigBlock(actor.blockAt(target))) throw new Error('Target out of reach')

    // Mineflayer dig() also sends FINISH and predicts air on a timer. Creative
    // needs a single START. Predict before receiving any server correction.
    const sequence = actor._nextSequence()
    let acknowledged = false
    const ack = packet => { if (packet.sequenceId >= sequence) acknowledged = true }
    actor._client.on('acknowledge_player_digging', ack)
    try {
      actor._client.write('block_dig', { status: 0, location: target, face: 3, sequence })
      actor._updateBlockState(target, 0)
      actor.swingArm()
      await this.waitUntil(() => acknowledged, 5000, 'No acknowledgement of creative dig')
      // Sample after the acknowledgement and reject unstable replicas.
      const read = bot => {
        const name = bot.blockAt(target)?.name
        if (!name) throw new Error('Target chunk unloaded')
        return name
      }
      await this.sleep(650)
      const actorView = read(actor)
      const observerView = read(observer)
      const sample = bot => offsets.map(dx => {
        const block = bot.blockAt(target.offset(dx, 0, 1))
        if (!block) throw new Error('Sample chunk unloaded')
        return block.name
      })
      const row = () => ({ alice: sample(actor), bob: sample(observer) })
      const samples = offsets ? row() : null
      await this.sleep(250)
      this.check()
      if (read(actor) !== actorView || read(observer) !== observerView) {
        throw new Error('Client observations did not settle')
      }
      if (samples && JSON.stringify(samples) !== JSON.stringify(row())) throw new Error('Block writes did not settle')
      return { actor: actorView, observer: observerView, ...samples }
    } finally {
      actor._client.off('acknowledge_player_digging', ack)
    }
  }

  async placeBlock ({ x, y, z, material }) {
    if (this.bots.length !== 2) throw new Error('Join first')
    if (![x, y, z].every(Number.isSafeInteger) || material !== 'stone') throw new Error('Invalid placement fixture')
    const [actor, observer] = this.bots
    const support = new Vec3(x, y, z)
    const target = support.offset(0, 0, 1)
    const ready = (bot, offset) => bot.game.gameMode === 'creative' &&
      bot.entity.position.distanceTo(offset) < 0.6 &&
      bot.blockAt(support)?.name === 'stone' && bot.blockAt(target)?.name === 'air'
    await this.waitUntil(
      () => ready(actor, support.offset(0.5, -1, 3.5)) && ready(observer, support.offset(3.5, -1, 0.5)) &&
        actor.heldItem?.name === 'dirt' && actor.heldItem.count === 8,
      15000, 'Missing placement support, free space or dirt stack'
    )
    await actor.lookAt(support.offset(0.5, 0.5, 1), true)
    await this.sleep(150)
    this.check()
    const sequence = actor._nextSequence()
    let acknowledged = false
    const ack = packet => { if (packet.sequenceId >= sequence) acknowledged = true }
    actor._client.on('acknowledge_player_digging', ack)
    try {
      actor._client.write('block_place', {
        hand: 'main_hand', location: support, direction: 3, cursorX: 0.5, cursorY: 0.5,
        cursorZ: 1, insideBlock: false, worldBorderHit: false, sequence
      })
      actor._updateBlockState(target, actor.registry.blocksByName.dirt.defaultState)
      actor.swingArm()
      await this.waitUntil(() => acknowledged, 5000, 'No acknowledgement of placement')
      const read = () => {
        const view = { actor: actor.blockAt(target)?.name, observer: observer.blockAt(target)?.name }
        if (!view.actor || !view.observer) throw new Error('Placement chunk unloaded')
        return view
      }
      await this.sleep(650)
      const result = read()
      await this.sleep(350)
      this.check()
      if (JSON.stringify(result) !== JSON.stringify(read())) throw new Error('Placement did not settle')
      return result
    } finally {
      actor._client.off('acknowledge_player_digging', ack)
    }
  }

  async alternateSlot ({ x, y, z, material, slot, first, empty = false, sample = 0 }, snapshot = false) {
    const cycle = empty ? 3 : 2
    if (this.bots.length !== 2 || typeof empty !== 'boolean' || typeof first !== 'boolean' ||
        !Number.isSafeInteger(sample) || sample < 0 || sample > (snapshot ? 960 : 480) ||
        (sample > 0 && ((!empty && !snapshot) || sample % cycle !== slot || first !== (sample === 1))) ||
        !Number.isSafeInteger(slot) || slot < 0 || slot >= cycle ||
        ![x, y, z].every(Number.isSafeInteger) || material !== 'stone') throw new Error('Invalid selection fixture')
    const [actor, observer] = this.bots
    const target = new Vec3(x, y, z)
    const remote = () => observer.entities[actor.entity.id]
    if (first) {
      const ready = () => empty
        ? remote() && !actor.heldItem && !remote().heldItem &&
          [0, 1, 2].every(n => !actor.inventory.slots[actor.QUICK_BAR_START + n])
        : actor.inventory.slots[actor.QUICK_BAR_START + 1]?.name === 'diamond' &&
          actor.heldItem?.name === 'stick' && remote()?.heldItem?.name === 'stick'
      await this.waitUntil(() => this.bots.every(bot => bot.entity.onGround && bot.blockAt(target)?.name === material) &&
        actor.entity.position.distanceTo(target.offset(0.5, -1, 3.5)) < 0.08 &&
        observer.entity.position.distanceTo(target.offset(3.5, -1, 0.5)) < 0.08 && ready(),
        15000, 'Hotbar or starting positions not synchronized')
      await this.sleep(empty ? 350 : 600)
    }
    this.check()
    if (actor.quickBarSlot !== (slot + cycle - 1) % cycle) throw new Error('Unexpected selection before input')
    actor.setQuickBarSlot(slot)
    // Sweep the input timing on long runs. Python also waits for both tasks.
    const normalDelay = empty ? 237 : 250
    await this.sleep(sample ? 111 + (sample * 13) % 47 : normalDelay)
    this.check()
    if (!remote() || actor.quickBarSlot !== slot) throw new Error('Lost player or input')
    return { actor: actor.heldItem?.name ?? 'air', observer: remote().heldItem?.name ?? 'air' }
  }

  async snapshotSlot (input) {
    if (input.empty !== false || !Number.isSafeInteger(input.sample) || input.sample < 1 ||
        this.bots.length !== 2) throw new Error('Invalid slot snapshot')
    const [actor, observer] = this.bots
    const client = actor._client
    const write = client.write
    const sent = []
    const corrections = []
    const corrected = packet => corrections.push(packet.slot)
    const watch = () => observer.entities[actor.entity.id]?.heldItem?.name
    const item = input.slot === 1 ? 'diamond' : 'stick'
    const previous = input.slot === 1 ? 'stick' : 'diamond'
    if (!input.first && (watch() !== previous || actor.heldItem?.name !== previous)) {
      throw new Error('Unexpected hand before selection')
    }
    client.on('held_item_slot', corrected)
    client.write = function (type, packet, ...rest) {
      if (type === 'held_item_slot') sent.push(packet.slotId)
      return write.call(this, type, packet, ...rest)
    }
    try {
      await this.alternateSlot(input, true)
      // A slow equipment packet should not masquerade as a change inside a Java callback.
      await this.waitUntil(() => watch() === item, 5000, 'Missing observer hand change')
      if (sent.length !== 1 || sent[0] !== input.slot || corrections.length ||
          actor.quickBarSlot !== input.slot || actor.heldItem?.name !== item || observer.quickBarSlot !== 0) {
        throw new Error('Unexpected input or correction during slot snapshot')
      }
      return { actor: actor.heldItem.name, observer: watch() }
    } finally {
      client.write = write
      client.off('held_item_slot', corrected)
    }
  }

  async startHotbar ({ reply } = {}) {
    if (reply !== undefined && !['reply', 'noreply', 'repeat', 'delayed'].includes(reply)) {
      throw new Error('Unknown reply mode')
    }
    const [actor, observer] = this.bots
    if (!observer || this.hotbarWatch) throw new Error('Expected two players and no selection in progress')
    await this.waitUntil(() => {
      const slot = i => actor.inventory.slots[actor.QUICK_BAR_START + i]
      return slot(4)?.name === 'stick' && slot(4).count === 4 && slot(8)?.name === 'diamond' && slot(8).count === 8
    }, 10000, 'Target items did not arrive')
    const before = await this.selectSlot()
    const packets = []
    const other = []
    const received = packet => packets.push(packet.slot)
    const nearby = packet => other.push(packet.slot)
    const sent = []
    const withheld = []
    const client = actor._client
    const write = client.write
    const ownWrite = Object.hasOwn(client, 'write')
    let pending
    let sampled = false
    if (reply) {
      // Observe the real response after Mineflayer updates its selected slot.
      // The no-reply control drops only the response for slot zero.
      client.write = function (name, packet, ...args) {
        if (name === 'held_item_slot') {
          if ((reply === 'noreply' || reply === 'delayed') && packet.slotId === 0) {
            withheld.push(packet.slotId)
            if (reply === 'delayed') pending = [name, packet, ...args]
            return
          }
          sent.push(packet.slotId)
        }
        return write.call(this, name, packet, ...args)
      }
    }
    actor._client.on('held_item_slot', received)
    observer._client.on('held_item_slot', nearby)
    const stack = item => {
      if (!item) return 'air'
      if (!['stick', 'diamond'].includes(item.name) || !Number.isInteger(item.count)) return 'other'
      return item.name + ' x' + item.count
    }
    this.hotbarWatch = {
      sample: async () => {
        if (reply !== 'delayed' || sampled) throw new Error('Unexpected intermediate selection check')
        await this.waitUntil(() => pending !== undefined, 5000, 'No client selection reply to hold')
        await this.sleep(3000)
        this.check()
        sampled = true
        return this.hotbarWatch.read()
      },
      begin: () => {
        if (reply === 'delayed') {
          if (!sampled || !pending || withheld.length !== 1) throw new Error('Missing delayed slot control')
          write.call(client, ...pending)
          sent.push(pending[1].slotId)
          pending = undefined
        }
        if (reply === 'repeat') client.write('held_item_slot', { slotId: 1 })
      },
      read: () => {
        const entity = observer.entities[actor.entity.id]
        if (!entity) throw new Error('Lost player during hotbar change')
        return { actor: stack(actor.heldItem), observer: stack(entity.heldItem), selected: actor.quickBarSlot,
          otherSlot: observer.quickBarSlot, packets: [...packets], other: [...other],
          ...(reply ? { sent: [...sent], withheld: [...withheld] } : {}) }
      },
      stop: () => {
        actor._client.off('held_item_slot', received)
        observer._client.off('held_item_slot', nearby)
        if (reply && ownWrite) client.write = write
        if (reply && !ownWrite) delete client.write
      }
    }
    return before
  }

  async waitHotbar () {
    const watch = this.hotbarWatch
    if (!watch) throw new Error('Missing hotbar monitor')
    try {
      return await watch.sample()
    } catch (error) {
      watch.stop()
      this.hotbarWatch = null
      throw error
    }
  }

  async finishHotbar () {
    const watch = this.hotbarWatch
    if (!watch) throw new Error('Missing hotbar monitor')
    try {
      watch.begin()
      await this.sleep(1100)
      this.check()
      const view = watch.read()
      await this.sleep(350)
      this.check()
      if (JSON.stringify(watch.read()) !== JSON.stringify(view)) throw new Error('Plugin selection did not settle')
      return view
    } finally {
      watch.stop()
      this.hotbarWatch = null
    }
  }

  async selectSlot () {
    if (this.bots.length !== 2) throw new Error('Join first')
    const [actor, observer] = this.bots
    const seenActor = () => observer.entities[actor.entity.id]
    await this.waitUntil(
      () => actor.quickBarSlot === 0 && actor.heldItem?.name === 'stick' &&
        actor.inventory.slots[actor.QUICK_BAR_START + 1]?.name === 'diamond' &&
        seenActor()?.heldItem?.name === 'stick',
      15000, 'Hotbar or initial observer equipment was not synchronized'
    )
    const read = () => {
      const entity = seenActor()
      if (!entity) throw new Error('Observer lost the actor')
      return {
        selected: actor.quickBarSlot,
        actor: actor.heldItem?.name ?? 'air',
        observer: entity.heldItem?.name ?? 'air'
      }
    }
    const corrections = []
    const received = packet => corrections.push(packet.slot)
    actor._client.on('held_item_slot', received)
    try {
      actor.setQuickBarSlot(1)
      await this.sleep(1000)
      this.check()
      const view = read()
      await this.sleep(350)
      this.check()
      if (JSON.stringify(view) !== JSON.stringify(read())) throw new Error('Hotbar did not settle')
      return { ...view, corrections }
    } finally {
      actor._client.off('held_item_slot', received)
    }
  }

  async placeChest ({ x, y, z, material }, type) {
    if (this.bots.length !== 2) throw new Error('Join first')
    if (![x, y, z].every(Number.isSafeInteger) || material !== 'stone') throw new Error('Invalid chest support')
    const chest = new Vec3(x, y, z)
    const support = chest.offset(0, -1, 0)
    const [alice, bob] = this.bots
    const ready = (bot, pos) => !bot.currentWindow && bot.game.gameMode === 'creative' &&
      bot.entity.position.distanceTo(pos) < 0.6 && bot.blockAt(chest)?.name === 'air' &&
      bot.blockAt(support)?.name === material
    await this.waitUntil(
      () => ready(alice, chest.offset(0.5, -1, 3.5)) && ready(bob, chest.offset(3.5, -1, 0.5)) &&
        alice.heldItem?.name === type,
      15000, 'Chest item, stone support or player positions did not synchronize'
    )
    // Exercise player placement independently of the Block.setType container tests.
    await alice.lookAt(support.offset(0.5, 1, 0.5), true)
    await this.sleep(150)
    alice._client.write('block_place', {
      hand: 'main_hand', location: support, direction: 1, cursorX: 0.5, cursorY: 1, cursorZ: 0.5,
      insideBlock: false, worldBorderHit: false, sequence: alice._nextSequence()
    })
    await this.waitUntil(
      () => this.bots.every(bot => bot.blockAt(chest)?.name === type),
      6500, 'Player placement did not create the requested chest on both clients'
    )
    alice.setQuickBarSlot(1)
    await this.waitUntil(() => !alice.heldItem && !bob.heldItem, 3500, 'Expected empty hands before opening')
    return {}
  }

  async openChest ({ player, x, y, z }, type) {
    const chest = new Vec3(x, y, z)
    const [alice, bob] = this.bots
    if (!['Alice', 'Bob'].includes(player) || this.bots.length !== 2 ||
        this.chestAttempt || this.bots.some(bot => bot.currentWindow || bot.blockAt(chest)?.name !== type)) {
      throw new Error('Chest not ready')
    }
    const use = async (bot, other, direction, cursorX, cursorZ) => {
      await bot.lookAt(chest.offset(cursorX, 0.5, cursorZ), true)
      await this.sleep(150)
      const sequence = bot._nextSequence()
      let acknowledged = false
      let opened = null
      let otherClosed = !other.currentWindow
      const ack = packet => { if (packet.sequenceId >= sequence) acknowledged = true }
      const open = window => { opened = window }
      const leak = () => { otherClosed = false }
      bot._client.on('acknowledge_player_digging', ack)
      bot.on('windowOpen', open)
      other.on('windowOpen', leak)
      try {
        bot._client.write('block_place', {
          hand: 'main_hand', location: chest, direction, cursorX, cursorY: 0.5, cursorZ,
          insideBlock: false, worldBorderHit: false, sequence
        })
        await this.waitUntil(() => acknowledged, 5500, 'Chest interaction not acknowledged')
        await this.sleep(1100)
        this.check()
        if (bot.currentWindow !== opened && (bot.currentWindow || opened)) {
          throw new Error('Chest window did not settle or receive slot data')
        }
        const item = opened?.slots[0]
        const result = {
          opened: !!opened,
          item: item?.name ?? 'air',
          count: item?.count ?? 0,
          size: opened?.inventoryStart ?? 0,
          rest_empty: !opened || opened.slots.slice(1, opened.inventoryStart).every(slot => !slot),
          other_closed: otherClosed && !other.currentWindow
        }
        this.chestAttempt = { player, bot, opened }
        return result
      } finally {
        bot._client.off('acknowledge_player_digging', ack)
        bot.off('windowOpen', open)
        other.off('windowOpen', leak)
      }
    }
    return player === 'Alice' ? use(alice, bob, 3, 0.5, 0.9375) : use(bob, alice, 5, 0.9375, 0.5)
  }

  watchChestClose () {
    const [alice, bob] = this.bots
    const attempt = this.chestAttempt
    if (this.closeWatch || !bob || !attempt?.opened || attempt.bot !== alice ||
        alice.currentWindow !== attempt.opened || bob.currentWindow) throw new Error('Expected one chest viewer')
    const seen = { packets: 0, matched: true, callbacks: 0, otherPackets: 0, otherClosed: true }
    const packet = data => {
      seen.packets++
      if (data.windowId !== attempt.opened.id) seen.matched = false
    }
    const close = window => {
      seen.callbacks++
      if (window !== attempt.opened) seen.matched = false
    }
    const other = () => { seen.otherPackets++ }
    const leak = () => { seen.otherClosed = false }
    alice._client.on('close_window', packet)
    alice.on('windowClose', close)
    bob._client.on('close_window', other)
    bob.on('windowOpen', leak)
    this.closeWatch = () => {
      alice._client.off('close_window', packet)
      alice.off('windowClose', close)
      bob._client.off('close_window', other)
      bob.off('windowOpen', leak)
      if (alice.currentWindow && alice.currentWindow !== attempt.opened) throw new Error('Chest was replaced')
      return { ...seen, closed: !alice.currentWindow, otherClosed: seen.otherClosed && !bob.currentWindow }
    }
    return {}
  }

  async readChestClose () {
    if (!this.closeWatch) throw new Error('Missing chest close monitor')
    let sample
    try {
      await this.sleep(1500)
      this.check()
    } finally {
      const finish = this.closeWatch
      this.closeWatch = null
      sample = finish()
    }
    return sample
  }

  async closeChest ({ player }) {
    const attempt = this.chestAttempt
    if (!attempt || attempt.player !== player || (attempt.bot.currentWindow ?? null) !== attempt.opened) {
      throw new Error('Chest window changed during inspection')
    }
    if (attempt.opened) await attempt.bot.closeWindow(attempt.opened)
    this.chestAttempt = null
    await this.sleep(400)
    this.check()
    return {}
  }

  async visibility ({ x, y, z, material, step }) {
    if (this.bots.length !== 2 || ![1, 2].includes(step) || ![x, y, z].every(Number.isSafeInteger) ||
        material !== 'stone') throw new Error('Invalid visibility fixture')
    const [alice, bob] = this.bots
    const target = new Vec3(x, y, z)
    const listed = (viewer, name) => {
      const entry = viewer.players[name]
      if (!entry) return 'absent'
      if (entry.listed === true || entry.listed === 1) return 'listed'
      if (entry.listed === false || entry.listed === 0) return 'unlisted'
      throw new Error('Unknown tab listing')
    }
    const read = () => ({
      bob_entity: !!bob.entities[alice.entity.id], alice_entity: !!alice.entities[bob.entity.id],
      bob_tab: listed(bob, 'Alice'), alice_tab: listed(alice, 'Bob')
    })
    await this.waitUntil(() => alice.quickBarSlot === step - 1 &&
      alice.entity.position.distanceTo(target.offset(0.5, -1, 3.5)) < 0.08 &&
      bob.entity.position.distanceTo(target.offset(3.5, -1, 0.5)) < 0.08 &&
      this.bots.every(bot => bot.blockAt(target)?.name === material && bot.entity.onGround) &&
      (step === 2 || (bob.entities[alice.entity.id] && alice.entities[bob.entity.id] &&
        listed(bob, 'Alice') === 'listed' && listed(alice, 'Bob') === 'listed')),
      15000, 'Starting player visibility did not synchronize')
    await this.sleep(350)
    this.check()
    alice.setQuickBarSlot(step)
    await this.sleep(1000)
    this.check()
    const view = read()
    await this.sleep(500)
    this.check()
    if (alice.quickBarSlot !== step || JSON.stringify(view) !== JSON.stringify(read())) {
      throw new Error('Player visibility did not settle')
    }
    return view
  }

  async permission ({ x, y, z, material, step }) {
    if (this.bots.length !== 2 || ![1, 2, 3].includes(step) ||
        ![x, y, z].every(Number.isSafeInteger) || material !== 'stone') throw new Error('Invalid permission fixture')
    const [actor, observer] = this.bots
    const target = new Vec3(x, y, z)
    await this.waitUntil(() => actor.quickBarSlot === step - 1 && observer.entities[actor.entity.id] &&
      actor.entity.position.distanceTo(target.offset(0.5, -1, 3.5)) < 0.08 &&
      observer.entity.position.distanceTo(target.offset(3.5, -1, 0.5)) < 0.08 &&
      this.bots.every(bot => bot.entity.onGround && bot.blockAt(target)?.name === material),
    15000, 'Permission players not ready')
    if (step === 1) await this.sleep(500)
    this.check()
    const replies = [[], []]
    const listeners = this.bots.map((bot, i) => {
      const receive = text => {
        if (!text.startsWith('Probe node ')) return
        const message = text.slice('Probe node '.length)
        replies[i].push(['yes', 'no'].includes(message) ? message : 'other')
      }
      bot.on('messagestr', receive)
      return receive
    })
    try {
      actor.setQuickBarSlot(step)
      await this.sleep(900)
      this.check()
      const snapshot = JSON.stringify(replies)
      await this.sleep(350)
      this.check()
      if (actor.quickBarSlot !== step || snapshot !== JSON.stringify(replies)) {
        throw new Error('Permission messages or slot did not settle')
      }
      return { actor: replies[0], observer: replies[1] }
    } finally {
      this.bots.forEach((bot, index) => bot.off('messagestr', listeners[index]))
    }
  }

  async storage ({ x, y, z, material, before, paced = false, armor = false, cursor = false, gameMode }) {
    if (this.bots.length !== 2 || ![x, y, z].every(Number.isSafeInteger) || material !== 'stone' ||
        typeof paced !== 'boolean' || typeof armor !== 'boolean' || typeof cursor !== 'boolean' ||
        ![undefined, 'creative', 'survival'].includes(gameMode) ||
        !before || !before.storage || !['diamond x4', 'air'].includes(before.off)) throw new Error('Invalid storage fixture')
    const [actor, observer] = this.bots
    const target = new Vec3(x, y, z)
    const remote = () => observer.entities[actor.entity.id]
    const describe = item => {
      if (!item) return 'air'
      if (!['stick', 'diamond'].includes(item.name)) return 'other'
      if (!Number.isSafeInteger(item.count)) throw new Error('Invalid storage count')
      return item.name + ' x' + item.count
    }
    const piece = item => {
      if (!item) return 'air'
      const match = /^diamond_(boots|leggings|chestplate|helmet)$/.exec(item.name)
      return match && item.count === 1 ? match[1] : 'other'
    }
    const contents = () => {
      const storage = {}
      for (let i = 0; i < 36; i++) {
        const item = actor.inventory.slots[i < 9 ? actor.QUICK_BAR_START + i : i]
        if (item) storage[i] = describe(item)
      }
      return { storage, off: describe(actor.inventory.slots[45]) }
    }
    const read = () => {
      const entity = remote()
      if (!entity) throw new Error('Observer lost the actor')
      const view = {
        actor: contents(), actor_hand: describe(actor.heldItem),
        observer: describe(entity.equipment[0]), observer_off: describe(entity.equipment[1])
      }
      if (armor) {
        view.armor = ['feet', 'legs', 'torso', 'head'].map(
          slot => piece(actor.inventory.slots[actor.getEquipmentDestSlot(slot)]))
        view.observer_armor = [2, 3, 4, 5].map(i => piece(entity.equipment[i]))
      }
      if (cursor) {
        view.actor_cursor = describe(actor.inventory.selectedItem)
        view.observer_cursor = describe(observer.inventory.selectedItem)
      }
      return view
    }
    const ready = () => {
      if (actor.quickBarSlot !== 0 || !remote()?.equipment) return false
      if (gameMode && (actor.game.gameMode !== gameMode || actor.currentWindow)) return false
      const view = read()
      const initial = before.storage[0] ?? 'air'
      if (armor && [...view.armor, ...view.observer_armor].some(v => v !== 'air')) return false
      return JSON.stringify(view.actor.storage) === JSON.stringify(before.storage) &&
        view.actor.off === before.off && view.observer_off === before.off &&
        view.actor_hand === initial && view.observer === initial
    }
    await this.waitUntil(() => this.bots.every(bot => bot.entity.onGround && bot.blockAt(target)?.name === material) &&
      actor.entity.position.distanceTo(target.offset(0.5, -1, 3.5)) < 0.08 &&
      observer.entity.position.distanceTo(target.offset(3.5, -1, 0.5)) < 0.08 && ready(),
    15000, 'Initial storage or player positions did not synchronize')
    await this.sleep(500)
    this.check()
    if (!ready()) throw new Error('Starting contents changed')
    const listeners = []
    if (cursor) {
      const Item = actor.inventory.slots[actor.QUICK_BAR_START + 1]?.constructor
      if (!Item?.fromNotch || this.bots.some(bot => bot.currentWindow || bot.inventory.selectedItem)) {
        throw new Error('Expected personal inventories and empty cursors')
      }
      // Mineflayer updates the cursor for window_items. Also handle standalone corrections.
      for (const bot of this.bots) {
        const receive = packet => { bot.inventory.selectedItem = Item.fromNotch(packet.contents) }
        bot._client.on('set_cursor_item', receive)
        listeners.push(() => bot._client.off('set_cursor_item', receive))
      }
    }
    try {
      actor.setQuickBarSlot(1)
      await this.sleep(paced ? 4850 : 1050)
      this.check()
      const view = read()
      await this.sleep(350)
      this.check()
      if (actor.quickBarSlot !== 1 || JSON.stringify(view) !== JSON.stringify(read()) ||
          (gameMode && (actor.game.gameMode !== gameMode || actor.currentWindow)) ||
          (cursor && this.bots.some(bot => bot.currentWindow))) {
        throw new Error('Player storage did not settle')
      }
      return view
    } finally {
      for (const remove of listeners) remove()
    }
  }

  async potion ({ x, y, z, material, step, speed = false }) {
    if (this.bots.length !== 2 || typeof speed !== 'boolean' || ![1, 2].includes(step) ||
        ![x, y, z].every(Number.isSafeInteger) ||
        material !== 'stone') throw new Error('Invalid potion fixture')
    const [actor, observer] = this.bots
    const target = new Vec3(x, y, z)
    const id = actor.registry.effectsByName[speed ? 'Speed' : 'Invisibility'].id
    const remote = () => observer.entities[actor.entity.id]
    const invisible = entity => ((entity.metadata[0] ?? 0) & 32) !== 0
    const effect = entity => {
      const value = entity.effects[id]
      if (!value) return null
      if (![value.amplifier, value.duration].every(Number.isSafeInteger)) throw new Error('Invalid effect values')
      return { amplifier: value.amplifier, duration: value.duration }
    }
    const read = () => {
      const other = remote()
      if (!other) throw new Error('Observer lost the actor')
      return {
        actor: effect(actor.entity), actor_flag: invisible(actor.entity),
        observer: effect(other), observer_flag: invisible(other),
        observer_clear: !effect(observer.entity) && !invisible(observer.entity)
      }
    }
    await this.waitUntil(() => actor.quickBarSlot === step - 1 && remote() &&
      actor.entity.position.distanceTo(target.offset(0.5, -1, 3.5)) < 0.08 &&
      observer.entity.position.distanceTo(target.offset(3.5, -1, 0.5)) < 0.08 &&
      this.bots.every(bot => bot.entity.onGround && bot.blockAt(target)?.name === material),
      15000, 'Potion clients not synchronized')
    await this.sleep(350)
    this.check()
    if (step === 1 && [actor.entity, observer.entity, remote()].some(entity => invisible(entity) || effect(entity))) {
      throw new Error('Unexpected initial effect')
    }
    actor.setQuickBarSlot(step)
    await this.sleep(1100)
    this.check()
    const result = read()
    await this.sleep(450)
    this.check()
    if (actor.quickBarSlot !== step || JSON.stringify(result) !== JSON.stringify(read())) {
      throw new Error('Potion effect or selected slot did not settle')
    }
    return result
  }

  async sprint ({ x, y, z, material, start }) {
    if (this.bots.length !== 2 || typeof start !== 'boolean' || ![x, y, z].every(Number.isSafeInteger) ||
        material !== 'stone') throw new Error('Invalid sprint fixture')
    const [actor, observer] = this.bots
    const target = new Vec3(x, y, z)
    const remote = () => observer.entities[actor.entity.id]
    const sprinting = entity => ((entity.metadata[0] ?? 0) & 8) !== 0
    const settled = () => actor.entity.position.distanceTo(target.offset(0.5, -1, 3.5)) < 0.08 &&
      observer.entity.position.distanceTo(target.offset(3.5, -1, 0.5)) < 0.08 &&
      this.bots.every(bot => bot.entity.onGround && bot.blockAt(target)?.name === material) && remote() &&
      remote().position.distanceTo(actor.entity.position) < 0.08 &&
      (!start || !sprinting(remote())) && actor.getControlState('sprint') === !start
    await this.waitUntil(settled, 15000, 'Initial sprint state or platform was not synchronized')
    // Avoid sending the action in the same client tick as the setup teleport acknowledgement.
    await this.sleep(650)
    this.check()
    if (!settled()) throw new Error('Unstable sprint baseline')
    actor.setControlState('sprint', start)
    const read = () => {
      this.check()
      const entity = remote()
      if (!entity) throw new Error('Observer lost the sprinter')
      return { actor_input: actor.getControlState('sprint'), observer: sprinting(entity) }
    }
    await this.sleep(900)
    const view = read()
    await this.sleep(350)
    if (view.actor_input !== start || JSON.stringify(view) !== JSON.stringify(read())) {
      throw new Error('Sprint state did not settle')
    }
    return view
  }

  async sneak ({ x, y, z, material }) {
    if (this.bots.length !== 2) throw new Error('Join first')
    if (![x, y, z].every(Number.isSafeInteger) || material !== 'stone') throw new Error('Invalid stone fixture')
    const [actor, observer] = this.bots
    const target = new Vec3(x, y, z)
    const seenActor = () => observer.entities[actor.entity.id]
    const crouching = entity => ((entity.metadata[0] ?? 0) & 2) !== 0
    await this.waitUntil(
      () => actor.entity.position.distanceTo(target.offset(0.5, -1, 3.5)) < 0.6 &&
        observer.entity.position.distanceTo(target.offset(3.5, -1, 0.5)) < 0.6 &&
        this.bots.every(bot => bot.blockAt(target)?.name === material) && seenActor() &&
        !crouching(seenActor()) && !actor.getControlState('sneak'),
      15000, 'Initial sneak state or platform was not synchronized'
    )
    actor.setControlState('sneak', true)
    const read = () => {
      this.check()
      const entity = seenActor()
      if (!entity) throw new Error('Observer lost the actor')
      return { actor_input: actor.getControlState('sneak'), observer: crouching(entity) }
    }
    await this.sleep(1000)
    const view = read()
    await this.sleep(350)
    if (JSON.stringify(view) !== JSON.stringify(read())) throw new Error('Sneak state did not settle')
    return view
  }

  async experience ({ x, y, z, material }, mending = false) {
    if (this.bots.length !== 2 || ![x, y, z].every(Number.isSafeInteger) ||
        material !== 'stone') throw new Error('Invalid experience fixture')
    const [actor, observer] = this.bots
    const target = new Vec3(x, y, z)
    const read = bot => {
      const { level, progress, points } = bot.experience
      if ([level, progress, points].every(v => v === null)) return null
      if (!Number.isSafeInteger(level) || !Number.isSafeInteger(points) || !Number.isFinite(progress)) {
        throw new Error('Invalid experience display')
      }
      return { level, progress: Math.round(progress * 1000), points }
    }
    const empty = value => !value || (value.level === 0 && value.progress === 0 && value.points === 0)
    const damage = item => {
      if (item?.name !== 'diamond_pickaxe' || item.count !== 1) return -1
      if (!Number.isSafeInteger(item.durabilityUsed)) throw new Error('Missing tool durability')
      return item.durabilityUsed
    }
    const equipment = () => {
      if (!mending) return {}
      const remote = observer.entities[actor.entity.id]
      if (!remote) throw new Error('Observer lost the actor')
      return { tool: damage(actor.heldItem), observed_tool: damage(remote.equipment[0]) }
    }
    await this.waitUntil(() => actor.quickBarSlot === 0 &&
      (!mending || (damage(actor.inventory.slots[actor.QUICK_BAR_START + 1]) === 8 && observer.entities[actor.entity.id])) &&
      actor.entity.position.distanceTo(target.offset(0.5, -1, 3.5)) < 0.08 &&
      observer.entity.position.distanceTo(target.offset(3.5, -1, 0.5)) < 0.08 &&
      this.bots.every(bot => bot.game.gameMode === 'creative' && bot.blockAt(target)?.name === 'stone'),
      15000, 'Experience positions did not synchronize')
    await this.sleep(300)
    this.check()
    if (!this.bots.every(bot => empty(read(bot)))) throw new Error('Expected fresh experience displays')
    let updated = false
    let leaked = false
    const update = () => { updated = true }
    const watch = () => { if (!empty(read(observer))) leaked = true }
    actor.on('experience', update)
    observer.on('experience', watch)
    try {
      actor.setQuickBarSlot(1)
      await this.sleep(1200)
      this.check()
      const view = read(actor)
      const tools = equipment()
      await this.sleep(500)
      this.check()
      if (actor.quickBarSlot !== 1 || JSON.stringify(view) !== JSON.stringify(read(actor)) ||
          JSON.stringify(tools) !== JSON.stringify(equipment())) {
        throw new Error('Experience display or selected slot did not settle')
      }
      return { actor: updated ? view : null, observer_clear: !leaked && empty(read(observer)), ...tools }
    } finally {
      actor.off('experience', update)
      observer.off('experience', watch)
    }
  }

  async teleport ({ x, y, z, material }) {
    if (this.bots.length !== 2 || ![x, y, z].every(Number.isSafeInteger) ||
        material !== 'stone') throw new Error('Invalid teleport fixture')
    const [actor, observer] = this.bots
    const target = new Vec3(x, y, z)
    const locations = {
      start: target.offset(0.5, -1, 3.5),
      requested: target.offset(3.5, -1, 3.5),
      redirected: target.offset(2.5, -1, 2.5),
      bob: target.offset(3.5, -1, 0.5)
    }
    const classify = pos => {
      if (!pos) throw new Error('Visible player missing')
      return Object.keys(locations).find(key => pos.distanceTo(locations[key]) < 0.08) ?? 'other'
    }
    const remote = () => observer.entities[actor.entity.id]?.position
    const read = () => ({
      actor: classify(actor.entity.position), observer: classify(remote()), bob: classify(observer.entity.position)
    })
    await this.waitUntil(() => actor.quickBarSlot === 0 && remote() &&
      classify(actor.entity.position) === 'start' && classify(remote()) === 'start' &&
      classify(observer.entity.position) === 'bob' &&
      this.bots.every(bot => bot.game.gameMode === 'creative' && bot.blockAt(target)?.name === 'stone'),
      15000, 'Teleport positions did not synchronize')
    await this.sleep(200)
    this.check()
    actor.setQuickBarSlot(1)
    await this.sleep(1300)
    this.check()
    const result = read()
    await this.sleep(500)
    this.check()
    if (actor.quickBarSlot !== 1 || JSON.stringify(result) !== JSON.stringify(read())) {
      throw new Error('Teleport or selected slot did not settle')
    }
    return result
  }

  async deposit () {
    if (this.bots.length !== 2) throw new Error('Join before deposit')
    const [actor, observer] = this.bots
    const inventory = actor.inventory
    const stack = inventory.selectedItem
    const stateId = this.inventoryStates.get(actor)
    if (actor.currentWindow || inventory.id !== 0 || !Number.isInteger(stateId) ||
        actor.quickBarSlot !== 0 || inventory.slots[36] || inventory.slots[37] ||
        stack?.name !== 'diamond' || stack.count !== 5) {
      throw new Error('Expected five carried diamonds and two empty hotbar slots')
    }
    const describe = item => ({ item: item?.name ?? 'air', count: item?.count ?? 0 })
    const read = () => {
      const remote = observer.entities[actor.entity.id]
      if (!remote || actor.currentWindow || actor.quickBarSlot !== 0) throw new Error('Lost inventory context')
      return {
        actor: describe(inventory.slots[36]), second: describe(inventory.slots[37]),
        carried: describe(inventory.selectedItem), observer: describe(remote.equipment[0])
      }
    }
    const cursor = packet => { inventory.selectedItem = stack.constructor.fromNotch(packet.contents) }
    actor._client.on('set_cursor_item', cursor)
    try {
      inventory.acceptClick({ slot: 37, mouseButton: 0, mode: 0, windowId: 0, item: null })
      if (inventory.selectedItem || inventory.slots[37]?.count !== 5) throw new Error('Bad deposit prediction')
      const item = { itemId: stack.type, itemCount: 5, components: [], removeComponents: [] }
      actor._client.write('window_click', {
        windowId: 0, stateId, slot: 37, mouseButton: 0, mode: 0,
        changedSlots: [{ location: 37, item }], cursorItem: null
      })
      await this.sleep(900)
      this.check()
      const state = read()
      await this.sleep(400)
      this.check()
      if (JSON.stringify(state) !== JSON.stringify(read())) throw new Error('Deposit did not settle')
      return state
    } finally {
      actor._client.off('set_cursor_item', cursor)
    }
  }

  async inventoryClick ({ x, y, z, material, right }) {
    if (this.bots.length !== 2 || typeof right !== 'boolean' ||
        ![x, y, z].every(Number.isSafeInteger) || material !== 'stone') throw new Error('Invalid click fixture')
    const [actor, observer] = this.bots
    const inventory = actor.inventory
    const target = new Vec3(x, y, z)
    const otherHand = () => observer.entities[actor.entity.id]?.equipment[0]
    const ready = item => item?.name === 'diamond' && item.count === 5
    await this.waitUntil(() => actor.quickBarSlot === 0 && ready(actor.heldItem) && ready(otherHand()) &&
      actor.game.gameMode === 'survival' && !actor.currentWindow && !inventory.selectedItem &&
      actor.entity.position.distanceTo(target.offset(0.5, -1, 3.5)) < 0.6 &&
      observer.entity.position.distanceTo(target.offset(3.5, -1, 0.5)) < 0.6 &&
      this.bots.every(bot => bot.blockAt(target)?.name === 'stone'),
      15000, 'Click inventory and platform did not synchronize')
    await this.sleep(200)
    this.check()
    const slot = actor.QUICK_BAR_START
    if (slot !== 36 || inventory.id !== 0) throw new Error('Expected hotbar slot 36 in window zero')
    if (!ready(inventory.slots[slot])) throw new Error('Diamond slot changed before click')
    await this.waitUntil(() => Number.isInteger(this.inventoryStates.get(actor)), 4000, 'Missing inventory state ID')
    const stateId = this.inventoryStates.get(actor)
    const mouseButton = right ? 1 : 0
    const held = inventory.slots[slot]
    const describe = item => ({ item: item?.name ?? 'air', count: item?.count ?? 0 })
    // Mineflayer syncs carriedItem on window_items. Also accept standalone cursor corrections.
    const cursor = packet => { inventory.selectedItem = held.constructor.fromNotch(packet.contents) }
    actor._client.on('set_cursor_item', cursor)
    const read = () => {
      if (!observer.entities[actor.entity.id] || actor.currentWindow || actor.quickBarSlot !== 0) {
        throw new Error('Inventory or selected slot changed during click')
      }
      return { actor: describe(inventory.slots[slot]), observer: describe(otherHand()), carried: describe(inventory.selectedItem) }
    }
    try {
      // Use Mineflayer's click prediction. Protocol 777 represents an empty changed slot as null.
      inventory.acceptClick({ slot, mouseButton, mode: 0, windowId: 0, item: held })
      const predicted = right ? 3 : 5
      if (inventory.selectedItem?.count !== predicted || (inventory.slots[slot]?.count ?? 0) !== 5 - predicted) {
        throw new Error('Unexpected pickup prediction')
      }
      const plain = item => item
        ? { itemId: item.type, itemCount: item.count, components: [], removeComponents: [] }
        : null
      actor._client.write('window_click', {
        windowId: 0, stateId, slot, mouseButton, mode: 0,
        changedSlots: [{ location: slot, item: plain(inventory.slots[slot]) }],
        cursorItem: plain(inventory.selectedItem)
      })
      await this.sleep(900)
      this.check()
      const result = read()
      await this.sleep(400)
      this.check()
      if (JSON.stringify(result) !== JSON.stringify(read())) throw new Error('Click did not settle')
      return result
    } finally {
      actor._client.off('set_cursor_item', cursor)
    }
  }

  async arrival ({ x, y, z, material, pending }) {
    if (this.bots.length !== 2 || typeof pending !== 'boolean' || material !== 'stone' ||
        ![x, y, z].every(Number.isSafeInteger)) throw new Error('Invalid arrival fixture')
    const [actor, observer] = this.bots
    const stone = new Vec3(x, y, z)
    const start = stone.offset(0.5, -1, 3.5)
    const end = start.offset(3, 0, 0)
    const positioned = target => actor.entity.position.distanceTo(target) < 0.08 &&
      observer.entities[actor.entity.id]?.position?.distanceTo(target) < 0.08 &&
      observer.entity.position.distanceTo(stone.offset(3.5, -1, 0.5)) < 0.08 &&
      this.bots.every(bot => bot.game.gameMode === 'creative' && bot.blockAt(stone)?.name === 'stone')
    await this.waitUntil(() => positioned(start), 15000, 'Missing initial arrival positions')
    await this.sleep(500)
    this.check()
    const replies = [[], []]
    const listeners = this.bots.map((bot, i) => {
      const receive = text => {
        if (!text.startsWith('Probe reply ')) return
        const value = text.slice('Probe reply '.length)
        replies[i].push(['move', 'green', 'blue', 'usage'].includes(value) ? value : 'other')
      }
      bot.on('messagestr', receive)
      return receive
    })
    const order = []
    const client = actor._client
    const write = client.write
    const commands = new Map([['rptcheck Move 1', 'move'], ['rptcheck Green 7', 'green'], ['rptcheck Blue 8', 'blue']])
    let received = 0
    let confirmed = 0
    let id
    // Position is received before Mineflayer's next tick. forcedMove follows its regular confirmation.
    const position = packet => {
      id = packet.teleportId
      if (++received === 1 && pending) actor.chat('/rptcheck Green 7')
    }
    const forced = () => {
      if (++confirmed === 1 && !pending) actor.chat('/rptcheck Green 7')
    }
    client.write = function (name, packet) {
      if (name === 'teleport_confirm' || name === 'chat_command' || name === 'chat_command_signed') {
        const tag = name === 'teleport_confirm'
          ? (Number.isInteger(id) && packet.teleportId === id ? 'ack' : 'other')
          : commands.get(packet.command)
        order.push(this.serializer.writable && tag ? tag : 'other')
      }
      return write.call(this, name, packet)
    }
    client.on('position', position)
    actor.on('forcedMove', forced)
    try {
      actor.chat('/rptcheck Move 1')
      await this.waitUntil(() => confirmed && positioned(end), 10000, 'Both clients must see a completed move')
      await this.sleep(1500)
      actor.chat('/rptcheck Blue 8')
      await this.waitUntil(() => replies[0].includes('blue'), 6000, 'Missing final command response')
      await this.sleep(900)
      this.check()
      if (received !== 1 || confirmed !== 1 || !positioned(end)) throw new Error('Unstable teleport')
      return { actor: replies[0], observer: replies[1], order }
    } finally {
      client.write = write
      client.off('position', position)
      actor.off('forcedMove', forced)
      this.bots.forEach((bot, i) => bot.off('messagestr', listeners[i]))
    }
  }

  async playerCommand ({ x, y, z, material, alias }) {
    if (this.bots.length !== 2 || typeof alias !== 'boolean' ||
        ![x, y, z].every(Number.isSafeInteger) || material !== 'stone') throw new Error('Invalid command fixture')
    const [actor, observer] = this.bots
    const target = new Vec3(x, y, z)
    await this.waitUntil(() => actor.entity.position.distanceTo(target.offset(0.5, -1, 3.5)) < 0.6 &&
      observer.entity.position.distanceTo(target.offset(3.5, -1, 0.5)) < 0.6 &&
      this.bots.every(bot => bot.blockAt(target)?.name === 'stone'),
      15000, 'Command platform missing')
    await this.sleep(200)
    this.check()
    const replies = [[], []]
    const listeners = this.bots.map((bot, index) => {
      const observe = text => {
        if (!text.includes('Probe reply ')) return
        const value = text.slice('Probe reply '.length)
        replies[index].push(['green', 'blue', 'usage'].includes(value) ? value : 'other')
      }
      bot.on('messagestr', observe)
      return observe
    })
    try {
      actor.chat(alias ? '/rptalias Green 7' : '/rptcheck Green 7')
      await this.sleep(1200)
      this.check()
      const initial = JSON.stringify(replies)
      await this.sleep(400)
      this.check()
      if (initial !== JSON.stringify(replies)) throw new Error('Command replies did not settle')
      return { actor: replies[0], observer: replies[1] }
    } finally {
      this.bots.forEach((bot, i) => bot.off('messagestr', listeners[i]))
    }
  }

  async changeMode ({ x, y, z, material }) {
    if (this.bots.length !== 2 || ![x, y, z].every(Number.isSafeInteger) ||
        material !== 'stone') throw new Error('Invalid game mode fixture')
    const [actor, observer] = this.bots
    const target = new Vec3(x, y, z)
    const modes = ['survival', 'creative', 'adventure', 'spectator']
    const named = value => typeof value === 'number' ? modes[value] : value
    const observed = () => named(observer.players.Alice?.gamemode)
    await this.waitUntil(() => actor.quickBarSlot === 0 && observed() === 'creative' &&
      actor.entity.position.distanceTo(target.offset(0.5, -1, 3.5)) < 0.6 &&
      observer.entity.position.distanceTo(target.offset(3.5, -1, 0.5)) < 0.6 &&
      this.bots.every(bot => bot.game.gameMode === 'creative' && bot.blockAt(target)?.name === 'stone'),
    15000, 'Initial game modes or platform missing')
    await this.sleep(200)
    this.check()
    const read = () => {
      const value = { actor: actor.game.gameMode, observer: observed(), bob: observer.game.gameMode }
      if (Object.values(value).some(v => !modes.includes(v))) throw new Error('Missing game mode in player list')
      return value
    }
    actor.setQuickBarSlot(1)
    await this.sleep(1100)
    this.check()
    const result = read()
    await this.sleep(350)
    this.check()
    if (actor.quickBarSlot !== 1 || JSON.stringify(result) !== JSON.stringify(read())) {
      throw new Error('Game mode or selected slot did not settle')
    }
    return result
  }

  async dropItem ({ x, y, z, material, stack }) {
    if (this.bots.length !== 2 || typeof stack !== 'boolean' ||
        ![x, y, z].every(Number.isSafeInteger) || material !== 'stone') throw new Error('Invalid drop fixture')
    const [actor, observer] = this.bots
    const target = new Vec3(x, y, z)
    const otherHand = () => observer.entities[actor.entity.id]?.equipment[0]
    const ready = item => item?.name === 'diamond' && item.count === 3
    await this.waitUntil(() => ready(actor.heldItem) && ready(otherHand()) &&
      actor.entity.position.distanceTo(target.offset(0.5, -1, 3.5)) < 0.6 &&
      observer.entity.position.distanceTo(target.offset(3.5, -1, 0.5)) < 0.6 &&
      this.bots.every(bot => bot.game.gameMode === 'creative' && bot.blockAt(target)?.name === 'stone'),
      15000, 'Drop stack and platform did not synchronize')
    await actor.lookAt(target.offset(2.5, -1, 1.5), true)
    await this.sleep(150)
    const nearby = entity => (entity.name === 'item' || entity.name === 'item_stack') &&
      entity.position.distanceTo(target) < 9
    const entities = bot => Object.values(bot.entities).filter(nearby)
    if (this.bots.some(bot => entities(bot).length)) throw new Error('Unexpected item near drop platform')
    const spawned = [new Set(), new Set()]
    const listeners = this.bots.map((bot, i) => {
      const add = entity => { if (nearby(entity)) spawned[i].add(entity.id) }
      bot.on('entitySpawn', add)
      return add
    })
    const describe = item => ({ item: item?.name ?? 'air', count: item?.count ?? 0 })
    const read = () => {
      if (!observer.entities[actor.entity.id]) throw new Error('Observer lost the player')
      const ids = []
      const clients = this.bots.map((bot, i) => {
        const found = entities(bot)
        ids.push(found.map(entity => entity.id).sort((a, b) => a - b))
        const drops = found.map(entity => {
          const item = entity.getDroppedItem()
          if (!item) throw new Error('Missing dropped item metadata')
          return describe(item)
        })
        return { hand: describe(i ? otherHand() : actor.heldItem), drops, spawned: spawned[i].size }
      })
      return { clients, same_entities: JSON.stringify(ids[0]) === JSON.stringify(ids[1]) }
    }
    try {
      // Predict the vanilla inventory debit so cancellation requires an actual server correction.
      const held = actor.heldItem
      const slot = actor.QUICK_BAR_START + actor.quickBarSlot
      actor.inventory.updateSlot(slot, stack ? null : new held.constructor(held.type, held.count - 1))
      // Protocol 777 counts CHANGE_DESTROY_DIRECTION before the two drop actions.
      actor._client.write('block_dig', { status: stack ? 4 : 5, location: new Vec3(0, 0, 0), face: 0, sequence: 0 })
      await this.sleep(900)
      this.check()
      const result = read()
      await this.sleep(300)
      this.check()
      if (JSON.stringify(result) !== JSON.stringify(read())) throw new Error('Drop did not settle')
      return result
    } finally {
      this.bots.forEach((bot, i) => bot.off('entitySpawn', listeners[i]))
    }
  }

  async swapHands (tagged = false) {
    if (this.bots.length !== 2) throw new Error('Join first')
    const [actor, observer] = this.bots
    const seenActor = () => observer.entities[actor.entity.id]
    const initial = () => actor.heldItem?.name === 'stick' && actor.inventory.slots[45]?.name === 'diamond' &&
      seenActor()?.equipment[0]?.name === 'stick' && seenActor()?.equipment[1]?.name === 'diamond'
    await this.waitUntil(initial, 15000, 'Initial hands did not synchronize on both clients')
    const name = item => item?.name ?? 'air'
    const read = () => {
      const entity = seenActor()
      if (!entity) throw new Error('Observer lost the actor')
      const view = {
        actor: [name(actor.heldItem), name(actor.inventory.slots[45])],
        observer: [name(entity.equipment[0]), name(entity.equipment[1])]
      }
      if (tagged) {
        view.actor_amounts = actor.heldItem?.count === 1 && actor.inventory.slots[45]?.count === 3
        view.observer_amounts = entity.equipment[0]?.count === 1 && entity.equipment[1]?.count === 3
      }
      return view
    }
    // Protocol 777 inserts CHANGE_DESTROY_DIRECTION before ABORT, so SWAP is 7.
    // Do not predict the result locally. Both replicas need server updates.
    actor._client.write('block_dig', { status: 7, location: new Vec3(0, 0, 0), face: 0, sequence: 0 })
    await this.sleep(1000)
    this.check()
    const view = read()
    await this.sleep(350)
    this.check()
    if (JSON.stringify(view) !== JSON.stringify(read())) throw new Error('Hands did not settle')
    return view
  }

  quit () {
    for (const bot of this.bots.splice(0)) bot.end('Scenario complete')
    return {}
  }

  async request (input) {
    let id = null
    try {
      const message = JSON.parse(input)
      id = message.id ?? null
      let result
      switch (message.action) {
        case 'join': result = await this.join(message.port); break
          case 'disconnect': result = await this.disconnectAlice(message); break
          case 'drop': result = await this.dropItem(message); break
          case 'change-mode': result = await this.changeMode(message); break
          case 'player-command': result = await this.playerCommand(message); break
        case 'arrival': result = await this.arrival(message); break
          case 'inventory-click': result = await this.inventoryClick(message); break
          case 'inventory-deposit': result = await this.deposit(); break
          case 'teleport': result = await this.teleport(message); break
          case 'experience': result = await this.experience(message); break
          case 'mending': result = await this.experience(message, true); break
        case 'break': result = await this.breakBlock(message); break
        case 'break-write': result = await this.breakBlock(message, [-1, 1, 2, 4]); break
        case 'break-write-control': result = await this.breakBlock(message, [-1, 1, 2, 4, 3]); break
        case 'place': result = await this.placeBlock(message); break
        case 'select-slot': result = await this.selectSlot(); break
        case 'hotbar-start': result = await this.startHotbar(message); break
        case 'hotbar-wait': result = await this.waitHotbar(); break
        case 'hotbar-finish': result = await this.finishHotbar(); break
        case 'alternate-slot': result = await this.alternateSlot(message); break
        case 'snapshot-slot': result = await this.snapshotSlot(message); break
        case 'swap-hands': result = await this.swapHands(); break
        case 'swap-tagged': result = await this.swapHands(true); break
        case 'sneak': result = await this.sneak(message); break
        case 'sprint': result = await this.sprint(message); break
        case 'potion': result = await this.potion(message); break
        case 'storage': result = await this.storage(message); break
        case 'permission': result = await this.permission(message); break
        case 'visibility': result = await this.visibility(message); break
          case 'ender-place': result = await this.placeChest(message, 'ender_chest'); break
          case 'ender-open': result = await this.openChest(message, 'ender_chest'); break
          case 'chest-place': result = await this.placeChest(message, 'chest'); break
          case 'chest-open': result = await this.openChest(message, 'chest'); break
          case 'ender-close':
          case 'chest-close': result = await this.closeChest(message); break
          case 'chest-watch': result = this.watchChestClose(); break
          case 'chest-sample': result = await this.readChestClose(); break
        case 'quit': result = this.quit(); break
        default: throw new Error('Unknown client action')
      }
      return { id, ok: true, result }
    } catch (error) {
      return { id, ok: false, error: error.message }
    }
  }
}

async function main () {
  // Keep stdout exclusively for JSONL, including when dependencies print warnings.
  console.log = console.info = console.debug = console.error
  const controller = new Controller()
  const lines = createInterface({ input: process.stdin, crlfDelay: Infinity })
  try {
    for await (const line of lines) {
      const response = await controller.request(line)
      process.stdout.write(JSON.stringify(response) + '\n')
      if (response.ok && !controller.bots.length) break
    }
  } finally {
    controller.quit()
    lines.close()
    process.stdin.pause()
  }
}

if (require.main === module) {
  main().catch(error => {
    console.error(error)
    process.exitCode = 1
  })
}

module.exports = { Controller }
