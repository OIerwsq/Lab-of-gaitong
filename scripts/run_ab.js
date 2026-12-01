/*
 * 在同一批复式牌山上运行四名 A 组（基线）或 B 组（收紧吃牌）玩家。
 * node scripts/run_ab.js --arm a -i walls.json.gz -o baseline.json -t 40 -s 0
 */
"use strict";

const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const { parseArgs } = require('node:util');

const Majiang = require('../mahjong-ai/node_modules/@kobalab/majiang-core');
const Game = require('../mahjong-ai/dev/game');
const BaselinePlayer = require('../mahjong-ai/lib/player');
const TightPlayer = require('./player_tight');

function integerOption(value, name, minimum) {
    const n = Number(value);
    if (!/^\d+$/.test(value) || !Number.isSafeInteger(n) || n < minimum) {
        throw new Error(`--${name} 必须是大于等于 ${minimum} 的安全整数，收到 ${value}`);
    }
    return n;
}

function checkWall(wall, redFives, location) {
    if (!Array.isArray(wall) || wall.length !== 136) {
        throw new Error(`${location} 缺少完整的 136 张牌山`);
    }
    const counts = new Map();
    for (const tile of wall) {
        if (typeof tile !== 'string' || !/^(?:[mps][0-9]|z[1-7])$/.test(tile)) {
            throw new Error(`${location} 包含无效牌 ${tile}`);
        }
        const [suit, rank] = tile;
        let limit = 4;
        if (rank === '0') limit = redFives[suit];
        if (rank === '5' && suit !== 'z') limit = 4 - redFives[suit];
        const count = (counts.get(tile) || 0) + 1;
        if (count > limit) throw new Error(`${location} 的 ${tile} 数量与规则不符`);
        counts.set(tile, count);
    }
}

class PresetGame extends Game {
    qipai() {
        // 上游驱动按局序分为四堆，每堆用完会退回随机发牌。
        const { zhuangfeng, jushu } = this.model;
        const pile = this._shan[jushu];
        if (!pile || !pile.length) {
            throw new Error(`第 ${this.wallIndex} 组（从 0 计）牌山不足：场风 ${zhuangfeng}，第 ${jushu + 1} 局`);
        }
        super.qipai();
    }

    gangzimo() {
        if (this.wallMode === 'corrected') {
            // 复式墙 lunban(previousSeat) 选择下一座。杠不推进手番，
            // 因此传入杠者的上一座，尤其是大明杠后不能沿用上次摸牌者的队列。
            this.model.shan.lunban((this.model.lunban + 3) % 4);
        }
        super.gangzimo();
    }
}

function main() {
    const { values } = parseArgs({ options: {
        arm:    { type: 'string', default: 'b' },
        'wall-mode': { type: 'string', default: 'corrected' },
        input:  { type: 'string', short: 'i' },
        output: { type: 'string', short: 'o' },
        times:  { type: 'string', short: 't', default: '1' },
        skip:   { type: 'string', short: 's', default: '0' },
        rule:   { type: 'string', short: 'r', default: path.join(__dirname, '..', 'config', 'rule_tenhou.json') },
    } });
    const times = integerOption(values.times, 'times', 1);
    const skip = integerOption(values.skip, 'skip', 0);
    if (!values.input) throw new Error('请用 -i 或 --input 指定预生成的牌山 .json.gz');
    if (values.arm !== 'a' && values.arm !== 'b') throw new Error('--arm 的取值为 a 或 b');
    const wallMode = values['wall-mode'];
    if (!['corrected', 'legacy'].includes(wallMode)) throw new Error('--wall-mode 的取值为 corrected 或 legacy');

    const presets = JSON.parse(zlib.gunzipSync(fs.readFileSync(values.input)));
    if (!Array.isArray(presets)) throw new Error('牌山文件的顶层应为数组');
    if (times > presets.length - skip) {
        throw new Error(`文件含 ${presets.length} 组牌山，无法从序号 ${skip} 开始运行 ${times} 场`);
    }
    const rule = Majiang.rule(JSON.parse(fs.readFileSync(values.rule, 'utf8')));
    for (const suit of ['m', 'p', 's']) {
        const n = rule['赤牌']?.[suit];
        if (!Number.isInteger(n) || n < 0 || n > 4) throw new Error(`规则中的赤牌数无效：${suit}`);
    }
    for (let i = skip; i < skip + times; i++) {
        const preset = presets[i];
        if (!preset || !Number.isInteger(preset.qijia) || preset.qijia < 0 || preset.qijia > 3
            || !Array.isArray(preset.shan) || !preset.shan.length) {
            throw new Error(`第 ${i} 组牌山的起家或牌山列表无效`);
        }
        preset.shan.forEach((wall, j) => checkWall(wall, rule['赤牌'], `第 ${i} 组第 ${j} 副`));
    }

    const Player = values.arm === 'a' ? BaselinePlayer : TightPlayer;
    const players = Array.from({ length: 4 }, () => new Player());
    const paipu = [];
    if (values.output && fs.existsSync(values.output)) {
        const output = fs.realpathSync(values.output);
        if ([values.input, values.rule].some(file => fs.realpathSync(file) === output)) {
            throw new Error('输出文件与输入文件或规则文件同名');
        }
    }
    const callback = log => {
        paipu.push(log);
        if (!values.output) return;
        const checkpoint = values.output + '.' + process.pid + '.tmp';
        try {
            fs.writeFileSync(checkpoint, JSON.stringify(paipu));
            fs.renameSync(checkpoint, values.output);
        } finally {
            fs.rmSync(checkpoint, { force: true });
        }
    };
    console.log(`[${times}]`, new Date().toLocaleTimeString());
    for (let i = skip; i < skip + times; i++) {
        const game = new PresetGame(players, callback, rule).preset(presets[i]);
        game.wallIndex = i;
        game.wallMode = wallMode;
        game.model.title += ` #${paipu.length}`;
        game.do_sync();
        console.log(`[${skip + times - i - 1}]`, new Date().toLocaleTimeString(),
                    game._paipu.rank[0], game._paipu.point[0]);
    }
}

try {
    main();
} catch (error) {
    console.error(error.message);
    process.exitCode = 1;
}
