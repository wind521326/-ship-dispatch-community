/* 平台控件契约探针（跨单据通用，2026-12-21 立）
 *
 * 目的：把「这个平台控件到底怎么工作」一次性问清并存成快照，
 *       下次直接读快照，不要再靠现场盲试（227 去程 18 坑里 11 个是控件契约类）。
 *
 * 用法（注入到页面顶层 frame 执行，返回 JSON 字符串）：
 *   const s = (function(){ ...probe... })();
 *   s
 *
 * 设计要点（每条都对应一个实测坑）：
 *   1) 目标表单 frame 精确定位 do=edit，禁用 do=see —— 坑⑮
 *   2) xm-select 的可 setValue 实例数组按 window 真实属性取，不靠 DOM 猜 —— 坑⑫
 *   3) 同时 dump 可能性实例组与致险事件实例组（两组不同实例）—— 坑⑫
 *   4) 每个 select 把「真实 option 值域」原样吐出（父级分组码 jg/g/zd/d/jd 与叶子档位值 1-10 一眼可见）—— 坑⑩
 *   5) xm-select 的 option 既有 value 也有 text，两者都记（塞错值域的根源）—— 坑⑩
 *   6) 隐藏按钮、pointer-events:none、disabled、readonly 一律分开记，不合并成「不可用」—— 坑⑨⑬⑭
 *   7) 页面弹层（layui-layer）数量与文本单独记 —— 坑④
 *   8) 事件类控件注明「是否有 setValue / 是否需副作用回调」—— 坑⑪
 *
 * 返回：{ ok, target, contract, warnings }
 */
