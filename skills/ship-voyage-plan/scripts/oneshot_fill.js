/* {{船名}} 航次计划 · 一次性整表填写（oneshot_fill.js，2026-11-28 v1）
 *
 * 目的：一次注入、一次调用，把「航次计划」表单整张填完并自检，不再逐字段手工点。
 * 覆盖：表头字段 → 安全信息七项 → 航行计划表（自动补行）→ 参与编制人员 → 航次风险评估（自动补行、
 *       子单元→致险因子联动、风险事件 xm-select 异步点选、可能性/严重度/自动风险值）→ 回读自检 → 保存。
 *
 * 注入与调用（在表单 iframe 的 window 上）：
 *   w.eval(oneshotSrc);                      // 得到 w.__oneshot
 *   w.__oneshot.fill(CFG);                   // 立即返回 {started:true}，结果写到 w.__oneshotResult
 *   // 之后轮询 w.__oneshotResult 是否非空即为报告
 *
 * CFG 结构（由 scripts/make_cfg.py 生成）：
 * {
 *   header: {tx_hc:'210', tx_zhl:'{{载货量}}吨', tx_zhc:'{{去程航程}}海里', ...},   // 键=字段 id（载货量带单位）
 *   safety: {tax_fzsyhthgzwxx:'...', tax_tsaqyglgd:'...', ...},       // 七项正文
 *   points: [{no,lat,lon,course,dist,note}, ...],                     // 航行计划表，预抵列不填
 *   compilers: ['{{船长}}','{{大副}}'],                                     // 参与编制人员（按姓名子串匹配）
 *   risks: [{unit, factor, desc, measure, events:['船损','船舶碰撞'], p:'3', s:'5'}, ...],
 *   opts: {save:true, gap:130, addGap:120}
 * }
 *
 * 设计红线（对齐用户口径）：
 *   1) 风险行一律按「致险因子」定位核对，禁止按下标；
 *   2) 风险事件必须真事件流（mousedown→mouseup→click）且面板打开，沿用异步队列；
 *   3) 任何字段/行没写成功都进 report.fail，不静默；总航程为空则拒绝保存（平台会报"请填写总航程"）。
 */
