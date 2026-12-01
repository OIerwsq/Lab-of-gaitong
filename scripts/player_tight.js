/*
 *  实验变体玩家: 收紧副露
 *
 *  基线: mahjong-ai/lib/player.js (commit e75a972)
 *  本文件复制其 select_fulou (原 :129-217), 唯一改动:
 *    向听>=3 分支的候选面子去掉吃牌(原 :183-184 的 .concat(get_chi_mianzi)),
 *    即"远听时只碰不吃"。碰候选原本排在吃之前, 故效果等价于
 *    "仅当吃牌才能降役あり向听时不再鸣牌"。其余逻辑与原版逐行一致。
 *  不修改 get_chi_mianzi 本身, 以免污染 this.xiangting / eval_fulou 的估计。
 */
"use strict";

const Majiang = require('../mahjong-ai/node_modules/@kobalab/majiang-core');
const Player  = require('../mahjong-ai/lib/player');

module.exports = class PlayerTight extends Player {

    select_fulou(dapai, info) {

        let n_xiangting = Majiang.Util.xiangting(this.shoupai);
        if (this._model.shoupai.find(s=>s.lizhi) && n_xiangting >= 3) return;

        let d = ['','+','=','-'][(4 + this._model.lunban - this._menfeng) % 4];
        let p = dapai.p.slice(0,2) + d;

        if (n_xiangting < 3) {

            let mianzi = this.get_gang_mianzi(this.shoupai, p)
                            .concat(this.get_peng_mianzi(this.shoupai, p))
                            .concat(this.get_chi_mianzi(this.shoupai, p));
            if (! mianzi.length) return;

            let fulou;
            let paishu = this._suanpai.get_paishu();
            let max    = this.eval_shoupai(this.shoupai, paishu, '');

            if (info) {
                info.push({
                    m: '', n_xiangting: n_xiangting, ev: max,
                    shoupai: this.shoupai.toString()
                });
            }

            for (let m of mianzi) {
                let shoupai = this.shoupai.clone().fulou(m);
                let x = Majiang.Util.xiangting(shoupai);
                if (x >= 3) continue;

                let ev = this.eval_shoupai(shoupai, paishu);

                if (info && ev > 0) {
                    info.push({
                        m: m, n_xiangting: x, ev: ev,
                        shoupai: shoupai.toString()
                    });
                }

                if (this._model.shoupai.find(s=>s.lizhi)) {
                    if (x  > 0 && ev < 750) continue;
                    if (x == 0 && ev < 250) continue;
                }

                if (ev - max > 0.0000001) {
                    max   = ev;
                    fulou = m;
                }
            }
            return fulou;
        }
        else {

            // 唯一改动: 去掉 .concat(this.get_chi_mianzi(this.shoupai, p))
            let mianzi = this.get_peng_mianzi(this.shoupai, p);
            if (! mianzi.length) return;

            n_xiangting = this.xiangting(this.shoupai);

            let paishu;
            if (info) {
                paishu = this._suanpai.get_paishu();
                let ev = this.eval_shoupai(this.shoupai, paishu);
                let n_tingpai = Majiang.Util.tingpai(this.shoupai)
                                    .map(p => this._suanpai._paishu[p[0]][p[1]])
                                    .reduce((x, y)=> x + y, 0);
                info.push({
                    m: '', n_xiangting: n_xiangting, ev: ev,
                    n_tingpai: n_tingpai, shoupai: this.shoupai.toString()
                });
            }

            for (let m of mianzi) {
                let shoupai = this.shoupai.clone().fulou(m);
                let x = this.xiangting(shoupai);
                if (x >= n_xiangting) continue;

                if (info) {
                    info.push({
                        m: m, n_xiangting: x,
                        shoupai: shoupai.toString()
                    });
                }

                return m;
            }
        }
    }
};