// hyjl_fast.js —— 航次会议「免点击」快办脚本（2026-11-29 依据 dopage.js 真实保存逻辑编写）
//
// 用法：在会议表单帧内执行（帧地址 TemplateHtmls/hyjl/def/dopage.html，已点过“新增”并加载完毕）。
//   const cfg = {...};               // 见 references/config.example.json
//   hyjlFastFill(cfg);                // 只填，不落库
//   hyjlFastSave(cfg);                // 填 + 保存（等价于点“保存”，不弹窗、不关闭）
//   hyjlFastSubmit(cfg, cfg.shrid);   // 填 + 直接提交至指定人（等价于“发起/提交”）
//
// 原理：页面自身 saveData()/submitData() 会把表单数据送 getSaveJson() → sobj → GET
//   DataOperate/DataHandler.ashx?action=uphyjlobj&data=<json>&token=<TK>&type=save|submit
// 本脚本只负责把 sobj 需要的字段一次性写进页面变量，再调用页面函数，因此与手工点按钮落库结果一致，
// 但跳过了 xm-select 选人、laydate 弹层、layui 提交至弹窗三处最耗时/最易卡的环节。

(function () {
  var FIELDS = ['hyzt', 'hylxid', 'cbid', 'cbhc', 'mjsy', 'hydd', 'sj', 'jlsj', 'hynr'];

  function setVal(id, v) {
    var el = document.getElementById(id);
    if (!el) return false;
    el.value = v == null ? '' : v;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    return true;
  }

  function applyRoster(cfg) {
    // ryinfo 是页面全局变量，服务端保存读的就是它：chrid/chrmc、zcrid/zcrmc、jlrid/jlrmc
    if (typeof ryinfo === 'undefined') throw new Error('ryinfo 未定义：不在会议表单帧内？');
    ryinfo.chrid = (cfg.chrid || []).join(',');
    ryinfo.chrmc = (cfg.chrmc || []).join(',');
    ryinfo.zcrid = cfg.zcrid; ryinfo.zcrmc = cfg.zcrmc;
    ryinfo.jlrid = cfg.jlrid; ryinfo.jlrmc = cfg.jlrmc;
  }

  function collect(cfg) {
    return {
      hyzt: cfg.hyzt, hylxid: cfg.hylxid, cbid: cfg.cbid, cbhc: cfg.cbhc || '',
      mjsy: cfg.mjsy || '', hydd: cfg.hydd, sj: cfg.sj, jlsj: cfg.jlsj, hynr: cfg.hynr
    };
  }

  function checkNaming(cfg) {
    var bad = [];
    var body = cfg.hynr || '';
    if (!/^航前会议[0-9]+[A-Z]?$/.test(cfg.hyzt || '')) bad.push('会议主题须为「航前会议+航次号」');
    if ((cfg.cbhc || '') === '') bad.push('航次号为空');
    var len = body.replace(/\s/g, '').length;
    if (len < 500 || len > 650) bad.push('正文 ' + len + ' 字，须 500–650 字');
    // 地名红线（2026-11-29 用户核对 AIS 后定）：去程与东口都经{{主航道}}、都不经{{西口航道地标}}；{{西口航道地标}}只在西口
    if ((cfg.leg === 'out' || cfg.leg === 'back_e') && /{{西口航道地标}}/.test(body)) bad.push('去程/东口正文出现“{{西口航道地标}}”（该角只在西口线）');
    if (cfg.leg === 'back_ww' && /经穿{{主航道}}/.test(body)) bad.push('西口写“经穿{{主航道}}”，应写“经{{主航道}}”');
    if (/不经过{{主航道}}|不经{{主航道}}|{{主航道}}.*不经过/.test(body)) bad.push('出现“不经过{{主航道}}”，东口与去程均经{{主航道}}');
    if (/这条水|这一水|下一水|同一水/.test(body)) bad.push('出现“水”字表述，应用“同一航次/下一航次”');
    if (!cfg.sj || !cfg.jlsj) bad.push('会议时间或记录时间未填');
    return bad;
  }

  window.hyjlFastFill = function (cfg) {
    var bad = checkNaming(cfg);
    if (bad.length) throw new Error('开工校验未过：' + bad.join('；'));
    applyRoster(cfg);
    FIELDS.forEach(function (k) { setVal(k, cfg[k]); });
    if (typeof mode !== 'undefined') mode = cfg.mode || 'add';
    return collect(cfg);
  };

  window.hyjlFastSave = function (cfg) {
    var data = collect(cfg);
    applyRoster(cfg);
    FIELDS.forEach(function (k) { setVal(k, cfg[k]); });
    // 页面判据：mode='add' / 'edit'；id 为空串即新建
    window.saveData(data);
    return { action: 'save', id: window.id, mode: window.mode };
  };

  window.hyjlFastSubmit = function (cfg, shrid) {
    var data = collect(cfg);
    applyRoster(cfg);
    FIELDS.forEach(function (k) { setVal(k, cfg[k]); });
    window.submitData(data, shrid);   // type=submit, nextshr=shrid
    return { action: 'submit', nextshr: shrid };
  };

  // 回读：表单帧里核当前草稿是否已落库（须知：保存后服务端 id 未必立即回填）
  window.hyjlReadback = function (cb) {
    var parm = 'action=gethyjllist&hynr=&cbid=&chr=&lb=cb&bt=&et=&pgidx=1&pgsize=3&yxzt=&hyzt=&token=' + token;
    window.getAjaxAsync(window.opdataUrl, parm, cb);
  };
})();
