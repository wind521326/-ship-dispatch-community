/* {{船名}} · 航运安全管理平台公共脚本（platform_core.js，2026-11-25 v1）
 *
 * 定位：全平台通用，任何业务单据（航次计划/开航前自查/航次会议/培训/维护/演练/港口报告）都能直接用。
 *       各单据技能只维护自己的“字段 id 表 + 业务模板”，不再各自重写填表代码。
 *
 * 注入方式（同源，可跨层 eval）：
 *   1) 外层页面（mainpage.aspx）：直接执行本文件 → window.__plat 可用
 *   2) 内层业务页：外层 JS 里取到目标 window 后执行 `w.eval(平台脚本源码)`，
 *      或在外层执行 `window.__plat.inject(w.targetWindow)` 由脚本自行 eval。
 *
 * 用法：
 *   __plat.check()                     → {loggedIn, needRelogin, frames, hits}
 *   __plat.locate('航行计划表')         → [{path, depth, url}]
 *   __plat.rebind('航次计划')           → 崩溃/白屏后重新定位最内层业务 frame
 *   __plat.fillForm({tx_hc:'208B', ...})→ {filled, unmatched, mismatch}（unmatched 必须处理，不许静默跳过）
 *   __plat.readBack()                  → {字段id: 值}，用来替代截图
 *   __plat.diff({tx_hc:'208B'})        → {ok, diff[]}
 *   __plat.pickXmMultiAsync(box, ['船损','船舶碰撞']) → xm-select 多选（必须用异步版）
 *   __plat.clickBtn('btn_save')        → 派发 mousedown/up/click 真事件链
 *   __plat.pollStatus(kw, /待岸基/, 8000)→ 400ms 短轮询，返回 {ok, text, waited}
 *
 * 列表页（在列表 window 上执行）：
 *   __plat.openForm(id, 'add'|'edit'|'see'|'cybzrqr', '001'|'002')
 *   __plat.refreshList()               → 调列表自带 searchList()
 *   __plat.rowByText('208B')           → 返回该行 DOM（读状态与操作列）
 */
