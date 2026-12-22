#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
风险评估随机取行（航次计划专用）

用法：
  python3 pick_risk.py --leg back_w                 # 随机 6 或 7 行
  python3 pick_risk.py --leg out --count 7
  python3 pick_risk.py --leg back_w --season 冬 --seed 20261127
  python3 pick_risk.py --leg back_w --out /tmp/risk.json

输出：{"template": "BACK-W-W", "count": 7, "rows": [{factor, desc, p, s, value, level, events, measures}, ...]}
行内 factor 为平台下拉的精确文本（分组/名称），events 为风险事件名称（GUID 由脚本按文本反查）。
"""
import argparse, json, os, random, sys

BASE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(BASE, '..', 'references', 'templates', 'risk-templates.json')

SEASON_OF_MONTH = {1: '冬', 2: '冬', 3: '春', 4: '春', 5: '春',
                   6: '夏', 7: '夏', 8: '夏', 9: '夏', 10: '秋', 11: '冬', 12: '冬'}
# 11 月按冬（冷空气季），与用户口径一致


def load():
    with open(LIB, encoding='utf-8') as f:
        return json.load(f)


def pick(leg, count=None, season=None, seed=None):
    lib = load()
    tpls = [t for t in lib['templates'] if t['leg'] in (leg, 'any')]
    if season:
        prefer = [t for t in tpls if t['season'] in (season, 'any')]
        tpls = prefer or tpls
    rnd = random.Random(seed)
    tpl = rnd.choice(tpls)
    rows = [dict(r) for r in tpl['rows']]

    must = lib['random_pick']['must_have_by_leg'].get(leg, [])
    n = count or rnd.choice([6, 7])

    if len(rows) > n:
        keep = [r for r in rows if r['factor'] in must]
        rest = [r for r in rows if r['factor'] not in must]
        rnd.shuffle(rest)
        rows = keep + rest[:max(0, n - len(keep))]
    elif len(rows) < n:
        pool = []
        for t in tpls:
            if t['id'] == tpl['id']:
                continue
            for r in t['rows']:
                if r['factor'] not in [x['factor'] for x in rows] and r['factor'] not in [x['factor'] for x in pool]:
                    pool.append(dict(r))
        rnd.shuffle(pool)
        rows += pool[:n - len(rows)]

    order = rnd.sample(range(len(rows)), len(rows))
    rows = [rows[i] for i in order]
    return {'template': tpl['id'], 'count': len(rows), 'rows': rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--leg', required=True, choices=['out', 'back_e', 'back_w'])
    ap.add_argument('--count', type=int, choices=[6, 7])
    ap.add_argument('--season', choices=['冬', '春', '夏', '秋'])
    ap.add_argument('--seed', type=int)
    ap.add_argument('--month', type=int, help='按月自动定季节，如 11')
    ap.add_argument('--out', help='输出文件路径，缺省打印到屏幕')
    a = ap.parse_args()

    season = a.season
    if not season and a.month:
        season = SEASON_OF_MONTH.get(a.month)
    res = pick(a.leg, a.count, season, a.seed)
    text = json.dumps(res, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            f.write(text)
        print(f'已写出 {a.out}：模板 {res["template"]}，{res["count"]} 行 -> ' +
              '、'.join(r['factor'].split('/')[-1] for r in res['rows']))
    else:
        print(text)


if __name__ == '__main__':
    main()
