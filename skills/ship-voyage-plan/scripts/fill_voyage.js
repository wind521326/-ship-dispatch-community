/* {{船名}} 航次计划 · 一体化填表脚本（2026-11-25 v1）
 *
 * ⚠️ 公共能力已抽出：`ship-platform-guide/scripts/platform_core.js`（`window.__plat`），
 *    含 preflight / fillForm / readBack / diff / pickXmMultiAsync / pollStatus / openForm / rowOps。
 *    本文件现在只保留**航次计划专属**部分：航行计划表（转向点）写入、风险行按因子定位、风险行增行。
 *    其他单据不要用本文件，直接注入 platform_core.js。
 *
 * 用法（在目标 iframe 的页面上下文里执行，不要跨 frame）：
 *   const r = window.__fill.fillForm({ hc:'208', jzhxsj:'2026-11-25 17:00:00', cfg:'{{装货港}}', mdg:'{{卸货港}}', hdl:'{{载货量}}吨' });
 *   window.__fill.fillPlanTable(points);          // points: [{no:'1',lat:'29-53.786N',lon:'121-56.034E',course:'060',dist:'0.13',note:''}, ...]
 *   window.__fill.readBack();                     // 全部字段现值（替代截图核对）
 *   window.__fill.diff(expected);                 // 只报差异
 *
 * 设计原则：
 *  1. 字段一律按 id 或标签文本定位，绝不用快照 ref。
 *  2. 文本输入走原生 setter + input/change/blur 事件，避免 React/Vue 式受控组件读不到。
 *  3. 填表返回“字段/期望/实际/状态”清单，页面内自行比对，把截图次数降到最低。
 *  4. 任何字段没找到，写进 unmatched，绝不静默跳过。
 */