(function () {
  var OUT = { ok: false, target: null, contract: {}, warnings: [] };

  function warn(m) { try { OUT.warnings.push(m); } catch (e) { } }

  /* ---- 1. 递归找目标表单 frame：优先 do=edit，其次含 tx_zhc 且有 btn_submit ---- */
  function framesOf(win, depth, out) {
    out = out || [];
    try {
      var ifr = win.document.querySelectorAll('iframe');
      for (var i = 0; i < ifr.length; i++) {
        var f = ifr[i], d = null;
        try { d = f.contentDocument; } catch (e) { d = null; }
        if (!d) { out.push({ win: null, src: f.src || '', note: 'cross-origin或未加载' }); continue; }
        var w = null;
        try { w = f.contentWindow; } catch (e2) { w = null; }
        out.push({ win: w, src: f.src || '', doc: d });
        if (w && depth < 5) framesOf(w, depth + 1, out);
      }
    } catch (e) { warn('framesOf 异常: ' + e.message); }
    return out;
  }

  var all = framesOf(window, 0, []);
  var cand = null, seen = null;
  for (var i = 0; i < all.length; i++) {
    var fr = all[i];
    if (!fr.win || !fr.doc) continue;
    var src = String(fr.src || '');
    var hasTx = false, hasSubmit = false, hasSelf = false, hasSelfRow = false;
    try {
      hasTx = !!fr.doc.getElementById('tx_zhc');
      hasSubmit = !!fr.doc.getElementById('btn_submit') || !!fr.doc.getElementById('btn_save');
      // 开航前自查表单锚点（2026-12-22 补：探针原为航次计划专用，自查页探不到会误判"未找到表单帧"）
      hasSelf = !!fr.doc.getElementById('tx_czqryj') || !!fr.doc.getElementById('dqgk');
      hasSelfRow = fr.doc.querySelectorAll('[id^="zcsel_"], input[type=radio][name^="rdo_"]').length > 0;
    } catch (e) { }
    if (src.indexOf('do=edit') >= 0 && (hasTx || hasSubmit || hasSelf || hasSelfRow)) { cand = fr; break; }
    if (!seen && (hasTx || hasSelf || hasSelfRow)) seen = fr;
  }
  if (!cand) {
    cand = seen;
    if (cand) warn('未找到 do=edit 表单帧，退回「首个含表单锚点(tx_zhc / tx_czqryj / dqgk / zcsel_ / rdo_)的帧」——有踩 do=see 双表单的风险');
    else { OUT.contract = { error: '未找到任何表单帧' }; return JSON.stringify(OUT); }
  }
  OUT.target = { src: cand.src || '', url: (cand.win && cand.win.location) ? cand.win.location.href : '' };

  var W = cand.win, D = cand.doc;

  /* ---- 2. 通用表单元素快照 ---- */
  function elState(e) {
    var st = {
      id: e.id || '', name: e.name || '', tag: (e.tagName || '').toLowerCase(),
      type: e.type || '', value: (e.value === undefined || e.value === null) ? '' : String(e.value)
    };
    try { st.disabled = !!e.disabled; } catch (x) { }
    try { st.readonly = !!e.readOnly; } catch (x2) { }
    // 可见性三分：display:none / visibility:hidden / pointer-events:none —— 坑⑨⑬⑭
    // 注意：不能只用 offsetParent 判隐藏——position:fixed 的元素 offsetParent 恒为 null，会被误判。
    try {
      var cs = W.getComputedStyle ? W.getComputedStyle(e) : null;
      if (cs) {
        st.display = cs.display; st.visibility = cs.visibility; st.pointerEvents = cs.pointerEvents;
        st.displayNone = (cs.display === 'none');
        st.visibilityHidden = (cs.visibility === 'hidden');
      }
    } catch (x3) { }
    try { st.pointerEventsNone = (st.pointerEvents === 'none'); } catch (x4) { }
    // 隐藏判定：display:none / visibility:hidden / layui 隐藏按钮（offsetParent 仅作辅助，不单独定论）
    st.hidden = !!(st.displayNone || st.visibilityHidden);
    try {
      var laySub = e.getAttribute && e.getAttribute('lay-submit');
      if (laySub) { st.laySubmit = laySub; st.hidden = true; }   // layui 隐藏按钮 —— 坑⑭
    } catch (x5) { }
    try {
      if (st.hidden === false && e.offsetParent === null && !st.laySubmit) {
        // offsetParent 为 null：可能是隐藏，也可能是 position:fixed，两种都不可点，标出来
        st.hiddenMaybe = true;
      }
    } catch (x6) { }
    // 兜底：getComputedStyle 不可用时，用 offsetWidth/offsetHeight 判断是否为不可见元素
    if (st.display === undefined) {
      try {
        if ((!e.offsetWidth && !e.offsetHeight) && e.tagName !== 'INPUT' && e.type !== 'text') {
          st.hidden = true;
        }
      } catch (x7) { }
    }
    return st;
  }

  var form = { inputs: [], selects: [], textareas: [], buttons: [], xmSelects: [], layers: [], riskRows: [] };

  try {
    var ins = D.querySelectorAll('input');
    for (var a = 0; a < ins.length; a++) form.inputs.push(elState(ins[a]));
  } catch (e) { warn('inputs 采集异常: ' + e.message); }

  try {
    var sels = D.querySelectorAll('select');
    for (var b = 0; b < sels.length; b++) {
      var s = sels[b], o = elState(s), opts = [];
      for (var c = 0; c < s.options.length; c++) {
        opts.push({ value: s.options[c].value, text: s.options[c].text.trim() });
      }
      o.options = opts;   // 值域原样吐出 —— 父级分组码 vs 叶子数字值 一眼可见（坑⑩）
      o.optionsCount = opts.length;
      form.selects.push(o);
    }
  } catch (e2) { warn('selects 采集异常: ' + e2.message); }

  try {
    var tas = D.querySelectorAll('textarea');
    for (var d2 = 0; d2 < tas.length; d2++) form.textareas.push(elState(tas[d2]));
  } catch (e3) { warn('textareas 采集异常: ' + e3.message); }

  try {
    var btns = D.querySelectorAll('button,input[type=button],input[type=submit],a.layui-btn,.layui-btn');
    for (var e2 = 0; e2 < btns.length; e2++) {
      var bt = btns[e2], st = elState(bt);
      st.text = (bt.innerText || bt.value || bt.textContent || '').trim().slice(0, 40);
      st.laySubmit = bt.getAttribute('lay-submit') || bt.getAttribute('data-submit') || '';
      form.buttons.push(st);
    }
  } catch (e4) { warn('buttons 采集异常: ' + e4.message); }

  /* ---- 3. xm-select：DOM 侧（容器）与实例侧（window 数组）双记 ---- */
  try {
    var boxes = D.querySelectorAll('.xm-select');
    for (var f2 = 0; f2 < boxes.length; f2++) {
      var bx = boxes[f2];
      var opts2 = [];
      var os = bx.querySelectorAll('.xm-option');
      for (var g = 0; g < os.length; g++) {
        opts2.push({
          value: os[g].getAttribute('value') || '',
          text: (os[g].innerText || '').trim(),
          selected: (os[g].className || '').indexOf('selected') >= 0
        });
      }
      var lbl = bx.querySelector('.xm-label');
      var lab = bx.querySelector('.xm-label-block');
      form.xmSelects.push({
        id: bx.id || '', name: bx.getAttribute('name') || '',
        containerId: (bx.id || '').replace(/^div_/, ''),
        hasLabel: !!lbl, hasTips: !!bx.querySelector('.xm-tips'),
        selectedText: lab ? (lab.innerText || '').trim() : (lbl ? (lbl.innerText || '').trim() : ''),
        options: opts2, optionsCount: opts2.length
      });
    }
  } catch (e5) { warn('xmSelects 采集异常: ' + e5.message); }

  /* 实例组：knxselects（可能性）与 xmselects（致险事件）是两组不同实例 —— 坑⑫ */
  function instGroup(name) {
    var g = null;
    try { g = W[name]; } catch (x) { g = null; }
    if (!g) return { name: name, present: false, count: 0, members: [] };
    var members = [], n = 0;
    try { n = g.length || Object.keys(g).length; } catch (x2) { }
    for (var k = 0; k < n; k++) {
      var o = null;
      try { o = g[k]; } catch (x3) { }
      if (!o) continue;
      var m = { idx: k };
      try { m.hasSetValue = (typeof o.setValue === 'function'); } catch (x4) { }
      try { m.hasGetValue = (typeof o.getValue === 'function'); } catch (x5) { }
      try {
        var data = o.data || o.options || [];
        var dom = [], groups = [];
        for (var z = 0; z < data.length && z < 60; z++) {
          var it = data[z];
          var kids = null;
          if (it.children != null) kids = it.children;
          else if (it.list != null) kids = it.list;
          if (kids && kids.length) {
            // 两级结构：it 是【父级分组】（如 极高=jg / 高=g / 中等=zd / 低=d / 极低=jd），
            // kids 才是【叶子档位值】（1-10 的数字字符串）。分组码是显示名，不是要 setValue 的值域。
            groups.push({ groupValue: it.value, groupText: it.name || it.text || '', childCount: kids.length });
            for (var y = 0; y < kids.length; y++) {
              var kd = kids[y];
              dom.push({ value: kd.value, text: kd.name || kd.text || '', group: it.value });
            }
          } else if (it) {
            dom.push({ value: it.value, text: it.name || it.text || '' });
          }
        }
        m.valueDomain = dom;   // 叶子档位值域原样 —— 要 setValue 的就是这些（227：数字 1-10）
        m.parentGroups = groups; // 父级分组码原样（jg/g/zd/d/jd）—— 【不要】拿它当值域填
        m.valueDomainWarning = groups.length
          ? '存在父级分组码（' + groups.map(function (g) { return g.groupValue; }).join('/') + '）：那是显示名不是值域；setValue 要用叶子值（见 valueDomain），且设完必须调 calcFxz(N)'
          : '';
      } catch (x6) { }
      members.push(m);
    }
    return { name: name, present: true, count: n, members: members };
  }
  form.instanceGroups = [instGroup('knxselects'), instGroup('xmselects')];

  /* ---- 4. 副作用回调探测：calcFxz / onDel / reloadZxyzSelect 是否存在 ---- */
  var api = {};
  ['calcFxz', 'onDel', 'syncRowFromDom', 'reloadZxyzSelect', 'eval'].forEach(function (fn) {
    try { api[fn] = (typeof W[fn] === 'function'); } catch (x) { api[fn] = false; }
  });
  form.windowApi = api;
  if (!api.calcFxz) warn('窗口无 calcFxz —— 设完可能性/严重度不会算风险值（坑⑪）');

  /* ---- 5. 风险行现状 ---- */
  try {
    var units = D.querySelectorAll('[id^="sel_zyzdy_"]');
    for (var r = 0; r < units.length; r++) {
      var u = units[r], rid = u.id.replace('sel_zyzdy_', '');
      var row = { idx: r, unitSelectId: u.id, hasFactor: !!D.getElementById('sel_zxyz_' + rid) };
      row.hasLikelihood = !!D.getElementById('div_knx_' + rid);
      row.hasEvents = !!D.getElementById('div_fxsj_' + rid);
      row.hasSeverity = !!D.getElementById('sel_hgyzd_' + rid);
      row.hasRiskValue = !!D.getElementById('inp_fxz_' + rid);
      row.hasLevel = !!D.getElementById('inp_fxdj_' + rid);
      var fx = D.getElementById('inp_fxz_' + rid);
      row.riskValue = fx ? fx.value : null;
      var lv = D.getElementById('inp_fxdj_' + rid);
      row.level = lv ? lv.value : null;
      form.riskRows.push(row);
    }
  } catch (e6) { warn('riskRows 采集异常: ' + e6.message); }

  /* ---- 6. 弹层 ---- */
  try {
    var lays = D.querySelectorAll('.layui-layer');
    for (var h = 0; h < lays.length; h++) {
      form.layers.push({
        text: (lays[h].innerText || '').replace(/\s+/g, ' ').trim().slice(0, 120),
        visible: !!lays[h].offsetParent
      });
    }
  } catch (e7) { warn('layers 采集异常: ' + e7.message); }
  if (form.layers.length) warn('页面存在 ' + form.layers.length + ' 个弹层，可能挡住表单（坑④）——先关弹层再填');

  /* ---- 7. 隐藏发起按钮（layui 隐藏按钮 .click() 无效）—— 坑⑭ ---- */
  try {
    var bs = D.getElementById('btn_submit');
    if (bs) {
      form.submitButton = elState(bs);
      form.submitButton.text = (bs.innerText || bs.value || '').trim();
      if (form.submitButton.hidden) warn('btn_submit 处于隐藏态，直接 .click() 无效，走正规发起入口（坑⑭）');
    }
  } catch (e8) { warn('submitButton 采集异常: ' + e8.message); }

  OUT.contract = form;
  OUT.ok = true;
  OUT.contract.counts = {
    inputs: form.inputs.length, selects: form.selects.length, textareas: form.textareas.length,
    buttons: form.buttons.length, xmSelects: form.xmSelects.length,
    riskRows: form.riskRows.length, layers: form.layers.length
  };
  return JSON.stringify(OUT);
})();
