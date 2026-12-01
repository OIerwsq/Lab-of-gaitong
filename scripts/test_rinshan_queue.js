"use strict";

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const zlib = require('node:zlib');
const { execFileSync } = require('node:child_process');

const root = path.resolve(__dirname, '..');

test('大明杠的补牌来自杠者摸牌队列，legacy 可重放历史牌谱', t => {
    const wallFile = path.join(root, 'data/walls/shan_1000.json.gz');
    const wall = JSON.parse(zlib.gunzipSync(fs.readFileSync(wallFile)))[552].shan[1];
    const archiveFile = path.join(root, 'data/paipu/a/paipu_13.json');
    const archived = JSON.parse(fs.readFileSync(archiveFile))[32];
    const prefix = archived.log[1].slice(0, 50);
    const kong = prefix.at(-1).fulou;
    assert.deepEqual(kong, { l: 0, m: 'z1111+' });

    const draws = [0, 0, 0, 0];
    let previousSeat;
    for (const event of prefix) {
        assert.ok(!event.gangzimo, '该固定用例在测试动作前没有杠摸');
        if (event.zimo) {
            previousSeat = event.zimo.l;
            draws[previousSeat]++;
        }
    }
    // 首14张为王牌，接着52张作配牌，其余按座次轮流纳入四个队列。
    const nextTile = seat => wall[66 + seat + 4 * draws[seat]];
    assert.equal(nextTile(kong.l), 's7');
    assert.equal(nextTile(previousSeat), 's3');

    const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'riichi-kong-'));
    const outputFile = path.join(temp, 'replay.json');
    t.after(() => {
        fs.rmSync(outputFile, { force: true });
        fs.rmdirSync(temp);
    });
    for (const legacy of [false, true]) {
        const args = [path.join(root, 'scripts/run_ab.js'), '--arm', 'a', '-s', '552',
                      '-i', wallFile, '-r', path.join(root, 'config/rule_original.json'),
                      '-t', '1', '-o', outputFile];
        if (legacy) args.push('--wall-mode', 'legacy');
        execFileSync(process.execPath, args);
        const [replayed] = JSON.parse(fs.readFileSync(outputFile));
        assert.deepEqual(replayed.log[0], archived.log[0]);
        assert.deepEqual(replayed.log[1].slice(0, 50), prefix);
        assert.deepEqual(replayed.log[1][50].gangzimo, {
            l: kong.l,
            p: nextTile(legacy ? previousSeat : kong.l),
        });
        if (legacy) assert.deepEqual(replayed.log, archived.log);
    }
});