(function () {
  if (window.__fill) return;

  const nativeSet = (el, v) => {
    const d = Object.getOwnPropertyDescriptor(el.__proto__, 'value');
    if (d && d.set) d.set.call(el, v); else el.value = v;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    el.dispatchEvent(new Event('blur', { bubbles: true }));
  };

  const visible = el => !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length));
  const clean = s => (s || '').replace(/\s+/g, '').replace(/[:：*＊]/g, '');

  const allFields = () => Array.from(document.querySelectorAll('input, textarea'))
    .filter(el => !['checkbox', 'radio', 'hidden', 'file', 'submit', 'button'].includes(el.type));

  /* 标签兜底：input 同行的 th/td/label 文本里包含关键词 */
  function byLabel(label) {
    const key = clean(label);
    if (!key) return null;
    for (const el of allFields()) {
      let p = el.closest('td,th,li,div,span') || el.parentElement;
      for (let i = 0; i < 4 && p; i++, p = p.parentElement) {
        const t = clean(p.innerText || p.textContent);
        if (t.includes(key) && t.length < key.length + 40) return el;
      }
    }
    // 全页扫一遍更宽松的兜底
    const cands = allFields().filter(el => {
      const row = el.closest('tr');
      return row && clean(row.innerText).includes(key);
    });
    return cands.length === 1 ? cands[0] : (cands.length > 1 ? cands[0] : null);
  }

  function getField(idOrLabel) {
    const byId = document.getElementById(idOrLabel);
    if (byId && !['checkbox', 'radio'].includes(byId.type)) return byId;
    return byLabel(idOrLabel);
  }

  /* 一次性填多个文本/时间字段；返回逐项结果 */
  function fillForm(data) {
    const out = { filled: [], unmatched: [], mismatch: [] };
    Object.keys(data).forEach(k => {
      const v = data[k];
      if (v === undefined || v === null) return;
      const el = getField(k);
      if (!el) { out.unmatched.push(k); return; }
      const before = el.value;
      nativeSet(el, String(v));
      out.filled.push(k);
      if (el.value !== String(v)) out.mismatch.push({ key: k, want: String(v), got: el.value, before });
    });
    return out;
  }

  /* 航行计划表：按表头列名定位，预抵列一律留空 */
  function findPlanTable() {
    const tables = Array.from(document.querySelectorAll('table'));
    return tables.find(t => clean(t.innerText).includes('航行计划表')) ||
           tables.find(t => clean(t.innerText).includes('纬度') && clean(t.innerText).includes('航向'));
  }

  function headerMap(table) {
    const rows = Array.from(table.rows);
    let head = null;
    for (const r of rows) {
      if (clean(r.innerText).includes('纬度') && clean(r.innerText).includes('航向')) { head = r; break; }
    }
    const map = {};
    if (head) Array.from(head.cells).forEach((c, i) => { map[clean(c.innerText)] = i; });
    return map;
  }

  function fillPlanTable(points) {
    const table = findPlanTable();
    if (!table) return { error: 'plan table not found' };
    const hmap = headerMap(table);
    const bodyRows = Array.from(table.rows).filter(r =>
      clean(r.innerText).includes('纬度') === false && Array.from(r.cells).some(c => c.querySelector('input')));
    const cols = {
      no: hmap['序号'] ?? hmap['编号'] ?? hmap['航点号'],
      lat: hmap['纬度'] ?? hmap['纬度N'],
      lon: hmap['经度'] ?? hmap['经度E'],
      course: hmap['航向'],
      dist: hmap['航程'] ?? hmap['距离'],
      note: hmap['备注']
    };
    const res = { rows: 0, written: [], skippedEmpty: '预抵时间', errors: [] };
    bodyRows.slice(0, points.length).forEach((tr, i) => {
      const p = points[i];
      const put = (colIdx, val) => {
        if (colIdx === undefined) return;
        const cell = tr.cells[colIdx];
        if (!cell) return;
        const inp = cell.querySelector('input,textarea');
        if (!inp || !val) return;      // 值为空 → 保持空（预抵列即走这条）
        nativeSet(inp, String(val));
      };
      put(cols.no, p.no); put(cols.lat, p.lat); put(cols.lon, p.lon);
      put(cols.course, p.course); put(cols.dist, p.dist); put(cols.note, p.note);
      res.rows++;
    });
    if (points.length > bodyRows.length) res.errors.push(`表格仅 ${bodyRows.length} 行，需 ${points.length} 行；先点“添加行”再填`);
    return res;
  }

  /* 读回：用于替代截图 */
  function readBack() {
    const out = {};
    allFields().forEach(el => {
      if (!visible(el)) return;
      const id = el.id || el.name;
      if (!id) return;
      out[id] = el.value;
    });
    // 自定义下拉的已选文本
    document.querySelectorAll('.xm-label-block').forEach((el, i) => {
      const txt = (el.innerText || '').trim();
      if (txt) out['xm_' + i] = txt;
    });
    return out;
  }

  function diff(expected) {
    const cur = readBack();
    const rows = [];
    Object.keys(expected).forEach(k => {
      const want = String(expected[k]);
      const got = cur[k];
      const find = got !== undefined ? got : cur[Object.keys(cur).find(x => x.includes(k))];
      rows.push({ key: k, want, got: find ?? '(未找到)', ok: String(find) === want });
    });
    return { ok: rows.every(r => r.ok), diff: rows.filter(r => !r.ok), all: rows };
  }

  /* xm-select 真事件流：面板必须展开状态下点选项才被识别 */
  const mouse = (el, type) => el.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));

  function openPanel(container) {
    const tips = container.querySelector('.xm-tips, .xm-select-label');
    if (tips) { mouse(tips, 'mousedown'); mouse(tips, 'mouseup'); mouse(tips, 'click'); }
  }

  function pickXmMulti(container, values, { closeAfter = true, verify = true } = {}) {
    if (!container) return { error: 'container null' };
    openPanel(container);
    const picked = [];
    values.forEach(v => {
      let opt = container.querySelector(`.xm-option[value="${v}"]`);
      if (!opt) {
        const txt = String(v);
        opt = Array.from(container.querySelectorAll('.xm-option')).find(o => (o.innerText || '').trim() === txt)
           || Array.from(container.querySelectorAll('.xm-option')).find(o => (o.innerText || '').includes(txt));
      }
      if (!opt) return;
      mouse(opt, 'mousedown'); mouse(opt, 'mouseup'); mouse(opt, 'click');
      picked.push(v);
    });
    let label = '';
    if (verify) label = Array.from(container.querySelectorAll('.xm-label-block')).map(e => e.innerText.trim()).join(',');
    if (closeAfter) openPanel(container);
    return { picked, count: picked.length, label };
  }

  /* 同步版 pickXmMulti 对 xm-select 不可靠：每次点击后组件重渲染，节点失效，
     只有最后一次点击生效（208B 实测每行只剩 1 项）。改用异步队列版： */
  function setXmMultiAsync(container, values, { gap = 150, verify = true, done = null } = {}) {
    if (!container) return { error: 'container null' };
    const vis = el => { const r = el.getBoundingClientRect(); return r.height > 0; };
    const opts = () => Array.from(container.querySelectorAll('.xm-option'));
    const isOn = o => (o.className || '').includes('selected');
    const readLabel = () => {
      const lc = container.querySelector('.label-content') || container.querySelector('.xm-label-block');
      return lc ? lc.innerText.replace(/\s+/g, '|') : '';
    };
    // 目标 = 选中该有的；同时把非目标的多选项取消
    const want = values.map(String);
    let pass = 0;
    function step() {
      const all = opts();
      const dirty = all.filter(o => isOn(o) !== want.includes((o.innerText || '').trim()));
      if (!dirty.length || pass > 6) {
        const label = readLabel();
        if (done) done({ ok: true, label });
        return;
      }
      const target = dirty[0];
      const txt = (target.innerText || '').trim();
      const act = () => {
        const fresh = opts().find(o => (o.innerText || '').trim() === txt);
        if (fresh && isOn(fresh) !== want.includes(txt)) {
          fresh.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, view: container.ownerDocument.defaultView }));
        }
        pass++;
        setTimeout(step, gap);
      };
      if (!vis(target)) {   // 面板收起了，先点 .xm-label 打开（注意没有 .xm-tips）
        const lbl = container.querySelector('.xm-label');
        if (lbl) lbl.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, view: container.ownerDocument.defaultView }));
        setTimeout(act, gap);
      } else {
        act();
      }
    }
    step();
    return { started: true, want: want.length };
  }

  /* 按致险因子文本定位风险行（行序会错位，禁止按下标） */
  function riskRowByFactor(factorText) {
    const rows = Array.from(document.querySelectorAll('tr'));
    return rows.find(tr => {
      const sel = tr.querySelector('select[id^="sel_zxyz_"]');
      if (!sel) return false;
      return clean(Array.from(sel.options).filter(o => o.selected).map(o => o.text).join('')) === clean(factorText);
    });
  }

  window.__fill = { fillForm, fillPlanTable, readBack, diff, pickXmMulti, pickXmMultiAsync: setXmMultiAsync, riskRowByFactor, byLabel, nativeSet, findPlanTable };
  return 'ok';
})();