(function () {
  const G = (typeof window !== 'undefined') ? window : this;
  if (G.__plat) return 'already';

  /* ---------- 基础工具 ---------- */
  const clean = s => (s || '').replace(/\s+/g, '').replace(/[:：*＊]/g, '');
  const visible = el => !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length));
  const mouse = (el, type) => el.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: G }));

  const nativeSet = (el, v) => {
    const d = Object.getOwnPropertyDescriptor(el.__proto__, 'value');
    if (d && d.set) d.set.call(el, v); else el.value = v;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    el.dispatchEvent(new Event('blur', { bubbles: true }));
  };

  const allFields = () => Array.from(document.querySelectorAll('input, textarea'))
    .filter(el => !['checkbox', 'radio', 'hidden', 'file', 'submit', 'button'].includes(el.type));

  /* ---------- 预检 / 自愈 ---------- */
  const LOGIN_HINTS = ['用户名', '密码', '验证码', '登 录', '登录'];

  function isLoginPage(doc) {
    try {
      const t = (doc.body && doc.body.innerText) || '';
      return LOGIN_HINTS.some(h => t.includes(h)) && t.length < 400;
    } catch (e) { return false; }
  }

  function scanDoc(doc, depth, path, out) {
    out.frames.push({ path, url: doc.location && doc.location.href, title: doc.title });
    const t = (doc.body && doc.body.innerText) || '';
    out.text += ' ' + t.slice(0, 3000);
    doc.querySelectorAll('iframe').forEach((f, i) => {
      let d = null;
      try { d = f.contentDocument; } catch (e) { d = null; }
      if (!d) { out.frames.push({ path: path + '/f' + i, url: f.src, note: 'cross-origin 或未加载' }); return; }
      if (depth < 4) scanDoc(d, depth + 1, path + '/f' + i, out);
    });
  }

  function check() {
    const out = { frames: [], text: '' };
    scanDoc(document, 0, 'L0', out);
    const login = isLoginPage(document);
    return {
      loggedIn: !login,
      needRelogin: login,
      url: location.href,
      textHead: out.text.replace(/\s+/g, ' ').trim().slice(0, 200),
      frames: out.frames
    };
  }

  function locate(keyword) {
    const found = [];
    (function walk(doc, depth, path) {
      const t = (doc.body && doc.body.innerText) || '';
      if (t.includes(keyword)) found.push({ path, depth, url: doc.location && doc.location.href });
      doc.querySelectorAll('iframe').forEach((f, i) => {
        let d = null; try { d = f.contentDocument; } catch (e) { d = null; }
        if (d && depth < 4) walk(d, depth + 1, path + '/f' + i);
      });
    })(document, 0, 'L0');
    return found;
  }

  function rebind(keyword) {
    const hits = locate(keyword || '');
    if (!hits.length) return { ok: false, msg: '未找到业务 frame，可能已跳登录页', needRelogin: isLoginPage(document) };
    const deepest = hits.sort((a, b) => b.depth - a.depth)[0];
    return { ok: true, path: deepest.path, depth: deepest.depth, url: deepest.url };
  }

  /* ---------- 字段定位与填表 ---------- */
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
    const cands = allFields().filter(el => {
      const row = el.closest('tr');
      return row && clean(row.innerText).includes(key);
    });
    return cands.length ? cands[0] : null;
  }

  function getField(idOrLabel) {
    const byId = document.getElementById(idOrLabel);
    if (byId && !['checkbox', 'radio'].includes(byId.type)) return byId;
    return byLabel(idOrLabel);
  }

  function fillForm(data) {
    const out = { filled: [], unmatched: [], mismatch: [] };
    Object.keys(data || {}).forEach(k => {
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

  function readBack() {
    const out = {};
    allFields().forEach(el => {
      if (!visible(el)) return;
      const id = el.id || el.name;
      if (!id) return;
      out[id] = el.value;
    });
    document.querySelectorAll('.label-content, .xm-label-block').forEach((el, i) => {
      const txt = (el.innerText || '').trim();
      if (txt) out['xm_' + i] = txt;
    });
    return out;
  }

  function diff(expected) {
    const cur = readBack();
    const rows = Object.keys(expected || {}).map(k => {
      const want = String(expected[k]);
      const got = cur[k] !== undefined ? cur[k] : cur[Object.keys(cur).find(x => x.includes(k))];
      return { key: k, want, got: (got === undefined ? '(未找到)' : got), ok: String(got) === want };
    });
    return { ok: rows.every(r => r.ok), diff: rows.filter(r => !r.ok), all: rows };
  }

  /* ---------- xm-select ---------- */
  function openXmPanel(box) {
    if (!box) return;
    const entry = box.querySelector('.xm-tips') || box.querySelector('.xm-label') || box.querySelector('.xm-select-label');
    if (entry) { mouse(entry, 'mousedown'); mouse(entry, 'mouseup'); mouse(entry, 'click'); }
  }

  function xmSelected(box) {
    if (!box) return [];
    return Array.from(box.querySelectorAll('.xm-option'))
      .filter(o => (o.className || '').includes('selected'))
      .map(o => (o.innerText || '').trim());
  }

  function xmLabel(box) {
    if (!box) return '';
    const el = box.querySelector('.label-content') || box.querySelector('.xm-label-block');
    return el ? (el.innerText || '').replace(/\s+/g, '|') : xmSelected(box).join('|');
  }

  /* 多选：异步队列（同步连点必失败，组件每次点击都重渲染，只保最后一项） */
  function pickXmMultiAsync(box, values, opts) {
    if (!box) return { error: 'box null' };
    const o = Object.assign({ gap: 150, maxPass: 8, done: null }, opts || {});
    const want = (values || []).map(String);
    const vis = el => { const r = el.getBoundingClientRect(); return r.height > 0; };
    const opts_ = () => Array.from(box.querySelectorAll('.xm-option'));
    const isOn = el => (el.className || '').includes('selected');
    let pass = 0;
    (function step() {
      const dirty = opts_().filter(el => {
        const txt = (el.innerText || '').trim();
        return isOn(el) !== want.includes(txt);
      });
      if (!dirty.length || pass > o.maxPass) {
        const label = xmLabel(box);
        if (o.done) o.done({ ok: true, label, selected: xmSelected(box) });
        return;
      }
      const target = dirty[0];
      const txt = (target.innerText || '').trim();
      const act = () => {
        const fresh = opts_().find(el => (el.innerText || '').trim() === txt);
        if (fresh && isOn(fresh) !== want.includes(txt)) mouse(fresh, 'click');
        pass++;
        setTimeout(step, o.gap);
      };
      if (!vis(target)) { openXmPanel(box); setTimeout(act, o.gap); } else { act(); }
    })();
    return { started: true };
  }

  /* ---------- 按钮 / 保存 / 轮询 ---------- */
  function clickBtn(idOrEl) {
    const el = typeof idOrEl === 'string' ? document.getElementById(idOrEl) : idOrEl;
    if (!el) return { ok: false, msg: 'button not found: ' + idOrEl };
    ['mousedown', 'mouseup', 'click'].forEach(t => mouse(el, t));
    return { ok: true, text: (el.innerText || el.value || '').trim() };
  }

  function saveForm(btnId) { return clickBtn(btnId || 'btn_save'); }
  function submitForm(btnId) { return clickBtn(btnId || 'btn_submit'); }

  /* 短轮询：替代固定 sleep 9 秒 */
  function pollStatus(keyword, expect, timeoutMs) {
    // 注意：跨 frame 传入的 RegExp 用 instanceof 判断会失败（构造器不同），改判 source
    const re = (expect && typeof expect.source === 'string')
      ? new RegExp(expect.source, expect.flags || '')
      : new RegExp(String(expect === undefined ? '' : expect));
    const limit = timeoutMs || 8000;
    const t0 = Date.now();
    return new Promise(resolve => {
      (function tick() {
        let found = '';
        (function walk(doc) {
          // 优先按表格行匹配（列表状态常在 tr 里，innerText 会把每格拆成多行）
          Array.from(doc.querySelectorAll('table tbody tr')).forEach(tr => {
            if (found) return;
            const t = (tr.innerText || '').replace(/\s+/g, '|');
            if (keyword && t.includes(keyword) && re.test(tr.innerText || '')) found = t;
          });
          if (!found) {
            const t = (doc.body && doc.body.innerText) || '';
            if (keyword && t.includes(keyword) && re.test(t)) {
              const line = t.split('\n').map(s => s.trim()).find(s => s.includes(keyword) && re.test(s));
              if (line) found = line.replace(/\s+/g, '|');
            }
          }
          doc.querySelectorAll('iframe').forEach(f => {
            let d = null; try { d = f.contentDocument; } catch (e) { d = null; }
            if (d) walk(d);
          });
        })(document);
        if (found) return resolve({ ok: true, text: found, waited: Date.now() - t0 });
        if (Date.now() - t0 >= limit) return resolve({ ok: false, text: '', waited: Date.now() - t0 });
        setTimeout(tick, 400);
      })();
    });
  }

  /* ---------- 列表页辅助 ---------- */
  function openForm(id, doType, hjbm) {
    if (typeof G.getInfo !== 'function') return { ok: false, msg: '本页没有 getInfo，确认在列表页 iframe 内' };
    G.getInfo(id, doType || 'edit', hjbm || '001', '2');
    return { ok: true, id, do: doType };
  }

  function refreshList() {
    if (typeof G.searchList === 'function') { G.searchList(); return { ok: true }; }
    const btn = document.getElementById('BtnSearch');
    if (btn) { clickBtn(btn); return { ok: true, by: 'BtnSearch' }; }
    return { ok: false, msg: '列表没有 searchList / BtnSearch' };
  }

  function rowByText(txt) {
    const rows = Array.from(document.querySelectorAll('table tbody tr'));
    return rows.find(tr => (tr.innerText || '').includes(txt)) || null;
  }

  function rowOps(txt) {
    const tr = rowByText(txt);
    if (!tr) return [];
    return Array.from(tr.querySelectorAll('a')).map(a => ({
      text: (a.innerText || '').trim(),
      onclick: a.getAttribute('onclick') || ''
    }));
  }

  /* ---------- 跨单据通用：定位 / 事件 / 页面函数 / 单选 ---------- */
  /* 递归找"包含某个元素 id"的 document（不写死 iframe 下标，层级会随打开方式变化） */
  function frameDoc(markerId) {
    let hit = null;
    (function walk(doc, depth) {
      if (hit || depth > 6) return;
      if (doc.getElementById && doc.getElementById(markerId)) { hit = doc; return; }
      doc.querySelectorAll('iframe').forEach(f => {
        let d = null; try { d = f.contentDocument; } catch (e) { d = null; }
        if (d) walk(d, depth + 1);
      });
    })(document, 0);
    return hit;
  }
  function frameWin(markerId) {
    const d = frameDoc(markerId);
    return d ? d.defaultView : null;
  }

  /* 平台业务页普遍写 `var yhxx = parent.yhxx`：直接改 htmlwin.src 打开会缺 yhxx，
   * 页面 try 崩塌、表单不初始化。这里把登录用户信息从全树里捞出来注入指定 window。 */
  function findYhxx() {
    let obj = null;
    (function walk(w, depth) {
      if (obj || depth > 4) return;
      try { if (w.yhxx && w.yhxx.uid) { obj = w.yhxx; return; } } catch (e) { }
      try { for (let i = 0; i < w.frames.length; i++) walk(w.frames[i], depth + 1); } catch (e) { }
    })(G, 0);
    return obj;
  }
  function injectYhxx(targetWindow) {
    const y = findYhxx();
    if (!y) return { ok: false, msg: '全树内未找到 yhxx，可能未登录' };
    if (!targetWindow) return { ok: false, msg: 'targetWindow null', yhxx: { uid: y.uid, mc: y.mc } };
    targetWindow.yhxx = y;
    return { ok: true, uid: y.uid, mc: y.mc, gsdw: y.gsdw, cbid: y.cbid };
  }

  /* jQuery 绑定的按钮（BtnAdd / 保存 / 列表操作）用原生 mouse 事件点不动，
   * 必须走 jQuery 的 trigger 才会命中 .on('click') 处理器。 */
  function triggerByJQuery(selOrEl) {
    const w = document.defaultView;
    const $ = (w && w.jQuery) || G.jQuery;
    if (!$) return { ok: false, msg: '本页没有 jQuery' };
    try { $(selOrEl).trigger('click'); return { ok: true, sel: typeof selOrEl === 'string' ? selOrEl : '(el)' }; }
    catch (e) { return { ok: false, msg: String(e) }; }
  }

  /* 直接调页面里的全局函数（例：__plat.callPage('selcbloadsets', cbid, true)） */
  function callPage(fnName) {
    const args = Array.prototype.slice.call(arguments, 1);
    const fn = G[fnName];
    if (typeof fn !== 'function') return { ok: false, msg: '页面没有函数 ' + fnName };
    try { return { ok: true, result: fn.apply(G, args) }; }
    catch (e) { return { ok: false, msg: String(e) }; }
  }

  /* layui radio：input 隐藏，点 nextElementSibling(div.layui-form-radio) 才生效 */
  function pickLayuiRadio(name, valueOrTitle) {
    const hits = Array.from(document.querySelectorAll('input[type=radio][name="' + name + '"]'));
    if (!hits.length) return { ok: false, msg: '没有 radio name=' + name };
    const want = String(valueOrTitle);
    const target = hits.find(r => r.value === want || (r.title || '') === want);
    if (!target) return { ok: false, msg: '选项不存在', options: hits.map(r => r.value + '/' + (r.title || '')) };
    const sib = target.nextElementSibling;
    if (sib) { ['mousedown', 'mouseup', 'click'].forEach(t => mouse(sib, t)); }
    if (!target.checked) { try { target.click(); } catch (e) { } }
    return { ok: target.checked, value: target.value };
  }

  /* xm-select 单选/带搜索：展开 → 搜索框输入姓名过滤 → 点可见项。
   * 276 项的人员树靠滚动找不现实，必须用搜索框。 */
  function pickXmSingle(box, nameText, opts) {
    if (!box) return { ok: false, msg: 'box null' };
    const o = Object.assign({ wait: 400 }, opts || {});
    const want = String(nameText);
    const fire = el => ['mousedown', 'mouseup', 'click'].forEach(t => mouse(el, t));
    openXmPanel(box);
    return new Promise(resolve => {
      setTimeout(() => {
        const search = box.querySelector('input.xm-search-input');
        if (search) {
          const d = Object.getOwnPropertyDescriptor(search.__proto__, 'value');
          if (d && d.set) d.set.call(search, want); else search.value = want;
          search.dispatchEvent(new Event('input', { bubbles: true }));
        }
        setTimeout(() => {
          const cands = Array.from(box.querySelectorAll('.xm-option-content, .xm-option'))
            .filter(el => el.offsetParent !== null && (el.innerText || '').trim() === want);
          if (!cands.length) return resolve({ ok: false, msg: '无可见匹配项', want });
          fire(cands[0]);
          setTimeout(() => resolve({ ok: true, label: xmLabel(box), selected: xmSelected(box) }), 200);
        }, o.wait);
      }, 150);
    });
  }

  /* 跨 frame 注入：传入本脚本源码字符串，eval 进目标 window（同源）
   *   例：外层 JS 里 const src = <本文件内容>; __plat.inject(childWindow, src)
   *   或直接 childWindow.eval(src) 后 childWindow.__plat 即可用 */
  function inject(targetWindow, src) {
    if (!targetWindow) return { ok: false, msg: 'targetWindow null' };
    if (!src) return { ok: false, msg: '缺少源码字符串 src（读本文件内容后传入）' };
    try {
      targetWindow.eval(src);
      return { ok: !!(targetWindow.__plat), msg: 'injected' };
    } catch (e) { return { ok: false, msg: String(e) }; }
  }

  G.__plat = {
    check, locate, rebind, isLoginPage,
    nativeSet, clean, visible, allFields, byLabel, getField,
    fillForm, readBack, diff,
    openXmPanel, xmSelected, xmLabel, pickXmMultiAsync, pickXmSingle,
    clickBtn, saveForm, submitForm, pollStatus,
    openForm, refreshList, rowByText, rowOps, inject, mouse,
    frameDoc, frameWin, findYhxx, injectYhxx, triggerByJQuery, callPage, pickLayuiRadio
  };
  G.__pre = { check, locate, rebind, isLoginPage };   // 兼容旧调用
  return 'ok';
})();
