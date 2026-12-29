// Run with node --test tests/volume-keys.test.cjs. Exercise the JavaScript
// added by the patch with simulated timers, D-Bus and native key dispatch.
const test = require('node:test')
const assert = require('node:assert/strict')
const vm = require('node:vm')
const fs = require('node:fs')
const patch = fs.readFileSync(__dirname + '/../unified_diff.patch', 'utf8')
    .replace(/^\+/gm, '')
const press = patch.split('onVolumeKeyPressed: {')[1].split('function normalVolumeKeyPressed')[0]
const release = patch.split('onVolumeKeyReleased: {')[1].split('initialChange =')[0]

function timer() {
    return {
        running: false,
        start() { this.running = true },
        restart() { this.start() },
        stop() { this.running = false }
    }
}

function buttons() {
    const native = [], requests = []
    const state = {
        native, requests,
        spotifySequence: 0, spotifyCancelledThrough: 0, spotifyWaiting: false, spotifyDownGrace: timer(),
        spotifyHeld: false, spotifyPending: false, spotifyKey: 0,
        keyRepeat: timer(), keyRepeatDelay: timer(), spotifyChordDelay: timer(),
        spotifyRepeatDelay: timer(), spotifyRepeat: timer(),
        Lipstick: { compositor: { visible: true, topmostWindow: { window: { isAlien: true } } } },
        volumeControl: {}, Qt: { Key_VolumeUp: 'up', Key_VolumeDown: 'down' }, spotifySettings: { steps: 1 },
        normalVolumeKeyPressed(key) { native.push(key) },
        spotifyBridge: {
            typedCall(method, args, reply) {
                requests.push({ key: args[0].value, reply })
                return true
            }
        },
        expire() {
            if (this.spotifyChordDelay.running) {
                this.spotifyChordDelay.stop()
                this.submitSpotifyPress()
            }
        }
    }
    vm.runInNewContext('function press(key) {' + press + 'function release(key) {' + release + '}', state)
    return state
}

for (const keys of [['up', 'down'], ['down', 'up']]) {
    test('native screenshot shortcut ' + keys.join(' then '), () => {
        const b = buttons()
        keys.forEach(b.press)
        b.expire()
        keys.forEach(b.release)
        assert.deepEqual(b.native, keys)
        assert.equal(b.requests.length, 0)
    })
}

test('a prompt down tap corrects an in-flight up tap once', () => {
    const b = buttons()
    for (const key of ['up', 'down']) {
        b.press(key)
        b.release(key)
    }
    assert.equal(b.requests.length, 1)
    b.requests[0].reply(true)
    b.expire()
    assert.deepEqual(b.requests.map(r => r.key), ['up', 'down'])
    assert.equal(b.spotifyRepeatDelay.running, false)
})

test('hold starts repeat delay and the opposite button stops it', () => {
    const b = buttons()
    b.press('up')
    b.press('up')
    b.expire()
    b.requests[0].reply(true)
    assert.equal(b.spotifyRepeatDelay.running, true)
    b.press('down')
    assert.equal(b.spotifyRepeatDelay.running, false)
    assert.deepEqual(b.native, ['up', 'down'])
})

test('late negative reply cannot replay a shortcut key', () => {
    const b = buttons()
    b.press('down')
    b.expire()
    b.press('up')
    b.requests[0].reply(false)
    assert.deepEqual(b.native, ['down', 'up'])
})

test('a declined single press still uses native volume', () => {
    const b = buttons()
    b.press('down')
    b.release('down')
    b.requests[0].reply(false)
    assert.deepEqual(b.native, ['down'])
})

function tap(b, key) {
    b.press(key)
    b.release(key)
}

for (const key of ['up', 'down']) {
    test('a burst of ' + key + ' taps leaves no backlog', () => {
        const b = buttons()
        for (let i = 0; i < 50; i++) tap(b, key)
        b.requests[0].reply(true)
        assert.equal(b.requests.length, 1)
        tap(b, key)
        assert.equal(b.requests.length, 2)
    })
}

test('repeated corrections collapse to one down request', () => {
    const b = buttons()
    tap(b, 'up')
    for (let i = 0; i < 20; i++) tap(b, 'down')
    b.requests[0].reply(true)
    b.requests[1].reply(true)
    assert.deepEqual(b.requests.map(r => r.key), ['up', 'down'])
})

test('old corrections expire and up taps never wait behind down', () => {
    const b = buttons()
    tap(b, 'up')
    tap(b, 'down')
    b.spotifyDownGrace.stop()
    b.requests[0].reply(true)
    tap(b, 'down')
    tap(b, 'up')
    b.requests[1].reply(true)
    assert.deepEqual(b.requests.map(r => r.key), ['up', 'down'])
})

test('only a still-held up button resumes after a slow request', () => {
    for (const held of [true, false]) {
        const b = buttons()
        tap(b, 'down')
        b.press('up')
        b.expire()
        if (!held) b.release('up')
        b.requests[0].reply(true)
        assert.equal(b.requests.length, held ? 2 : 1)
    }
})
