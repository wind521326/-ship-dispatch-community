#!/usr/bin/env python3
"""三条固定航线取点工具（2026-11-26）

数据源：ship-nautical-knowledge/references/routes/route-*.json
（三份同结构，编号/纬度/经度/航向/距离/备注 六列，预抵列不存在，填表时整列留空）

用法：
  python3 scripts/points.py list                     # 列出三条航线与点数、总里程、预抵偏移
  python3 scripts/points.py dump out                 # 输出可直接喂给 __fill.fillPlanTable 的 JSON
  python3 scripts/points.py summary back_w           # 只打印摘要（首末点、桥区备注）
  python3 scripts/points.py js out                   # 输出单行 JS 数组字面量，粘到页面 js() 里

dir 取值：out（去程）/ back_e（返程①{{卸货港}}—东口—{{装货港}}）/ back_w（返程②{{卸货港}}—{{卸货港}}东—{{西口门}}—{{装货港}}）/ back_ww（返程③{{卸货港}}—西口—{{装货港}}）
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
SKILLS_ROOT = os.path.dirname(SKILL_ROOT)
ROUTES_DIR = os.path.join(SKILLS_ROOT, 'ship-nautical-knowledge', 'references', 'routes')
ALIAS = {'out': 'route-out.json', 'back_e': 'route-back-e.json', 'back_w': 'route-back-w.json',
         'back_ww': 'route-back-ww.json', 'ww': 'route-back-ww.json',
         'e': 'route-back-e.json', 'w': 'route-back-w.json'}


def load(key):
    fn = ALIAS.get(key)
    if not fn:
        raise SystemExit(f'未知方向 {key}，取 out / back_e / back_w / back_ww')
    path = os.path.join(ROUTES_DIR, fn)
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def to_points(d):
    """[no, lat, lon, course, dist, note] → fillPlanTable 需要的对象数组"""
    out = []
    for p in d['points']:
        out.append({'no': p[0], 'lat': p[1], 'lon': p[2],
                    'course': p[3], 'dist': p[4], 'note': p[5]})
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    if cmd == 'list':
        for k in ('out', 'back_e', 'back_w', 'back_ww'):
            d = load(k)
            print(f"{k:7s} {d['nm']:>6} nm  T+{d['eta_offset_h']:<4} {len(d['points']):>2} 点  {d['label']}")
        return
    key = sys.argv[2] if len(sys.argv) > 2 else 'out'
    d = load(key)
    if cmd == 'dump':
        print(json.dumps(to_points(d), ensure_ascii=False))
    elif cmd == 'js':
        print(json.dumps(to_points(d), ensure_ascii=False, separators=(',', ':')))
    elif cmd == 'summary':
        print(f"{d['label']}\n总航程 {d['nm']} nm（分段累计 {d['nm_sum']}）  预抵偏移 T+{d['eta_offset_h']}")
        print(f"首点 {d['points'][0][1]} {d['points'][0][2]} {d['points'][0][5]}")
        print(f"末点 {d['points'][-1][1]} {d['points'][-1][2]} {d['points'][-1][5]}")
        for n in d.get('notes', []):
            print(f"- {n}")
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
