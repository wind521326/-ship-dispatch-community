/* 开航前自查 一次性填单脚本（2026-11-29）
   用法：把 make_scfg.py 生成的 SCFG 与本文件拼成一段 eval，在表单所在 window 执行 __sc.fill(SCFG)。
   设计要点（与航次计划同一套思路，2026-12-15 升级支持散货船 43 项）：
   - 43 模板每项带 guid=平台真实 input name 后缀，优先 rdo_<guid> 精确点选（防行文本串段）；
     27 模板无 guid 则按 DOM 行文本 + match 关键词定位，行序变了也不怕；
   - 岗位指派（发起阶段）用 zcsel_<zcmxid> 的 option 文本匹配“船长/大副/轮机长”；
   - 检查结果点 layui radio：点 input 的 nextElementSibling(.layui-form-radio)，再回读 checked 核对；
   - 未匹配项、回读不符项全部进 report.fail，不静默；
   - 阶段：init=当前港/下一港+岗位指派；inspect=本账号负责项；confirm=确认意见+日期。 */
(function () {
  function findDoc() {
    var hit = null;
    (function walk(d, dep) {
      if (hit || dep > 8) return;
      if (d.getElementById && (d.getElementById('tx_czqryj') || d.getElementById('dqgk') || d.getElementById('btn_submit'))) { hit = d; return; }
      var fs = d.querySelectorAll ? d.querySelectorAll('iframe') : [];
      for (var i = 0; i < fs.length; i++) { var x = null; try { x = fs[i].contentDocument; } catch (e) { } if (x) walk(x, dep + 1); }
    })(document, 0);
    return hit;
  }

  function setVal(doc, id, v) {
    var e = doc.getElementById(id);
    if (!e) return false;
    var proto = e.tagName === 'TEXTAREA' ? e.constructor.prototype : e.constructor.prototype;
    try { Object.getOwnPropertyDescriptor(proto, 'value').set.call(e, v); } catch (err) { e.value = v; }
    e.dispatchEvent(new Event('input', { bubbles: true }));
    e.dispatchEvent(new Event('change', { bubbles: true }));
    return true;
  }

  function rows(doc) {
    var out = [], seen = {};
    doc.querySelectorAll('input[type=radio][name^="rdo_"]').forEach(function (r) {
      var zid = r.name.slice(4);
      if (seen[zid]) return; seen[zid] = 1;
      var tr = r.closest('tr');
      out.push({ zid: zid, text: tr ? (tr.innerText || '').replace(/\s+/g, ' ') : '' });
    });
    return out;
  }

  function pickRadio(doc, zid, val) {
    var r = doc.querySelector('input[type=radio][name="rdo_' + zid + '"][value="' + val + '"]');
    if (!r) return false;
    var box = r.nextElementSibling;
    (box || r).dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
    (box || r).dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
    (box || r).click();
    return true;
  }

  function setRole(doc, zid, role) {
    var sel = doc.getElementById('zcsel_' + zid);
    if (!sel) return false;
    for (var i = 0; i < sel.options.length; i++) {
      if ((sel.options[i].text || '').indexOf(role) >= 0) {
        sel.selectedIndex = i;
        sel.dispatchEvent(new Event('change', { bubbles: true }));
        return true;
      }
    }
    return false;
  }

  // 发起页岗位指派（2026-12-08 修复）：发起页只有 zcsel_ 岗位下拉、没有 rdo_ 检查行，
  // 不能靠 rows(doc) 的行文本匹配（否则 27 项全报未匹配）。改为取所有 zcsel_ 按 DOM 顺序，
  // 与 cfg.items 的 idx 顺序一一对应直接指派；岗位文本回读核对。
  function fillRolesInit(doc, cfg, R) {
    var sels = Array.prototype.slice.call(doc.querySelectorAll('select[id^="zcsel_"]'));
    var matched = [];
    R.rows = sels.length;
    if (sels.length < cfg.items.length) {
      R.fail.push('发起页岗位下拉不足：' + sels.length + '/' + cfg.items.length);
    }
    cfg.items.forEach(function (it, i) {
      var sel = sels[i];
      if (!sel) { R.fail.push('无岗位下拉 第' + it.idx + '项'); return; }
      var zid = sel.id.slice(6);
      if (setRole(doc, zid, it.role)) matched.push({ idx: it.idx, zid: zid, role: it.role });
      else R.fail.push('岗位指派失败 第' + it.idx + '项（' + it.role + '）');
    });
    R.matched = matched.length;
    return matched;
  }

  function verify(doc, matched) {
    var bad = [];
    matched.forEach(function (m) {
      var r = doc.querySelector('input[type=radio][name="rdo_' + m.zid + '"][value="' + m.value + '"]');
      if (!r || !r.checked) bad.push('第' + m.idx + '项=' + m.value);
    });
    return bad;
  }

  // 收集所有 window/iframe 的 layui 弹层（提交审核层、提交成功提示可能挂在不同层）
  function collectLayers() {
    var out = [], roots = [];
    try { roots.push(window); } catch (e) { }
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
  function layerText(L) { return ((L.innerText || L.textContent || '') + '').replace(/\s+/g, ''); }

  // 提交防谎报（2026-12-11 220 复盘固化）：点 btn_submit 后必须处理"提交审核"弹层——
  // 确定只点一次 .layui-layer-btn0，再捕获"提交成功"回执才置 ok/done。
  // inspect/init 阶段没点到审核层确定 / 没捕获成功回执 → 判失败，不再报 ok:true 欺骗调用方。
  // confirm 阶段实测无审核层、点 btn_submit 即提交，等 3 轮后如实标注"须外部回读列表核对"。
  function submitAndVerify(doc, cfg, R) {
    var b = doc.getElementById('btn_submit') || doc.getElementById('btn_save');
    if (!b) { R.fail.push('提交按钮缺失'); R.ok = false; R.done = true; return; }
    b.click(); R.submitClicked = true;
    var tries = 0, confirmed = false;
    (function poll() {
      tries++;
      var b0 = null, success = false;
      collectLayers().forEach(function (L) {
        var t = layerText(L);
        if (!confirmed && t.indexOf('提交审核') >= 0) {
          var x = L.querySelector('.layui-layer-btn0');
          if (x) b0 = x;
        }
        if (/提交成功|操作成功|提交审核成功/.test(t)) success = true;
      });
      if (b0) { b0.click(); confirmed = true; R.layerConfirmed = true; R.layerEvents = (R.layerEvents || []).concat(['提交审核确定×1']); }
      if (success && confirmed) {
        R.layerSuccess = true;
      } else if (cfg.stage === 'confirm' && tries >= 3) {
        R.layerSuccess = true;
        R.note = '船长确认无审核弹层，已点提交；须外部回读列表核对状态变已完结';
      } else if (tries >= 8) {
        R.layerSuccess = false;
        R.fail.push(confirmed ? '已点审核确定但未捕获提交成功回执，须外部回读列表核对' : '提交后未捕获提交审核弹层，疑未落库，须外部回读列表核对');
      } else { setTimeout(poll, 350); return; }
      R.ok = R.fail.length === 0 && R.layerSuccess !== false;
      R.done = true;
    })();
  }

  window.__sc = {
    fill: function (cfg) {
      window.__scResult = { ok: false, stage: cfg.stage, fail: [], matched: 0 };
      var doc = findDoc();
      if (!doc) { window.__scResult.fail.push('找不到表单'); return; }
      var R = window.__scResult;
      var matched = [];

      try {
        if (cfg.dqgk) setVal(doc, 'dqgk', cfg.dqgk);
        if (cfg.xygk) setVal(doc, 'xygk', cfg.xygk);
      } catch (e) { R.fail.push('港口：' + e.message); }

      if (cfg.stage === 'init') {
        // 发起页无 rdo_ 行：按 zcsel_ 顺序直接指派岗位，不走行文本匹配
        matched = fillRolesInit(doc, cfg, R);
      } else {
        // 检查/确认页有 rdo_ 行：按行文本匹配勾选
        var all = rows(doc);
        R.rows = all.length;
        cfg.items.forEach(function (it) {
          var row = null, zid = null;
          // 43 模板每项带 guid=平台真实 input name 后缀（rdo_<guid>），优先精确点选，
          // 避免行文本串段/错位（2026-12-15 223B 踩坑后固化）；27 模板无 guid 自动走行文本兜底。
          if (it.guid && doc.querySelector('input[type=radio][name="rdo_' + it.guid + '"]')) {
            zid = it.guid;
            row = { zid: zid, text: '', used: 1 };
            for (var k = 0; k < all.length; k++) { if (all[k].zid === it.guid) { all[k].used = 1; break; } }
          } else {
            for (var i = 0; i < all.length; i++) {
              if (all[i].used) continue;
              if ((it.match && all[i].text.indexOf(it.match) >= 0) || (it.name && all[i].text.indexOf(it.name.slice(0, 10)) >= 0)) { row = all[i]; break; }
            }
            if (row) { row.used = 1; zid = row.zid; }
          }
          if (!zid) { R.fail.push('未匹配第' + it.idx + '项（' + (it.match || it.name || it.guid) + '）'); return; }
          matched.push({ idx: it.idx, zid: zid, value: it.value, role: it.role });
          if (!pickRadio(doc, zid, it.value)) R.fail.push('勾选失败 第' + it.idx + '项（zid=' + zid + '）');
        });
        R.matched = matched.length;
        R.byGuid = cfg.items.filter(function (it) { return it.guid; }).length;
      }

      if (cfg.stage !== 'init') {
        if (!setVal(doc, 'tex_zgms', cfg.zgms || '无')) R.fail.push('整改描述字段缺失');
      }
      if (cfg.stage === 'confirm') {
        if (cfg.opinion) { if (!setVal(doc, 'tx_czqryj', cfg.opinion)) R.fail.push('确认意见字段缺失'); }
        if (cfg.date) {
          var okD = setVal(doc, 'tx_czqrrq', cfg.date) || setVal(doc, 'tx_czqrrj', cfg.date);
          if (!okD) R.fail.push('确认日期字段缺失');
        }
      }

      setTimeout(function () {
        if (cfg.stage === 'init') {
          // 发起页无 rdo_ 勾选，改为回读岗位下拉文本核对
          var badRole = [];
          matched.forEach(function (m) {
            var sel = doc.getElementById('zcsel_' + m.zid);
            var txt = sel && sel.selectedIndex >= 0 ? (sel.options[sel.selectedIndex].text || '') : '';
            if (txt.indexOf(m.role) < 0) badRole.push('第' + m.idx + '项岗位=' + txt + '≠' + m.role);
          });
          if (badRole.length) R.fail = R.fail.concat(badRole);
        } else {
          R.bad = verify(doc, matched);
          if (R.bad.length) R.fail = R.fail.concat(R.bad.map(function (b) { return '回读不符 ' + b; }));
        }
        R.counts = {
          checked: doc.querySelectorAll('input[type=radio][name^="rdo_"]:checked').length,
          yes: doc.querySelectorAll('input[type=radio][name^="rdo_"]:checked[value="1"]').length,
          na: doc.querySelectorAll('input[type=radio][name^="rdo_"]:checked[value="3"]').length,
          no: doc.querySelectorAll('input[type=radio][name^="rdo_"]:checked[value="2"]').length
        };
        if (cfg.save) {
          var s = doc.getElementById('btn_save'); if (s) s.click();
        }
        if (cfg.submit) {
          // 保存前核对通过（回读 fail 空）才提交；fail 非空拒绝提交、只报差异，不谎报。
          // 提交防谎报：submitAndVerify 内部补点审核层确定+捕获成功回执后才异步置 R.ok/R.done。
          if (R.fail.length) {
            R.refused = '回读核对未通过，拒绝提交：' + R.fail.join('; ');
            R.ok = false; R.done = true;
          } else {
            submitAndVerify(doc, cfg, R);
          }
        } else {
          R.ok = R.fail.length === 0;
          R.done = true;
        }
      }, 400);
    }
  };
})();
