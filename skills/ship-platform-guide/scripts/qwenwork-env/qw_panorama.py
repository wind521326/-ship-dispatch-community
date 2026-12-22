#!/usr/bin/env python3
# qw_panorama.py — 三单全景真读（QwenWork playwright 现成件，2026-12-22 228B 轮实测沉淀）
# 前提：default 会话已登录任一账号（用 qw_login.py）。输出 自查/指令li1/计划li2/会议 四组行文本。
import subprocess, json, re


def runcode(js, timeout=150):
    out = subprocess.run(['playwright-cli', 'run-code', js], capture_output=True, text=True, timeout=timeout)
    s = out.stdout + out.stderr
    m = re.search(r'### Result\n(.*?)(?:\n###|\Z)', s, re.S)
    if not m:
        return {'_raw': s[-400:]}
    raw = m.group(1).strip()
    try:
        v = json.loads(raw)
        if isinstance(v, str):
            v = json.loads(v)
        return v
    except Exception:
        return {'_raw': raw[:600]}


JS = """async page => {
  const mf = page.frames().find(f => f.url().includes('Main.html'));
  const out = {};
  const go = async (path, key) => { await mf.evaluate(a => changeMainFrameUrl(a[0], a[1]), [path, key]); await page.waitForTimeout(5000); };
  const readRows = async (frag, n) => {
    const hits = [];
    for (const fr of page.frames()) {
      const u = fr.url();
      if (!u.includes(frag) || u.startsWith('about:')) continue;
      try {
        const rows = await fr.evaluate(k => ({
          href: location.href.split('/').pop(),
          rows: [...document.querySelectorAll('tr')].slice(0, k).map(r => [...r.cells].map(c => (c.innerText || '').trim().replace(/\\s+/g, ' ')).join(' | ')).filter(x => x.length > 3)
        }), n || 14);
        if (rows.rows && rows.rows.length) hits.push(rows);
      } catch (e) {}
    }
    hits.sort((a, b) => b.rows.length - a.rows.length);
    return hits[0] || {href: null, rows: []};
  };
  await go('./GJXCZ/CBZCJCList.html?r=p1', 'khqzc');
  out.self = await readRows('khqzclist');
  await go('./GJXCZ/cbhczljhList.html?r=p2', 'cbhczljh');
  out.li1 = await readRows('CBHCZLList', 10);
  const shell = page.frames().find(f => f.url().includes('cbhczljhList'));
  if (shell) { try { await shell.evaluate(() => { const el = document.querySelector('#li2'); if (el) el.click(); }); } catch (e) {} await page.waitForTimeout(5000); }
  out.li2 = await readRows('CBHCJHList', 10);
  await go('./GJXCZ/CBHYJLList.html?r=p3', 'gscbaqlh');
  out.meet = await readRows('CBHYJLList');
  return JSON.stringify(out);
}"""

r = runcode(JS)
for k in ('self', 'li1', 'li2', 'meet'):
    v = r.get(k) or {}
    print('====', k, v.get('href'))
    for line in (v.get('rows') or [])[:8]:
        print('  ', line[:180])
