#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""时间台账追加器（2026-12-31 周度巡检整改：治「尾追致台账顺序恒红」）。

病根：各轮用 `>>` 把新记录追加到文件尾，台账变「顶新底旧＋底部又掺新」，
ledger_guard 恒报「首行日期早于末行」，连带 publish/sync_rules 被拦（2026-12-27、12-31 两次复现）。
正解：一律用本脚本追加，按日期倒序插到同日期区块顶部（最新在最上），并拒重复整行。

用法：
  python3 ledger_add.py '<整行 Markdown 记录>'   # 单行 6 字段：| YYYY-MM-DD | 标题 | 起 | 止 | 耗时 | 结论 |
  cat row.txt | python3 ledger_add.py -
  python3 ledger_add.py --selftest
"""
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.normpath(os.path.join(HERE, '..', 'references', 'daily-time-ledger.md'))
ROW_RE = re.compile(r'^\|\s*(\d{4}-\d{2}-\d{2})\s*\|')


def add_row(path, row):
    row = row.strip()
    if not row or '\n' in row:
        raise SystemExit('记录必须是单行非空文本')
    m = ROW_RE.match(row)
    if not m:
        raise SystemExit('记录需以 | YYYY-MM-DD | 开头（6 字段制）')
    if row.count('|') < 7:
        raise SystemExit('记录至少 6 字段：| 日期 | 标题 | 起 | 止 | 耗时 | 结论 |')
    lines = open(path, encoding='utf-8').read().splitlines()
    idx = [i for i, l in enumerate(lines) if ROW_RE.match(l)]
    if not idx:
        raise SystemExit('台账里找不到记录行')
    if row in [lines[i].strip() for i in idx]:
        raise SystemExit('重复记录：台账里已有同一行（拒重复追加）')
    date = m.group(1)
    pos = None
    for i in idx:
        if ROW_RE.match(lines[i]).group(1) <= date:
            pos = i
            break
    if pos is None:
        pos = idx[-1] + 1
    lines.insert(pos, row)
    open(path, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    return pos + 1


def selftest():
    ok = True
    with tempfile.TemporaryDirectory() as T:
        p = os.path.join(T, 'ledger.md')
        open(p, 'w', encoding='utf-8').write(
            '# 表头说明\n'
            '| 2026-12-31 | 甲 | 10:00 | 10:05 | 00:05 | 最新 |\n'
            '| 2026-12-29 | 乙 | 09:00 | 09:10 | 00:10 | 中间 |\n'
            '| 2026-12-27 | 丙 | 08:00 | 08:05 | 00:05 | 最旧 |\n')
        add_row(p, '| 2026-12-30 | 丁 | 11:00 | 11:01 | 00:01 | 插入中间 |')
        add_row(p, '| 2026-12-31 | 戊 | 12:00 | 12:01 | 00:01 | 同日置顶 |')
        got = [l.split('|')[1].strip() for l in open(p, encoding='utf-8').read().splitlines() if ROW_RE.match(l)]
        exp = ['2026-12-31', '2026-12-31', '2026-12-30', '2026-12-29', '2026-12-27']
        # 同日区块内新行在最上
        rows = [l for l in open(p, encoding='utf-8').read().splitlines() if ROW_RE.match(l)]
        if got != exp or '戊' not in rows[0]:
            print('❌ 排序/插入位置错：%s' % got); ok = False
        try:
            add_row(p, rows[0])
            print('❌ 重复行未拦住'); ok = False
        except SystemExit:
            pass
    print('SELFTEST PASS' if ok else 'SELFTEST FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a:
        raise SystemExit(__doc__)
    if a[0] == '--selftest':
        sys.exit(selftest())
    row = sys.stdin.read() if a[0] == '-' else a[0]
    line = add_row(LEDGER, row)
    print('已插入台账第 %d 行（按日期倒序，最新在最上）' % line)
