/* {{船名}} 航次指令 · 一次性填表（oneshot_hczl.js，2026-12-08 新建）
 *
 * 目的：航次指令表单字段少但每次手敲，改为一次注入、一次调用填完并回读自检。
 * 表单：gscbhczl/dopage.html?do=add（航次计划管理 → 航次指令 tab → 新增）
 *
 * 注入与调用（在表单 iframe 的 window 上）：
 *   w.eval(src);                       // 得到 w.__hczl
 *   w.__hczl.fill(CFG);                // 立即返回 {started:true}，结果写 w.__hczlResult
 *   // 轮询 w.__hczlResult，done=true 且 fail 为空即成功
 *
 * CFG 结构：
 * {
 *   hc:'217', jhzxsj:'2026-12-08 12:00:00', cfg:'{{装货港}}', tjg:'',
 *   mdg:'{{卸货港}}', nzxhwmc:'渣土', zhl:'{{载货量}}吨', qtxx:'装载渣土{{载货量}}吨。',
 *   yj_1:'',
 *   submit:false, save:false          // 默认只填不提交；发起是另一动作、另行处理
 * }
 *
 * 口径：途经港 tjg 恒留空（固定航线）；载货量 zhl 带"吨"；字段一律原生 setter 触发 input/change。
 */
(function () {
  if (window.__hczl) return 'already';
  function setVal(doc, id, v) {
    var e = doc.getElementById(id);
    if (!e) return false;
    var proto = e.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
    var d = Object.getOwnPropertyDescriptor(proto, 'value');
    if (d && d.set) { d.set.call(e, v == null ? '' : v); }
    else { e.value = v == null ? '' : v; }
    e.dispatchEvent(new Event('input', { bubbles: true }));
    e.dispatchEvent(new Event('change', { bubbles: true }));
    return true;
  }
  // 递归收集所有 window/iframe 的 layui 弹层（提交审核层可能挂在不同层）
  function collectLayers() {
    var out = [], roots = [window];
    try { if (window.parent && window.parent !== window) roots.push(window.parent); } catch (e) { }
    try { if (window.top && window.top !== window.parent && window.top !== window) roots.push(window.top); } catch (e) { }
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
  // 发起防谎报（2026-12-11）：点 btn_submit 后处理"提交审核"弹层——点一次
  // .layui-layer-btn0 确定（下一执行人默认{{船长}}，正确），捕获"提交成功/操作成功"回执
  // 才置 R.ok/R.done；未捕获判失败不谎报 ok:true。
  function submitAndVerify(doc, R) {
    // 2026-12-27 231 航次计划超时（次要类）：do=add 新增页保存后直接点提交会撞 PK_T_B_CBHCZL，
    // 回列表重进 do=edit 再提交才落库。闸门化：新增页一律拒绝直接提交，只许 save。
    var HREF = ''; try { HREF = (doc.location && doc.location.href) || ''; } catch (e) { }
    if (/(\?|&)do=add/.test(HREF)) {
      R.fail.push('refused: 当前是 do=add 新增页，直接提交会撞 PK 主键冲突；须先 btn_save 保存→回列表点行内「编辑」进 do=edit 再提交');
      R.refused = true; R.ok = false; R.done = true; return;
    }
    var b = doc.getElementById('btn_submit');
    if (!b) { R.fail.push('发起按钮缺失'); R.ok = false; R.done = true; return; }
    b.click(); R.submitClicked = true;
    var tries = 0;
    (function poll() {
      tries++;
      var b0 = null, success = false;
      collectLayers().forEach(function (L) {
        var t = ((L.innerText || L.textContent || '') + '').replace(/\s+/g, '');
        if (!R.layerConfirmed && t.indexOf('提交审核') >= 0) { var x = L.querySelector('.layui-layer-btn0'); if (x) b0 = x; }
        if (/提交成功|操作成功/.test(t)) success = true;
      });
      if (b0) { b0.click(); R.layerConfirmed = true; }
      if (success) R.layerSuccess = true;
      if (success && R.layerConfirmed) { R.ok = R.fail.length === 0; R.done = true; }
      else if (tries >= 20) {
        R.fail.push(R.layerConfirmed ? '审核层已确定但未捕获提交成功回执，须回列表核对' : '未捕获提交审核层，疑发起未成功，须回列表核对');
        R.ok = false; R.done = true;
      } else { setTimeout(poll, 350); return; }
    })();
  }
  function findForm(doc, dep) {
    if (dep > 9) return null;
    if (doc.getElementById && doc.getElementById('hc')) return doc;
    var fs = doc.querySelectorAll ? doc.querySelectorAll('iframe') : [];
    for (var i = 0; i < fs.length; i++) {
      var x = null; try { x = fs[i].contentDocument; } catch (e) { continue; }
      if (!x) continue;
      var r = findForm(x, dep + 1); if (r) return r;
    }
    return null;
  }
  window.__hczl = {
    fill: function (cfg) {
      window.__hczlResult = { ok: false, fail: [], done: false };
      var R = window.__hczlResult;
      var doc = findForm(document, 0);
      if (!doc) { R.fail.push('找不到航次指令表单'); R.done = true; return { started: false }; }
      var FIELDS = ['hc', 'jhzxsj', 'cfg', 'tjg', 'mdg', 'nzxhwmc', 'zhl', 'qtxx', 'yj_1'];
      setTimeout(function () {
        try {
          FIELDS.forEach(function (id) {
            if (cfg[id] !== undefined && !setVal(doc, id, cfg[id])) R.fail.push('字段缺失 ' + id);
          });
          R.readback = {};
          FIELDS.forEach(function (id) {
            var e = doc.getElementById(id);
            R.readback[id] = e ? e.value : '(missing)';
            if (cfg[id] !== undefined && R.readback[id] !== String(cfg[id])) {
              R.fail.push('回读不符 ' + id + '=' + R.readback[id]);
            }
          });
          if (cfg.submit) {
            // 保存前核对通过（回读 fail 空）才发起；fail 非空拒绝发起、只报差异，不谎报
            if (R.fail.length) {
              R.refused = '回读核对未通过，拒绝发起：' + R.fail.join('; ');
              R.ok = false; R.done = true;
            } else {
              submitAndVerify(doc, R);  // 异步：内部点审核层确定+捕获回执后才置 ok/done
            }
          } else if (cfg.save) {
            var s = doc.getElementById('btn_save');
            if (s) s.click();
          }
        } catch (e) { R.fail.push('异常 ' + e.message); }
        if (!cfg.submit || R.refused) { R.ok = R.fail.length === 0; R.done = true; }
      }, 120);
      return { started: true };
    }
  };
})();