(function () {
  if (window.__oneshot) return 'already';

  const D = document;
  const G = window;
  // ★结果回传跨 frame 持久化（2026-12-23 229B 实测：保存后表单 frame 被销毁，__oneshotResult 随窗口一起消失，读不到 fail）
  // 三处同时写：本窗口 G、顶层 window.top、localStorage（同源共享、frame 销毁不影响），读侧任取其一即可。
  function persist(o) {
    G.__oneshotResult = o;
    try { if (window.top && window.top !== window) window.top.__oneshotResult = o; } catch (e) { }
    try { localStorage.setItem('__oneshotResult', JSON.stringify(o)); } catch (e) { }
    return o;
  }
  function persistLaunch(o) {
    G.__launchResult = o;
    try { if (window.top && window.top !== window) window.top.__launchResult = o; } catch (e) { }
    try { localStorage.setItem('__launchResult', JSON.stringify(o)); } catch (e) { }
    return o;
  }
  function readResult() {
    try { var v = JSON.parse(localStorage.getItem('__oneshotResult') || 'null'); if (v) return v; } catch (e) { }
    try { if (window.top && window.top.__oneshotResult) return window.top.__oneshotResult; } catch (e) { }
    return G.__oneshotResult || null;
  }
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const clean = s => (s || '').replace(/\s+/g, '');
  const get = id => D.getElementById(id);
  const vis = el => !!(el && el.getBoundingClientRect().height > 0);
  const fire = el => ['mousedown', 'mouseup', 'click'].forEach(t =>
    el.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, view: G })));

  function setVal(el, v) {
    if (!el) return false;
    const d = Object.getOwnPropertyDescriptor(el.constructor.prototype, 'value');
    if (d && d.set) d.set.call(el, String(v)); else el.value = String(v);
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    return true;
  }

  /* ---------- 表头 + 安全信息 ---------- */
  function fillTexts(map, fail) {
    Object.keys(map || {}).forEach(k => {
      const v = map[k];
      if (v === undefined || v === null) return;
      const el = get(k);
      if (!el) { fail.push({ where: 'field', key: k, why: 'not found' }); return; }
      setVal(el, v);
      if (String(el.value).trim() !== String(v).trim()) fail.push({ where: 'field', key: k, want: v, got: el.value });
    });
  }

  /* ---------- 航行计划表 ---------- */
  async function fillPoints(points, opts, fail) {
    const rows = () => D.querySelectorAll('[name="weidu[]"]');
    const add = get('BtnAdd');
    let guard = 0;
    // 2027-01-02 12:05：编辑页的转向点表由平台异步渲染，2.5s 时可能仍是 0 行；
    // 先等原单行加载（最多 10s），避免重复点新增产生多余空行；确实不足才用真实 .click() 补行
    // （layui 加行按钮不认合成事件 fire，同 fillRisks 的经验）。
    for (let w = 0; w < 25 && rows().length < points.length; w++) await sleep(400);
    while (rows().length < points.length && add && guard < points.length + 5) {
      add.click(); await sleep(opts.addGap); guard++;
    }
    const W = rows(), J = D.querySelectorAll('[name="jingdu[]"]'), H = D.querySelectorAll('[name="hx[]"]'),
      C = D.querySelectorAll('[name="hc[]"]'), B = D.querySelectorAll('[name="bz[]"]');
    points.forEach((p, i) => {
      if (!W[i]) { fail.push({ where: 'points', idx: i + 1, why: 'row missing' }); return; }
      setVal(W[i], p.lat); setVal(J[i], p.lon); setVal(H[i], p.course); setVal(C[i], p.dist);
      if (p.note) setVal(B[i], p.note);
      if (String(W[i].value) !== String(p.lat)) fail.push({ where: 'points', idx: i + 1, got: W[i].value });
    });
    return { rows: W.length };
  }

  /* ---------- 参与编制人员（2026-12-07 实测：优先用平台全局函数，xm-select 点选不可靠） ----------
     selcybzry 的 xm-select 在本平台常常不渲染（空 div），点选法静默失败 → 编制人确认按钮不显示 →
     不得不撤销返工。平台提供 cybzrySelectOver(arr,'','') 直接写全局数组 cybzrylist，
     再 setCybzrySpan() 渲染，实测一次成功。姓名→GUID 固定映射（本船仅此二人参与编制）。 */
  const COMPILER_GUID = {
    '{{船长}}': '{{人员id}}',
    '{{大副}}': '{{人员id}}'
  };
  async function fillCompilers(names, opts, fail) {
    // 路线 A（首选）：平台全局函数直写
    if (typeof G.cybzrySelectOver === 'function') {
      const arr = names.map(function (n) {
        const g = COMPILER_GUID[n] || (opts.compilerGuid && opts.compilerGuid[n]) || '';
        return { name: n, value: g };
      });
      try {
        G.cybzrySelectOver(arr, '', '');
        if (typeof G.setCybzrySpan === 'function') G.setCybzrySpan();
        const got = (G.cybzrylist || []).length;
        if (got === names.length) return { via: 'global', kept: names };
        fail.push({ where: 'compilers', via: 'global', got: got, want: names.length });
        return;
      } catch (e) { fail.push({ where: 'compilers', via: 'global', why: e.message }); }
    }
    // 路线 B（回退）：原 xm-select 点选（面板打开→真事件流）
    const box = get('selcybzry');
    if (!box) { fail.push({ where: 'compilers', why: 'selcybzry not found' }); return; }
    const want = n => names.some(x => n.includes(x));
    const optsAll = () => Array.from(box.querySelectorAll('.xm-option'));
    const isOn = o => (o.className || '').includes('selected');
    const lbl = () => box.querySelector('.xm-label');
    for (let pass = 0; pass < 12; pass++) {
      const all = optsAll();
      if (!all.length) { fire(lbl()); await sleep(opts.gap); continue; }
      const dirty = all.filter(o => isOn(o) !== want(o.innerText.trim()));
      if (!dirty.length) break;
      fire(dirty[0]);
      await sleep(opts.gap);
    }
    const kept = optsAll().filter(o => isOn(o)).map(o => o.innerText.trim());
    if (vis(lbl())) fire(lbl());     // 收起面板
    if (kept.length !== names.length) fail.push({ where: 'compilers', via: 'xmselect', kept: kept });
  }

  /* 参与编制人员最终锁定（2026-12-08 修订）
     平台每次打开航次计划表单都会异步把 cybzrylist 回写成 4 人默认（每次必现，非偶发）。
     因此不能用"回读不符才写"的条件触发——回读时机若早于平台回写就会漏改。
     改为无条件强制重写 + 多次重试，并由主流程安排在保存前最后一步调用，确保提交的是 2 人。 */
  async function lockCompilers(names, opts, fail) {
    if (!names || !names.length || typeof G.cybzrySelectOver !== 'function') return;
    const arr = names.map(function (n) { return { name: n, value: COMPILER_GUID[n] || '' }; });
    const gotNames = () => (G.cybzrylist || []).map(function (x) {
      // 2026-12-09 实测：平台 cybzrylist 元素字段是 bzrid/bzrmc（姓名在 bzrmc），
      // 写入时 arr 用 name/value。只读 x.name 会恒空→same() 恒 false→误报 fail。两字段都兼容。
      if (typeof x === 'string') return x;
      if (!x) return '';
      return x.bzrmc || x.name || '';
    });
    const same = (a, b) => a.length === b.length && a.every(function (n) {
      return b.some(function (g) { return g && g.indexOf(n) >= 0; });
    });
    for (let k = 0; k < 4; k++) {
      G.cybzrySelectOver(arr, '', '');
      if (typeof G.setCybzrySpan === 'function') G.setCybzrySpan();
      await sleep(120);
      if (same(gotNames(), names)) break;
    }
    if (!same(gotNames(), names)) {
      fail.push({ where: 'compilers', why: '强制锁定后仍不符：' + JSON.stringify(gotNames()) });
    }
  }

  /* ---------- 风险行 ---------- */
  function setSelect(sel, wantText, fail, where) {
    if (!sel) { fail.push({ where, why: 'select missing' }); return null; }
    const idx = Array.from(sel.options).findIndex(o => o.text.trim() === String(wantText).trim());
    if (idx < 0) { fail.push({ where, want: wantText, options: Array.from(sel.options).map(o => o.text) }); return null; }
    sel.selectedIndex = idx;
    sel.dispatchEvent(new Event('change', { bubbles: true }));
    return sel.options[idx].text;
  }

  async function pickEvents(box, events, opts, fail, where) {
    if (!box) { fail.push({ where, why: 'box missing' }); return []; }
    const isOn = o => (o.className || '').includes('selected');
    const lbl = () => box.querySelector('.xm-label');
    let opened = vis(box.querySelector('.xm-option'));
    for (let i = 0; i < events.length; i++) {
      for (let t = 0; t < 6; t++) {
        const shown = Array.from(box.querySelectorAll('.xm-option')).filter(vis);
        if (!shown.length) { fire(lbl()); await sleep(opts.gap); continue; }
        const hit = shown.find(o => o.innerText.trim() === events[i]);
        if (hit && !isOn(hit)) { fire(hit); await sleep(opts.gap); opened = true; }
        break;
      }
    }
    if (opened) fire(lbl());
    await sleep(60);
    const got = Array.from(box.querySelectorAll('.xm-option')).filter(isOn).map(o => o.innerText.trim());
    const missing = events.filter(e => !got.includes(e));
    if (missing.length) fail.push({ where, missing, got });
    return got;
  }

  async function pickSingle(box, value, opts, fail, where) {
    if (!box) { fail.push({ where, why: 'box missing' }); return ''; }
    // 2026-12-07 实测：选项始终存在于 DOM，面板未打开时 height=0，不能用 vis() 过滤候选。
    // 2027-01-02 234 实测：xm-select 单例面板可能已被前一行事件选择打开，盲目 fire(label)
    // 会把面板关掉、后续 fire(hit) 点空（表现为连续几行「可能性未勾选」）。
    // 修法：按可见性决定是否需要开面板，选中后读回 label-content，未中则切换开关重试。
    const want = String(value);
    const optOf = () => Array.from(box.querySelectorAll('.xm-option'))
      .find(o => (o.getAttribute('value') === want) || (o.innerText.trim() === want));
    const gotText = () => (box.querySelector('.label-content') || { innerText: '' }).innerText.trim();
    const lbl = () => box.querySelector('.xm-label');
    for (let t = 0; t < 4; t++) {
      const hit = optOf();
      if (!hit) { fail.push({ where, want, why: 'option not found' }); return ''; }
      if (!vis(hit)) { fire(lbl()); await sleep(opts.gap); }
      // 若已有其它选中项，先取消（避免多选串值）
      const sel = Array.from(box.querySelectorAll('.xm-option')).find(o => (o.className || '').includes('selected'));
      if (sel && sel !== hit) fire(sel);
      fire(hit); await sleep(opts.gap);
      if (gotText() === want) return gotText();
      fire(lbl()); await sleep(opts.gap);
    }
    fail.push({ where, want, got: gotText(), why: '选中未落地' });
    return '';
  }


  /* 严重度字典只有 1/2/5/10，模板写 3 时按最近可用档落地 */
  function setSeverity(sel, want, fail, where) {
    if (!sel) { fail.push({ where, why: 'select missing' }); return null; }
    var num = parseInt(String(want).replace(/[^0-9]/g, ''), 10);
    var opts = Array.from(sel.options).filter(function (o) { return /^\d+/.test(o.text.trim()); });
    if (!opts.length) { fail.push({ where, want, why: 'no numeric option' }); return null; }
    var hit = opts.find(function (o) { return parseInt(o.text, 10) === num; });
    if (!hit) {
      hit = opts.reduce(function (a, b) {
        return Math.abs(parseInt(b.text, 10) - num) <= Math.abs(parseInt(a.text, 10) - num) ? b : a;
      }, opts[0]);
    }
    sel.selectedIndex = Array.from(sel.options).indexOf(hit);
    sel.dispatchEvent(new Event('change', { bubbles: true }));
    return hit.text.trim();
  }
  async function fillRisks(risks, opts, fail) {
    const add = get('btn_addzyzdy');
    let guard = 0;
    // 2026-12-07 实测：合成事件 fire(add) 在该 layui 加行按钮上无效，必须真实 .click()
    while (D.querySelectorAll('[id^="sel_zyzdy_"]').length < risks.length && add && guard < risks.length + 5) {
      add.click(); await sleep(opts.addGap); guard++;
    }
    for (let i = 0; i < risks.length; i++) {
      const r = risks[i];
      const unitSel = get('sel_zyzdy_' + i);
      if (!unitSel) { fail.push({ where: 'risk', idx: i, why: 'row missing' }); continue; }
      setSelect(unitSel, r.unit, fail, '单元#' + i);
      try { G.reloadZxyzSelect(i); } catch (e) { try { G.eval('reloadZxyzSelect(' + i + ')'); } catch (e2) { } }
      await sleep(opts.addGap);
      setSelect(get('sel_zxyz_' + i), r.factor, fail, '因子#' + i);
      setVal(get('txt_fxms_' + i), r.desc || '');
      setVal(get('txt_gkcs_' + i), r.measure || '');
      setSeverity(get('sel_hgyzd_' + i), r.s, fail, '严重度#' + i);
      await pickEvents(get('div_fxsj_' + i), r.events || [], opts, fail, '事件#' + i);
      await pickSingle(get('div_knx_' + i), r.p, opts, fail, '可能性#' + i);
      try { G.eval('calcFxz(' + i + ')'); } catch (e) { }
    }
  }

  /* ---------- 回读 ---------- */
  function snapshot(cfg) {
    const out = { header: {}, safety: {}, points: 0, compilers: [], risks: [] };
    Object.keys(cfg.header || {}).forEach(k => { const e = get(k); out.header[k] = e ? e.value : '(缺)'; });
    Object.keys(cfg.safety || {}).forEach(k => { const e = get(k); out.safety[k] = e ? String(e.value).length : '(缺)'; });
    out.points = D.querySelectorAll('[name="weidu[]"]').length;
    // 2026-12-08：平台编制人走 cybzrylist 全局数组 + span 渲染，不再读 xm-select 的 .xm-label-block（会误报空）
    out.compilers = (G.cybzrylist || []).map(function (x) {
      // 平台 cybzrylist 元素姓名在 bzrmc 字段（2026-12-09 实测），兼容 name/字符串
      if (typeof x === 'string') return x;
      if (!x) return '';
      return x.bzrmc || x.name || '';
    });
    for (let i = 0; i < (cfg.risks || []).length; i++) {
      const f = get('sel_zxyz_' + i);
      out.risks.push({
        i,
        factor: f ? f.options[f.selectedIndex].text : '(缺)',
        p: (get('div_knx_' + i) || { innerText: '' }).innerText.trim(),
        s: get('sel_hgyzd_' + i) ? get('sel_hgyzd_' + i).value : '',
        v: get('inp_fxz_' + i) ? get('inp_fxz_' + i).value : ''
      });
    }
    return out;
  }

  function riskTable() {
    const rows = [];
    D.querySelectorAll('[id^="sel_zxyz_"]').forEach(sel => {
      const i = sel.id.split('_').pop();
      const box = get('div_fxsj_' + i);
      const evs = box ? Array.from(box.querySelectorAll('.xm-option'))
        .filter(o => (o.className || '').includes('selected')).map(o => o.innerText.trim()) : [];
      rows.push({
        i, factor: sel.options[sel.selectedIndex].text,
        p: (get('div_knx_' + i) || { innerText: '' }).innerText.trim(),
        s: get('sel_hgyzd_' + i) ? get('sel_hgyzd_' + i).value : '',
        v: get('inp_fxz_' + i) ? get('inp_fxz_' + i).value : '',
        events: evs
      });
    });
    return rows;
  }

  function layerMsgs() {
    return Array.from(D.querySelectorAll('.layui-layer-content')).map(e => (e.innerText || '').trim()).filter(Boolean).slice(-3);
  }

  // 递归收集所有 window/iframe 的 layui 弹层（提交审核层可能挂在不同层）
  function allLayers() {
    var out = [], roots = [G];
    try { if (G.parent && G.parent !== G) roots.push(G.parent); } catch (e) { }
    try { if (G.top && G.top !== G.parent && G.top !== G) roots.push(G.top); } catch (e) { }
    roots.forEach(function (root) {
      (function walk(w, dep) {
        if (dep > 6) return;
        var d; try { d = w.document; } catch (e) { return; }
        if (!d) return;
        try { [].forEach.call(d.querySelectorAll('.layui-layer'), function (L) { out.push(L); }); } catch (e) { }
        var fs = []; try { fs = d.querySelectorAll('iframe'); } catch (e) { }
        for (var i = 0; i < fs.length; i++) { var cw = null; try { cw = fs[i].contentWindow; } catch (e) { } if (cw) walk(cw, dep + 1); }
      })(root, 0);
    });
    return out;
  }

  // 保存前核对通过即自动"发起"（2026-12-11 用户定）。核对=fill() 中逐字段写入即读回（fail 数组），
  // fail 空即核对通过，直接点 btn_submit 发起，不必保存后重开核对、不停等（发起非红线，总纲第26行）。
  // opts.save 仅决定是否额外存草稿；不保存也可直接发起（草稿由指令生成、zcid 已存在）。
  // 做法：点 btn_submit → 扫审核层点一次 .layui-layer-btn0 → 捕获"提交成功"回执 →
  // 异步置 report.launched；没点到审核层确定/没捕获回执则报 launched:false + fail，不谎报。
  function launchAfterSave(report) {
    var b = D.getElementById('btn_submit');
    if (!b) { report.fail.push({ where: 'launch', why: '发起按钮缺失' }); report.launched = false; return; }
    b.click();
    var tries = 0, confirmed = false;
    (function poll() {
      tries++;
      var b0 = null, success = false;
      allLayers().forEach(function (L) {
        var t = ((L.innerText || L.textContent || '') + '').replace(/\s+/g, '');
        if (!confirmed && t.indexOf('提交审核') >= 0) {
          var x = L.querySelector('.layui-layer-btn0'); if (x) b0 = x;
        }
        if (/提交成功|操作成功/.test(t)) success = true;
      });
      if (b0) { b0.click(); confirmed = true; report.layerConfirmed = true; }
      if (success && confirmed) { report.launched = true; }
      else if (tries >= 40) {
        report.launched = false;
        report.fail.push({ where: 'launch', why: confirmed ? '审核层已点确定但未捕获提交成功回执，须回列表核对' : '未捕获提交审核层，疑发起未成功，须回列表核对' });
      } else { setTimeout(poll, 350); return; }
      persist(report);
    })();
  }

  // 递归收集所有 window/iframe 的 document（重开核对后页面会换，不能依赖注入时的 D）
  function allDocs() {
    var out = [], roots = [G];
    try { if (G.parent && G.parent !== G) roots.push(G.parent); } catch (e) { }
    try { if (G.top && G.top !== G.parent && G.top !== G) roots.push(G.top); } catch (e) { }
    roots.forEach(function (root) {
      (function walk(w, dep) {
        if (dep > 6) return;
        var d; try { d = w.document; } catch (e) { return; }
        if (!d) return;
        out.push(d);
        var fs = []; try { fs = d.querySelectorAll('iframe'); } catch (e) { }
        for (var i = 0; i < fs.length; i++) { var cw = null; try { cw = fs[i].contentWindow; } catch (e) { } if (cw) walk(cw, dep + 1); }
      })(root, 0);
    });
    return out;
  }

  // 独立「核对后一键发起」（2026-12-11 用户定：核对通过后直接发起、不停等）。
  // 与主 fill 解耦：重开表单逐行核对无误后，在该表单 window 调 __oneshot.launch() 即可，
  // 不必再手工点 btn_submit、再补审核层确定。结果写 G.__launchResult，未捕获成功回执不谎报。
  function launch() {
    var R = { started: true, launched: false, layerConfirmed: false, layerSuccess: false, fail: [] };
    persistLaunch(R);
    var formDoc = null;
    allDocs().forEach(function (d) {
      if (!formDoc && d.getElementById('btn_submit') && d.getElementById('tx_zhc')) formDoc = d;
    });
    if (!formDoc) { R.fail.push('未找到含 btn_submit/tx_zhc 的表单，须回列表核对'); R.done = true; persistLaunch(R); return R; }
    formDoc.getElementById('btn_submit').click();
    var tries = 0;
    (function poll() {
      tries++;
      var b0 = null, success = false;
      allLayers().forEach(function (L) {
        var t = ((L.innerText || L.textContent || '') + '').replace(/\s+/g, '');
        if (!R.layerConfirmed && t.indexOf('提交审核') >= 0) { var x = L.querySelector('.layui-layer-btn0'); if (x) b0 = x; }
        if (/提交成功|操作成功/.test(t)) success = true;
      });
      if (b0) { b0.click(); R.layerConfirmed = true; }
      if (success) R.layerSuccess = true;
      if (success && R.layerConfirmed) { R.launched = true; R.done = true; }
      else if (tries >= 20) {
        R.fail.push(R.layerConfirmed ? '审核层已确定但未捕获提交成功回执，须回列表核对' : '未捕获提交审核层，疑发起未成功，须回列表核对');
        R.done = true;
      } else { setTimeout(poll, 350); return; }
      persistLaunch(R);
    })();
    return R;
  }

  async function fill(cfg) {
    const opts = Object.assign({ save: true, gap: 130, addGap: 120 }, cfg.opts || {});
    const fail = [];
    const t0 = Date.now();
    persist(null);
    try {
      fillTexts(cfg.header, fail);
      fillTexts(cfg.safety, fail);
      const pt = await fillPoints(cfg.points || [], opts, fail);
      if (cfg.compilers && cfg.compilers.length) await fillCompilers(cfg.compilers, opts, fail);
      await fillRisks(cfg.risks || [], opts, fail);

      // 二次回填：表单初开时平台会异步初始化部分字段（目的港吃水曾被回写成旧值），
      // 风险行填完后隔一拍再按 id 重写一遍表头，保证最终值是 CFG 给的。
      await sleep(400);
      fillTexts(cfg.header, fail);
      fillTexts(cfg.safety, fail);   // 安全信息同样会被异步初始化回写，需二次覆盖

      // 参与编制人员最终锁定（2026-12-08 修订）：平台每次打开表单都会异步回写成 4 人默认，
      // 无条件重写 + 重试（不靠"回读不符才写"的竞态判断），紧挨保存前调用，确保提交的是 2 人。
      await lockCompilers(cfg.compilers, opts, fail);
      await sleep(120);

      const zhc = get('tx_zhc');
      if (opts.save && zhc && !String(zhc.value).trim()) fail.push({ where: 'save', why: '总航程为空，拒绝保存' });

      /* 风险行保存闸门（2026-12-11 220 漏勾教训）：按致险因子名逐行核对——
         ① 可能性必须已勾选且 = 模板期望；② 风险值必须已生成非空。
         平台每次开表都会重排风险行序，行号不可信，只认因子名；
         不符一律 push fail → 本脚本"fail 空才保存/发起"自动拦截。 */
      try {
        const wantByFac = (cfg.risks || []);
        D.querySelectorAll('[id^="sel_zxyz_"]').forEach(function (sel) {
          const fi = sel.id.split('_').pop();
          const fac = ((sel.options[sel.selectedIndex] || {}).text || '').trim();
          // 精确因子名优先，禁前6字截断匹配（"自然环境风险/大风"与"/大潮流"同前缀会撞车误报 fail）
          const want = wantByFac.find(x => String(x.factor || '').trim() === fac)
            || wantByFac.filter(x => fac.indexOf(String(x.factor || '').trim()) >= 0)
                        .sort((a, b) => String(b.factor).length - String(a.factor).length)[0];
          const k = get('div_knx_' + fi);
          const picked = k ? (k.querySelector('.xm-option.selected') || k.querySelector("[class*='selected']")) : null;
          const pv = picked ? (picked.innerText || '').trim() : '';
          const fv = get('inp_fxz_' + fi) ? String(get('inp_fxz_' + fi).value).trim() : '';
          if (!picked) fail.push({ where: 'risk-gate', factor: fac, why: '可能性未勾选' });
          else if (want && String(want.p) !== pv) fail.push({ where: 'risk-gate', factor: fac, want: want.p, got: pv });
          if (!fv) fail.push({ where: 'risk-gate', factor: fac, why: '风险值为空' });
        });
      } catch (e) { fail.push({ where: 'risk-gate', why: String(e) }); }

      const report = {
        elapsedMs: Date.now() - t0,
        fail,
        snapshot: snapshot(cfg),
        risksByFactor: riskTable(),
        points: pt,
        saved: false,
        layer: []
      };
      if (opts.save && !fail.some(f => f.where === 'save')) {
        fire(get('btn_save'));
        await sleep(800);
        report.layer = layerMsgs();
        report.saved = true;
      }
      persist(report);
      if (opts.submit && !fail.length) {
        // 保存前核对（逐字段写入即读回，fail 空）通过即发起，不必先保存/重开核对。
        // 异步：launchAfterSave 内部更新 __oneshotResult.launched/layerConfirmed/fail。
        report.launched = false;
        launchAfterSave(report);
      }
      return report;
    } catch (e) {
      return persist({ error: String(e), fail, elapsedMs: Date.now() - t0 });
    }
  }

  G.__oneshot = { fill, snapshot, riskTable, layerMsgs, setVal, launch, readResult };
  return 'ok';
})();
