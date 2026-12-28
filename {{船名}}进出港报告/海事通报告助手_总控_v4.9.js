// 文档地址：https://docs.hamibot.com/
// ============ 海事通报告助手·总控 v4.9（五合一） ============
// 点运行 → 弹窗选业务 → 选航线 → 自动填完 → 停在完成页 → 人核对后点「提交」
//
// v4.1 改动（相对 v4）：
// 1. ★每次运行前固定清一次缓存（独立于自救次数，自救仍最多一次）
// 2. ★修复危险品「否」选不中：控件文本带图标前缀（如 " 否"）也能定位
// 3. ★完成页体检提示更诚实：载货量能读则读，危险品改提示人工核对
//
// v4.2 改动（相对 v4.1）：
// 4. ★修复运行前清缓存抓错「我的」：先回首页，「我的」必须在屏幕下 18%，两次机会
//
// v4.3 改动（相对 v4.2）：
// 5. ★新增 forceHome()：不管停在表单/我的/设置/列表页都自动回首页（自带弹窗清理，
//    8 轮回不去就强杀重启），运行前清缓存改用它 —— 不用人工先退首页
//
// v4.4 改动（相对 v4.3）：
// 6. ★清完缓存停在「我的」页 back 退不出去 → 新增 restartAppHome() 强杀重启必回首页
// 7. ★forceHome 识别「我的」页提前转强杀；业务导航 goHome()→forceHome()
// 8. ★两处「进出港报告」入口 bounds() 加保护，杜绝 Path bounds must not be negative 崩溃
//
// v4.5 改动（相对 v4.4）：
// 9. ★force-stop 需 root 在本环境无效 → 改用 relaunchClean()：CLEAR_TASK+NEW_TASK
//    标准 Android 重启（普通权限即可），清缓存后/识别到设置页都能真回首页
//
// v4.6 改动（相对 v4.5）：
// 10. ★该 APP 是 Flutter，系统 back() 对「我的/设置」页无效（找不到返回键）→
//     新增 tapTopBack() 点页面左上角返回箭头；restartAppHome 改为主力靠它逐层退
// 11. ★回首页全程不再依赖 system back，CLEAR_TASK 重启 + 左上角箭头 + 底部首页 tab 多路兜底
//
// v4.7 改动（相对 v4.6）★★★关键根因修复★★★：
// 12. ★★截图确认：该 APP 底部导航叫「主页」不是「首页」（办事/我的办件/主页/航行服务/我的）！
//     旧版一直找「首页」→ 永远找不到 → 卡死。新增 homeTabBtn() 认「主页/首页/办事」，
//     所有回首页处统一用它；「我的」页也是底部 tab 页，点「主页」即可直接回，不再靠 back/强重启
// 13. ★去掉「我的」页提前 break；清缓存后改用 forceHome 点主页 tab 回首页
//
// v4.8 改动（相对 v4.7）：
// 14. ★进港报告不再填写前吃水/后吃水/水面以上最大高度，全部由 APP 自动带出（删掉进港两航线的 setDraft）
// 15. ★出港报告「水面以上最大高度」改为动态计算：18 - 后吃水（新增 setOutDraft）
// 16. ★{{装货港}}出港吃水改为：前吃水 3.58 / 后吃水 4.10 → 高度自动 13.90
//
// v4.9 改动（相对 v4.8）：
// 17. ★{{卸货港}}出港吃水改为：前吃水 0.4 / 后吃水 2.5 → 高度自动 15.50（18-2.5）
//
// 一级菜单：进港报告 / 出港报告 / 报告变更
//   进港报告 → {{装货港}}进港（{{卸货港}}→宁波·空船） / {{卸货港}}进港（宁波→{{卸货港}}·重载）
//   出港报告 → {{装货港}}出港（宁波→舟山·重载{{载货量}}吨） / {{卸货港}}出港（{{卸货港}}→宁波·空船）
//   报告变更 → 直接进变更流程（原因=延迟或提早，时间=当前+15分钟，可改30分钟）
//
// 统一规则（按船东要求）：
// 1. 导航节奏全部对齐「{{装货港}}出港 v3.3」：探测式启动、秒点入口、列表页直达
// 2. 清缓存自救整个运行最多一次（运行前的那次不计入）
// 3. 进 APP 发现不在首页（上次操作结束没退出）→ 先自动退回首页再办事
//
// 各航线参数（已按船东实测定死）：
// ┌──────────────┬────────┬──────────────────┬────────────┬──────────────┐
// │ 业务          │ 泊位/港口 │ 吃水/高度         │ 货物        │ 时间默认       │
// ├──────────────┼────────┼──────────────────┼────────────┼──────────────┤
// │ {{装货港}}进港(返程) │ 海河    │ 自动带出（不填）   │ 空船·删除   │ 预抵=当前+3.5h │
// │ {{卸货港}}进港(去程) │ 围垦区  │ 自动带出（不填）   │ 保留带出    │ 预抵=当前+12h  │
// │ {{装货港}}出港      │ →舟山   │ 3.58/4.10/13.90  │ 岩砂土{{载货量}}吨│ 预离=当前+2h   │
// │ {{卸货港}}出港      │ →宁波   │ 0.4/2.5/15.50    │ 空船        │ 预离=当前+1h50m│
// │ 报告变更      │ —      │ —                │ —          │ 当前+15分钟    │
// └──────────────┴────────┴──────────────────┴────────────┴──────────────┘
// 注：出港高度 = 18 - 后吃水，由 setOutDraft() 自动计算；{{卸货港}}出港 18-2.5=15.50，{{装货港}}出港 18-4.10=13.90

var PKG = 'com.huihai.hst';
var CARGO_TONS = '1450';       // {{装货港}}出港载货量（按实际改）

var logLines = [];
var healedOnce = false;        // ★本次运行最多清一次缓存（仅指自救，不含运行前那次）
function note(s) { logLines.push(s); log(s); }

// ================= 通用工具（{{装货港}}出港 v3.3 版，全部短超时提速） =================
function grabPage(n) {
  var all = textMatches(/[\s\S]+/).find();
  var t = [];
  for (var i = 0; i < Math.min(all.size(), n || 60); i++) {
    var s = String(all.get(i).text() || '').trim();
    if (s) t.push(s);
  }
  return t.join(' | ');
}
function pageHas(t) { return textContains(t).findOne(1200) !== null; }
// APP 自身异常提示（查询失败 / 系统繁忙 …）
function broken() {
  if (textContains('查询失败').findOne(300)) return true;
  var ks = ['请稍后', '系统繁忙', '网络异常', '加载失败'];
  for (var i = 0; i < ks.length; i++) if (textContains(ks[i]).findOne(80)) return true;
  return false;
}
// 只在真的弹了报错框时才点「确认」——绝不能盲点，否则会点到时间选择器的「确定」把时间写错
function killError() {
  if (!broken()) return false;
  var b = text('确认').findOne(1200) || text('确定').findOne(800) || text('知道了').findOne(600);
  if (b) { b.click(); sleep(1500); return true; }
  return false;
}
function dismissPopup() {
  var b = text('确认').findOne(800) || text('确定').findOne(500) || text('知道了').findOne(500);
  if (b) { b.click(); sleep(1200); return true; }
  return false;
}
// ★清缓存自救：整个运行最多一次（healedOnce 标记）
function selfHeal() {
  if (healedOnce) { note('（本次运行已清过缓存，不再重复清）'); return false; }
  healedOnce = true;
  try {
    note('🔧 触发自救：清缓存');
    dismissPopup(); sleep(1500);
    var mine = textContains('我的').findOne(3000);
    if (!mine) { back(); return false; }
    mine.click(); sleep(2500);
    var set = textContains('设置').findOne(3000);
    if (!set) { back(); return false; }
    set.click(); sleep(2000);
    var clr = textContains('清除缓存').findOne(3000);
    if (clr) {
      clr.click(); sleep(1500);
      var ok = text('确认').findOne(2000) || text('确定').findOne(1500);
      if (ok) { ok.click(); sleep(2000); }
      note('✅ 已清缓存');
    }
    for (var b = 0; b < 3; b++) { back(); sleep(1200); }
    dismissPopup();
    return true;
  } catch (e) { note('⚠ 自救异常: ' + e); return false; }
}

// ★★ v4.2 修复：运行前清缓存（每次办事前固定执行一次，不占用自救次数）★★
// 修复点：表单页没有全局底部导航，旧版 fallback 会抓到页面中间的「我的xxx」→
//         必须先 goHome() 回首页，且「我的」必须落在屏幕下 18% 才算数；给两次机会。
// ★v4.3 新增：强制回首页 —— 不管 APP 停在哪一页（表单页/我的/设置/列表页），
// 自带弹窗清理；8 轮还回不去就强杀重启（APP 首页是 launcher activity，重启必回首页）。
function forceHome() {
  note('— 强制回首页 —');
  app.launch(PKG);
  sleep(1800);
  for (var round = 1; round <= 8; round++) {
    try {
      closeTimePopup();          // 先点「取消」关时间滚轮，避免下面的 dismissPopup 误点「确定」写错时间
      dismissPopup();            // 再关查询失败/系统繁忙等报错框
      if (onHome()) { note('✅ 已在首页（第' + round + '轮）'); return true; }
      // ★v4.7 找底部「主页/首页/办事」tab（该 APP 底部叫「主页」）
      //  「我的」页也是底部 tab 页，点「主页」即可直接回首页，不再依赖 back/强重启
      var ht = homeTabBtn();
      if (ht) {
        var hb = ht.bounds();
        note('↩ 点底部 tab @' + hb.centerX() + ',' + hb.centerY());
        if (!ht.click()) click(hb.centerX(), hb.centerY());
        sleep(2200);
        closeTimePopup(); dismissPopup();
        if (onHome()) { note('✅ 已点底部 tab 回到首页'); return true; }
        continue;
      }
      // 没有底部 tab → 深层表单/设置页，点左上角返回箭头退一层（不靠系统 back）
      note('↩ 第' + round + '轮：无底部 tab → 点左上角返回箭头（当前: ' + grabPage(12).slice(0, 100) + '）');
      back(); sleep(1500);
    } catch (e) { note('⚠ forceHome 第' + round + '轮异常: ' + e); }
  }
  // 兜底：强重启（CLEAR_TASK，不依赖 root）。首页是 launcher activity，重启后必然停在首页
  note('⚠ 常规回首页失败 → 强重启 APP');
  return restartAppHome();
}

// ★v4.6：不依赖 root/shell 的强重启 —— CLEAR_TASK + NEW_TASK 清掉整个任务栈
function relaunchClean() {
  try {
    importClass(android.content.Intent);
    var i = app.getLaunchIntentForPackage(PKG);
    if (!i) { note('⚠ getLaunchIntentForPackage 返回空'); return false; }
    i.addFlags(android.content.Intent.FLAG_ACTIVITY_CLEAR_TASK | android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
    app.startActivity(i);
    return true;
  } catch (e) { note('⚠ CLEAR_TASK 重启失败: ' + e); return false; }
}

// ★★关键修复：点页面左上角「返回箭头」。该 APP 是 Flutter，系统 back() 对「我的/设置」页无效，
// 必须点页面自己的返回箭头（左上角的 < 图标）才能退。这才是真正"找得到的返回键"。
function tapTopBack() {
  var w = device.width, h = device.height;
  // ① 带「返回/back」语义的控件且在屏幕上半
  try {
    var backs = textMatches(/返回|back/i).find();
    for (var i = 0; i < backs.size(); i++) {
      var bb = backs.get(i).bounds();
      if (bb.centerY() < h * 0.25 && (bb.right - bb.left) > 20) {
        note('点「返回」文字 @' + bb.centerX() + ',' + bb.centerY());
        if (!backs.get(i).click()) click(bb.centerX(), bb.centerY());
        return true;
      }
    }
  } catch (e) { }
  // ② 左上角区域的可点击小元素（x<22%宽、y<16%高，20~200px）
  var cl = clickable(true).find();
  var cands = [];
  for (var i = 0; i < cl.size(); i++) {
    var b = cl.get(i).bounds();
    if (b.centerX() > w * 0.22 || b.centerY() > h * 0.16) continue;
    var ww = b.right - b.left, hh = b.bottom - b.top;
    if (ww < 20 || hh < 20 || ww > 200 || hh > 200) continue;
    var tx = String(cl.get(i).text() || '').trim();
    var dsc = '';
    try { dsc = String(cl.get(i).contentDescription() || ''); } catch (de) { }
    cands.push({ e: cl.get(i), b: b, tx: tx, dsc: dsc });
  }
  cands.sort(function (a, b) {
    var sa = (/返回|back/i.test(a.dsc) ? 0 : (a.tx === '' ? 1 : 2));
    var sb = (/返回|back/i.test(b.dsc) ? 0 : (b.tx === '' ? 1 : 2));
    return sa - sb || a.b.centerX() - b.b.centerX();
  });
  if (cands.length) {
    var c = cands[0];
    note('点左上角返回箭头 @' + c.b.centerX() + ',' + c.b.centerY() + ' desc=' + c.dsc + ' text=' + c.tx);
    if (!c.e.click()) click(c.b.centerX(), c.b.centerY());
    return true;
  }
  // ③ 几何兜底：左上角常见箭头位置
  var px = Math.round(w * 0.055), py = Math.round(h * 0.072);
  note('左上角几何兜底 @' + px + ',' + py);
  click(px, py);
  return true;
}

// ★强重启/回首页：CLEAR_TASK 优先；不行就点左上角返回箭头一层层退（不靠系统 back）
function restartAppHome() {
  note('— 强重启 APP 回首页 —');
  relaunchClean();
  sleep(2500);
  if (onHome()) { note('✅ 重启后已在首页'); return true; }
  app.launch(PKG);
  sleep(1200);
  for (var r = 1; r <= 14; r++) {
    try {
      closeTimePopup(); dismissPopup();
      if (onHome()) { note('✅ 已回到首页（第' + r + '轮）'); return true; }
      // ★v4.7 优先点底部「主页/首页/办事」tab（该 APP 底部叫「主页」）
      var ht = homeTabBtn();
      if (ht) {
        var hb = ht.bounds();
        note('↩ 点底部 tab @' + hb.centerX() + ',' + hb.centerY());
        if (!ht.click()) click(hb.centerX(), hb.centerY());
        sleep(1800);
        if (onHome()) { note('✅ 点底部 tab 回到首页'); return true; }
      } else {
        // 无底部 tab → 设置/我的等子页 → 点左上角返回箭头（关键）
        note('↩ 第' + r + '轮：无底部 tab → 点左上角返回箭头（当前: ' + grabPage(12).slice(0, 90) + '）');
        tapTopBack();
        sleep(1500);
      }
    } catch (e) { note('⚠ restartAppHome 第' + r + '轮异常: ' + e); }
  }
  note('⚠ 仍未回到首页: ' + grabPage(20).slice(0, 160));
  return false;
}

function clearCacheBeforeRun() {
  note('==== 🧹 运行前清缓存（本次运行固定执行一次）====');
  for (var attempt = 1; attempt <= 2; attempt++) {
    try {
      app.launch(PKG);
      sleep(2200);
      dismissPopup();
      // ★不管停在哪一页，先强制回首页（表单页/我的/设置/列表页都能处理）
      forceHome();
      sleep(1000);
      var lim = device.height * 0.82;
      var mine = bottomTab('我的');
      if (!mine) {
        var arr = text('我的').find();
        for (var i = 0; i < arr.size(); i++) {
          var bb = arr.get(i).bounds();
          if (bb.centerY() > lim) { mine = arr.get(i); break; }
        }
      }
      if (!mine) {
        var arr2 = textContains('我的').find();
        for (var i = 0; i < arr2.size(); i++) {
          var bb2 = arr2.get(i).bounds();
          if (bb2.centerY() > lim) { mine = arr2.get(i); break; }
        }
      }
      if (!mine) { note('⚠ 第' + attempt + '次：屏幕底部没找到「我的」'); continue; }
      var mb = mine.bounds();
      note('第' + attempt + '次：点底部「我的」@' + mb.centerX() + ',' + mb.centerY());
      if (!mine.click()) click(mb.centerX(), mb.centerY());
      sleep(2800);
      var set = findLoose('设置', 5000);
      if (!set) {
        note('⚠ 第' + attempt + '次：点「我的」后没找到「设置」，页面: ' + grabPage(20).slice(0, 160));
        back(); sleep(1200);
        continue;
      }
      var sb = set.bounds();
      if (!set.click()) click(sb.centerX(), sb.centerY());
      sleep(2000);
      var clr = findLoose('清除缓存', 5000);
      if (!clr) {
        note('⚠ 第' + attempt + '次：没找到「清除缓存」');
        back(); sleep(1000); back(); sleep(1000);
        continue;
      }
      var cb = clr.bounds();
      if (!clr.click()) click(cb.centerX(), cb.centerY());
      sleep(1500);
      var ok = text('确认').findOne(2000) || text('确定').findOne(1500);
      if (ok) { ok.click(); sleep(2000); }
      note('✅ 运行前已清缓存（第' + attempt + '次成功）');
      // ★v4.7 清完缓存后先点底部「主页」tab（该 APP 叫「主页」）；设置页要先退回我的再点主页
      if (!forceHome()) {
        note('⚠ 清缓存后没回到首页，业务导航会再试一次');
      }
      return true;
    } catch (e) { note('⚠ 运行前清缓存第' + attempt + '次异常: ' + e); }
  }
  note('⚠ 运行前两次清缓存都没成功，继续办事（运行中仍可自救一次）');
  return false;
}

// 关掉残留的时间滚轮弹窗（点「取消」，绝不能点「确认」，否则会写入错误时间）
function closeTimePopup() {
  var c = text('取消').findOne(800);
  if (c) { c.click(); sleep(1200); note('🔙 已关掉残留弹窗'); return true; }
  return false;
}
// 宽松查找：文字里夹空格、被拆成多个控件也能找到
function findLoose(kw, timeout) {
  var end = Date.now() + (timeout || 2500);
  while (Date.now() < end) {
    var e = clickable(true).textContains(kw).findOne(300) || textContains(kw).findOne(300);
    if (e) return e;
    var arr = className('android.widget.TextView').find();
    for (var i = 0; i < arr.size(); i++) {
      var tx = String(arr.get(i).text() || '').replace(/\s/g, '');
      if (tx.indexOf(kw) >= 0) return arr.get(i);
    }
    sleep(500);
  }
  return null;
}
// 找底部导航栏里的某个标签（只在屏幕下 15% 范围内找，避免点到页面中间的同名文字）
function bottomTab(name) {
  var lim = device.height * 0.85;
  var i, b;
  var arr = clickable(true).text(name).find();
  for (i = 0; i < arr.size(); i++) {
    b = arr.get(i).bounds();
    if (b.centerY() > lim) return arr.get(i);
  }
  var arr2 = text(name).find();
  for (i = 0; i < arr2.size(); i++) {
    b = arr2.get(i).bounds();
    if (b.centerY() > lim) return arr2.get(i);
  }
  return null;
}
// ★★v4.7 关键：该 APP 底部导航叫「主页」不是「首页」（办事/我的办件/主页/航行服务/我的）
// 统一找"回首页"的底部 tab：主页 > 首页 > 办事，只在屏幕下 15% 找
function homeTabBtn() {
  var names = ['主页', '首页', '办事'];
  var lim = device.height * 0.75;
  for (var n = 0; n < names.length; n++) {
    var t = bottomTab(names[n]);                       // 先精确（下 15%）
    if (!t) {                                          // 再放宽到下 25%
      var a = clickable(true).text(names[n]).find();
      for (var i = 0; i < a.size(); i++) {
        var b = a.get(i).bounds();
        if (b.centerY() > lim) { t = a.get(i); break; }
      }
    }
    if (!t) {
      var a2 = text(names[n]).find();
      for (var j = 0; j < a2.size(); j++) {
        var b2 = a2.get(j).bounds();
        if (b2.centerY() > lim) { t = a2.get(j); break; }
      }
    }
    if (t) { note('找到底部 tab「' + names[n] + '」'); return t; }
  }
  return null;
}
// ★判断是不是首页（短超时提速版，一次约 0.8 秒）
function onHome() {
  if (textContains('船舶进出港报告').findOne(250)) return false;
  if (textContains('报告撤销').findOne(250) || textContains('变更记录').findOne(250)) return false;
  return textContains('进出港报告').findOne(600) !== null;
}
// 报告列表页（页面标题「船舶进出港报告」）
function listPage() { return textContains('船舶进出港报告').findOne(400) !== null; }
// 不管停在哪一页（我的/设置/报告页/申请单…），先退回首页
function goHome() {
  for (var i = 0; i < 5; i++) {
    if (onHome()) { note('✅ 当前在首页'); return true; }
    var ht = homeTabBtn();
    if (ht) {
      var hb = ht.bounds();
      note('↩ 不在首页 → 点底部 tab @' + hb.centerX() + ',' + hb.centerY());
      if (!ht.click()) click(hb.centerX(), hb.centerY());
      sleep(2500);
      if (onHome()) { note('✅ 已切回首页'); return true; }
      continue;                            // 点了底部 tab 还不行，再来一轮，绝不按返回键（首页按返回会退出 APP）
    }
    note('↩ 子页面没有底部 tab → 点左上角返回箭头退一层');
    tapTopBack(); sleep(1800);
    if (onHome()) { note('✅ 已退回首页'); return true; }
  }
  note('⚠ 5 次尝试都没回到首页，当前页: ' + grabPage(25).slice(0, 200));
  return pageHas('进出港报告');
}

// ================= 到达判断（各业务表单的特征字段，短超时快查） =================
function arriveIn() {           // 进港表单
  return textContains('上一港口').findOne(350) || textContains('上一航次').findOne(350) ||
         textContains('预抵时间').findOne(350);
}
function arriveOut() {          // 出港表单
  return textContains('预离时间').findOne(350) || textContains('下一港口').findOne(350) ||
         textContains('始发港').findOne(350) || textContains('预离港口').findOne(350);
}
function arriveChange() {       // 报告变更页
  return textContains('变更原因').findOne(350) || textContains('允许变更的报告').findOne(350);
}
function waitOutForm(maxMs) {
  var t = 0;
  while (t < maxMs) {
    if (broken()) return false;
    if (arriveOut()) return true;
    sleep(600); t += 1300;
  }
  return false;
}

// ================= 报告列表页：点「进港报告/出港报告/报告变更」行（自动跳过标题栏） =================
function clickReportRow(kw, arrive, maxMs) {
  for (var round = 0; round < 3; round++) {
    var cands = clickable(true).text(kw).find();
    if (cands.size() === 0) cands = clickable(true).textContains(kw).find();
    if (cands.size() === 0) cands = text(kw).find();
    if (cands.size() === 0) cands = textContains(kw).find();
    note('第' + (round + 1) + '轮：找到 ' + cands.size() + ' 个「' + kw + '」元素');
    for (var i = 0; i < cands.size(); i++) {
      var el = cands.get(i);
      var b = el.bounds();
      // 跳过页面顶部标题栏（有别的候选时），点了没用只会白等
      if (cands.size() > 1 && b.centerY() < device.height * 0.12) {
        note('  跳过第' + (i + 1) + '个 @' + b.centerX() + ',' + b.centerY() + '（是标题栏）');
        continue;
      }
      note('  点第' + (i + 1) + '个 @' + b.centerX() + ',' + b.centerY());
      if (!el.click()) click(b.centerX(), b.centerY());
      var wt = 0, got = false;
      while (wt < maxMs) { if (arrive()) { got = true; break; } sleep(500); wt += 500; }
      if (got) { note('✅ 已进入表单'); return true; }
      if (broken()) return false;
    }
    killError(); sleep(800);
    if (!listPage()) return false;   // 页面已经不是列表页，交给外层处理
  }
  return false;
}

// ================= 统一导航：回首页 → 点「进出港报告」→ 点对应行 → 等表单 =================
// kind: '进港报告' | '出港报告' | '报告变更'；arrive: 到达判断函数
function gotoReportForm(kind, arrive, name) {
  for (var attempt = 1; attempt <= 3; attempt++) {
    note('— 第' + attempt + '次进入' + name + ' —');
    app.launch(PKG);
    // 探测式等待：首页/列表页/表单一出现就动手，最多 9 秒兜底
    var booted = 0, ready = false, other = 0;
    while (booted < 9000) {
      if (onHome() || listPage() || arrive()) { ready = true; break; }
      // ★要求3：已在 APP 里但停在别的页面（上次操作没退出）→ 不干等，早点回去处理
      if (booted >= 4000 && textMatches(/[\s\S]+/).findOne(300)) {
        other++;
        if (other >= 3) { note('↩ 已在 APP 内但不在首页/列表页 → 先退回首页'); break; }
      }
      sleep(700); booted += 700;
    }
    note('APP 启动就绪，探测等待 ' + Math.round(booted / 1000) + ' 秒' + (ready ? '' : '（超时兜底）'));
    if (arrive()) { note('✅ 已在' + name); return true; }
    // 快速通道1：已在报告列表页 → 直接点对应行
    if (listPage()) {
      note('已停在报告列表页 → 直接点「' + kind + '」');
      if (clickReportRow(kind, arrive, 4000)) return true;
      note('列表页点不进去 → 回首页重新走一遍');
    }
    // 快速通道2：已在首页 → 立刻点「进出港报告」入口
    var entry = null;
    if (onHome()) {
      var cx1 = text('取消').findOne(500);
      if (cx1) { cx1.click(); sleep(1200); note('🔙 已取消残留弹窗'); }
      entry = clickable(true).textContains('进出港报告').findOne(1500) ||
              textContains('进出港报告').findOne(800);
      if (entry) {
        var eb;
        try { eb = entry.bounds(); } catch (e) { eb = null; }
        if (!eb) { note('⚠ 入口控件 bounds 失效，重进下一轮'); back(); sleep(1200); continue; }
        note('点「进出港报告」入口 @' + eb.centerX() + ',' + eb.centerY());
        if (!entry.click()) click(eb.centerX(), eb.centerY());
        sleep(4000);
        killError();
        if (arrive()) { note('✅ 已进入' + name); return true; }
        if (listPage() && clickReportRow(kind, arrive, 4000)) return true;
      }
    }
    // 弹着报错框 → 清一次缓存自救
    if (broken()) {
      note('⚠ 船舶信息查询失败 → 自动清缓存自救');
      killError(); selfHeal(); sleep(2000);
      if (attempt >= 3) { note('⚠ 清缓存也没救回来，先停下'); break; }
      continue;
    }
    // 慢速兜底：停在其他页（我的/设置/上次没退出的页面）→ 强制回首页再进（v4.4 改用 forceHome）
    forceHome();
    entry = null; var waited = 0;
    while (waited < 10000 && !entry) {
      entry = clickable(true).textContains('进出港报告').findOne(400) ||
              textContains('进出港报告').findOne(400);
      if (!entry) { sleep(400); waited += 400; }
    }
    if (!entry) { note('⚠ 没等到「进出港报告」入口，当前页: ' + grabPage(25).slice(0, 250)); continue; }
    var eb2;
    try { eb2 = entry.bounds(); } catch (e) { eb2 = null; }
    if (!eb2) { note('⚠ 入口控件 bounds 失效，重进下一轮'); back(); sleep(1200); continue; }
    note('点「进出港报告」入口 @' + eb2.centerX() + ',' + eb2.centerY());
    if (!entry.click()) click(eb2.centerX(), eb2.centerY());
    sleep(4000);
    killError();
    if (arrive()) { note('✅ 已进入' + name); return true; }
    if (listPage() && clickReportRow(kind, arrive, 4000)) return true;
    if (broken()) { killError(); selfHeal(); sleep(2000); if (attempt >= 3) break; continue; }
  }
  note('❌ 连着 3 次都进不去' + name + '，APP 现在不正常。建议：手动打开海事通等 1~2 分钟，或换个网络再运行。当前页: ' + grabPage(20).slice(0, 200));
  return false;
}

// 等表单真正加载完（关键字段齐全且连续两轮稳定），期间自动清掉挡路的弹窗
function formReadyKeys(maxMs, keys) {
  var t = 0, streak = 0, tried = 0;
  while (t < maxMs) {
    var ok = true;
    for (var i = 0; i < keys.length; i++) {
      if (!textContains(keys[i]).findOne(400)) { ok = false; break; }
    }
    if (ok) { streak++; if (streak >= 2) return true; }
    else {
      streak = 0;
      if (t >= 3000 && tried < 2) {
        tried++;
        note('⏳ 表单还没出来（第' + tried + '次清障），当前抓到: ' + grabPage(25).slice(0, 100));
        if (!closeTimePopup()) { back(); sleep(1500); note('↩ 已按返回键关弹窗'); }
      }
    }
    sleep(1200); t += 1500;
  }
  note('⚠ 等了 ' + Math.round(t / 1000) + ' 秒表单仍未出现');
  return false;
}

// ================= 表单填写：公共函数 =================
// 吃水/高度：读前三个输入框，与目标不符就改（draft = ['前吃水','后吃水','高度']）
function sameNum(a, b) {
  var na = parseFloat(a), nb = parseFloat(b);
  return !isNaN(na) && !isNaN(nb) && Math.abs(na - nb) < 0.0001;
}
function setDraft(draft) {
  var ets = className('EditText').find();
  var list = [];
  for (var i = 0; i < ets.size(); i++) list.push(ets.get(i));
  list.sort(function (a, b) { return a.bounds().top - b.bounds().top; });
  note('输入框现有值: ' + list.slice(0, 4).map(function (e) { return '[' + e.text() + ']'; }).join(' '));
  var changed = [];
  for (var k = 0; k < 3 && k < list.length; k++) {
    if (!sameNum(String(list[k].text()), draft[k])) {
      list[k].setText(draft[k]); changed.push('第' + (k + 1) + '框→' + draft[k]); sleep(600);
    }
  }
  if (changed.length) note('✅ 已更新吃水/高度: ' + changed.join(', '));
  else note('✅ 吃水/高度已正确');
}
// ★v4.8 出港专用：填前吃水、后吃水，水面以上最大高度按「18 - 后吃水」自动计算
function setOutDraft(front, back) {
  var height = (18 - parseFloat(back)).toFixed(2).replace(/\.00$/, '');
  note('出港吃水/高度：前吃水=' + front + '，后吃水=' + back + '，水面以上最大高度=18-' + back + '=' + height);
  setDraft([front, back, height]);
}
// 泊位（进港）：点开浮层 → 搜索 → 点选
function pickBerth(kw) {
  var row = clickable(true).textContains('预抵泊位').findOne(3000) ||
            textContains('预抵泊位').findOne(3000);
  if (!row) { note('❌ 找不到[预抵泊位]'); return false; }
  row.click(); sleep(2500);
  var box = className('EditText').findOne(4000);
  if (box) { box.setText(kw); sleep(2500); }
  var item = textContains(kw).find();
  var target = null;
  for (var i = 0; i < item.size(); i++) {
    if (item.get(i).className() !== 'android.widget.EditText') { target = item.get(i); break; }
  }
  if (!target) { note('❌ 没搜到「' + kw + '」'); back(); sleep(1200); return false; }
  target.click(); sleep(2500);
  note('✅ 泊位已选（' + kw + '）');
  return true;
}
// 下一港口（出港）：浮层搜索选择
function pickNextPort(p) {
  var row = findLoose('下一港口', 4000);
  if (!row) { note('❌ 找不到[下一港口]，页面: ' + grabPage(25).slice(0, 250)); return false; }
  var rb = row.bounds();
  if (!row.click()) click(rb.right - 25, rb.centerY());
  sleep(2500);
  var box = className('EditText').findOne(4000);
  if (box) { box.setText(p); sleep(2500); }
  var exact = text(p).find();
  var target = null;
  for (var i = 0; i < exact.size(); i++) {
    if (exact.get(i).className() !== 'android.widget.EditText') { target = exact.get(i); break; }
  }
  if (!target) {
    var fuzzy = textContains(p).find();
    var bl = 9999;
    for (var j = 0; j < fuzzy.size(); j++) {
      var e = fuzzy.get(j), tx = String(e.text());
      if (e.className() !== 'android.widget.EditText' && tx.length < bl) { bl = tx.length; target = e; }
    }
  }
  if (!target) { note('❌ 没搜到「' + p + '」: ' + grabPage(40).slice(0, 300)); back(); sleep(1200); return false; }
  target.click(); sleep(2500);
  note('✅ 下一港口 → ' + p);
  return true;
}
// 方向检查：上一港口/预抵港口必须已自动带出，且与本次航线一致
function checkDir(from, to) {
  var r1 = textContains('上一港口').findOne(2500);
  var r2 = textContains('预抵港口').findOne(2500);
  if (!r1 || !r2) { note('❌ 上一港口/预抵港口没显示，APP 系统有问题，不能申报，已停止'); return false; }
  var t1 = String(r1.text()), t2 = String(r2.text());
  note('当前方向: ' + t1 + ' / ' + t2);
  if (t1.indexOf(from) > -1 && t2.indexOf(to) > -1) return true;
  note('❌ 方向与所选航线不符！本次是 ' + (t2.indexOf('舟山') > -1 ? '去程(→{{卸货港}})' : '返程(→{{装货港}})') +
       '，请重跑并选对航线，已停止');
  return false;
}
// 开航前自查 → 勾「是」（几何定位：标签下方最近一行、最左边的控件）
function checkSelf() {
  var lab = textContains('开航前自查').findOne(2000) || textContains('开航前').findOne(1500);
  if (!lab) { note('⚠ 页面没有[开航前自查]字段'); return false; }
  var lb = lab.bounds();
  note('自查标签 @' + lb.centerX() + ',' + lb.centerY() + ' 尺寸' + (lb.right - lb.left) + 'x' + (lb.bottom - lb.top));

  var cand = [];
  var rb = className('android.widget.RadioButton').find();
  for (var i = 0; i < rb.size(); i++) { var e = rb.get(i); cand.push({ el: e, b: e.bounds(), k: 'R' }); }
  var cb = className('android.widget.CheckBox').find();
  for (var i = 0; i < cb.size(); i++) { var e2 = cb.get(i); cand.push({ el: e2, b: e2.bounds(), k: 'C' }); }
  var cl = clickable(true).find();
  for (var i = 0; i < cl.size(); i++) {
    var e3 = cl.get(i), b3 = e3.bounds(), w3 = b3.right - b3.left, h3 = b3.bottom - b3.top;
    if (w3 > 0 && h3 > 0 && w3 < 420 && h3 < 220) cand.push({ el: e3, b: b3, k: 'K' });
  }
  var zone = [];
  for (var i = 0; i < cand.length; i++) {
    var b = cand[i].b;
    if (b.top < lb.top - 40 || b.top > lb.bottom + 260) continue;
    if (b.left < lb.right && b.right > lb.left && b.top < lb.bottom && b.bottom > lb.top) continue;
    zone.push(cand[i]);
  }
  note('候选 ' + cand.length + ' 个，落在自查区 ' + zone.length + ' 个');
  var tx, ty, hit = null;
  if (zone.length) {
    zone.sort(function (a, b) { return a.b.centerY() - b.b.centerY(); });
    var top = zone[0].b.centerY(), line = [];
    for (var i = 0; i < zone.length; i++) if (Math.abs(zone[i].b.centerY() - top) < 35) line.push(zone[i]);
    line.sort(function (a, b) { return a.b.centerX() - b.b.centerX(); });
    hit = line[0]; tx = hit.b.centerX(); ty = hit.b.centerY();
    note('最近一行 y=' + Math.round(top) + ' 共 ' + line.length + ' 个，最左 @' + tx + ',' + ty);
  } else {
    tx = Math.round(device.width * 0.28); ty = lb.bottom + 60;
    note('自查区内无控件，按几何兜底 @' + tx + ',' + ty);
  }
  if (hit && hit.k !== 'K') { if (!hit.el.click()) click(tx, ty); } else click(tx, ty);
  sleep(1200);
  var rbs = className('android.widget.RadioButton').find();
  var chk = [];
  for (var m = 0; m < rbs.size(); m++) {
    var bb = rbs.get(m).bounds();
    if (bb.top > lb.top - 40 && bb.top < lb.bottom + 260) chk.push(JSON.stringify(String(rbs.get(m).text())) + '=' + rbs.get(m).checked());
  }
  note('自查区单选状态: ' + (chk.join(' ') || '(无原生单选，以完成页显示为准)'));
  return true;
}

// ---- 时间滚轮：三种算法（各航线实测定死的，别互相混用） ----
// ① 5 分钟取整版（{{装货港}}进港 / {{装货港}}出港 / 报告变更）
function pickTime5(mins, label) {
  var stepMs = 5 * 60 * 1000;
  var d = new Date(Math.ceil((Date.now() + mins * 60 * 1000) / stepMs) * stepMs);
  var now = new Date();
  var nowStr = ('0' + now.getHours()).slice(-2) + ':' + ('0' + now.getMinutes()).slice(-2);
  var want = { y: String(d.getFullYear()), mo: ('0' + (d.getMonth() + 1)).slice(-2),
               d: ('0' + d.getDate()).slice(-2), h: ('0' + d.getHours()).slice(-2),
               mi: ('0' + d.getMinutes()).slice(-2) };
  note('现在 ' + nowStr + '，+' + mins + '分 → 目标' + label + ': ' + want.y + '-' + want.mo + '-' + want.d +
       ' ' + want.h + ':' + want.mi);
  var row = clickable(true).textContains(label).findOne(3000) || textContains(label).findOne(3000);
  if (!row) { note('❌ 找不到[' + label + ']'); return false; }
  var rb = row.bounds();
  if (!row.click()) click(rb.centerX(), rb.centerY());
  sleep(2500);
  var cols = [['年', want.y], ['月', want.mo], ['日', want.d], ['时', want.h], ['分', want.mi]];
  var failed = [];
  for (var c = 0; c < cols.length; c++) {
    var head = text(cols[c][0]).findOne(2000);
    var colCx = head ? head.bounds().centerX() : -1;
    var cands = text(cols[c][1]).find();
    if (cands.size() === 0) cands = text(String(parseInt(cols[c][1], 10))).find();   // "00"找不到就试"0"
    var best = null, bd = 99999;
    for (var i = 0; i < cands.size(); i++) {
      var dist = Math.abs(cands.get(i).bounds().centerX() - colCx);
      if (dist < bd) { bd = dist; best = cands.get(i); }
    }
    if (best && bd < 150) { best.click(); sleep(900); }
    else failed.push(cols[c][0] + '=' + cols[c][1]);
  }
  if (failed.length) { note('⚠ 时间未能自动点: ' + failed.join(',') + '，请手选后切回'); return false; }
  var okBtn = text('确认').findOne(2000) || text('确定').findOne(1500);
  if (okBtn) { okBtn.click(); sleep(1500); }
  note('✅ ' + label + '已自动填');
  return true;
}
// ② 15 分钟对齐版（{{卸货港}}出港）
function pickTime15(mins) {
  mins = mins || 110;
  var row = clickable(true).textContains('预离时间').findOne(3000) ||
            textContains('预离时间').findOne(3000);
  if (!row) { note('❌ 找不到[预离时间]'); return false; }
  var d = new Date(Date.now() + mins * 60 * 1000);
  var mi = Math.ceil(d.getMinutes() / 15) * 15;   // 分钟对齐15分钟档
  if (mi >= 60) { d.setHours(d.getHours() + 1); mi = 0; }
  d.setMinutes(mi, 0, 0);
  var want = { y: String(d.getFullYear()), mo: ('0' + (d.getMonth() + 1)).slice(-2),
               d: ('0' + d.getDate()).slice(-2), h: ('0' + d.getHours()).slice(-2),
               mi: ('0' + mi).slice(-2) };
  note('预离目标(' + mins + '分钟): ' + want.y + '-' + want.mo + '-' + want.d + ' ' + want.h + ':' + want.mi);
  row.click(); sleep(2500);
  var cols = [['年', want.y], ['月', want.mo], ['日', want.d], ['时', want.h], ['分', want.mi]];
  var failed = [];
  for (var c = 0; c < cols.length; c++) {
    var head = text(cols[c][0]).findOne(2000);
    var colCx = head ? head.bounds().centerX() : -1;
    var cands = text(cols[c][1]).find();
    var best = null, bd = 99999;
    for (var i = 0; i < cands.size(); i++) {
      var dist = Math.abs(cands.get(i).bounds().centerX() - colCx);
      if (dist < bd) { bd = dist; best = cands.get(i); }
    }
    if (best && bd < 150) { best.click(); sleep(900); }
    else failed.push(cols[c][0] + '=' + cols[c][1]);
  }
  if (failed.length) { note('⚠ 时间未能自动点: ' + failed.join(',') + '，请手选后切回'); return false; }
  var okBtn = text('确认').findOne(2000) || text('确定').findOne(1500);
  if (okBtn) { okBtn.click(); sleep(1500); }
  note('✅ 预离时间已自动填');
  return true;
}
// ③ 整点版（{{卸货港}}进港：+12 小时，分钟取 00；小改动量直接用分钟数）
function pickTimeHour(mins) {
  mins = mins || 720;
  var row = clickable(true).textContains('预抵时间').findOne(3000) ||
            textContains('预抵时间').findOne(3000);
  if (!row) { note('❌ 找不到[预抵时间]'); return false; }
  var d = new Date(Date.now() + mins * 60 * 1000);
  var mi = (mins < 60) ? mins : 0;          // 整小时档分钟取00，小档直接用
  var want = { y: String(d.getFullYear()), mo: ('0' + (d.getMonth() + 1)).slice(-2),
               d: ('0' + d.getDate()).slice(-2), h: ('0' + d.getHours()).slice(-2),
               mi: ('0' + mi).slice(-2) };
  note('目标时间: ' + want.y + '-' + want.mo + '-' + want.d + ' ' + want.h + ':' + want.mi);
  row.click(); sleep(2500);
  var cols = [['年', want.y], ['月', want.mo], ['日', want.d], ['时', want.h], ['分', want.mi]];
  var failed = [];
  for (var c = 0; c < cols.length; c++) {
    var head = text(cols[c][0]).findOne(2000);
    var colCx = head ? head.bounds().centerX() : -1;
    var cands = text(cols[c][1]).find();
    var best = null, bd = 99999;
    for (var i = 0; i < cands.size(); i++) {
      var dist = Math.abs(cands.get(i).bounds().centerX() - colCx);
      if (dist < bd) { bd = dist; best = cands.get(i); }
    }
    if (best && bd < 150) { best.click(); sleep(900); }
    else failed.push(cols[c][0] + '=' + cols[c][1]);
  }
  if (failed.length) { note('⚠ 时间未能自动点: ' + failed.join(',') + '，请手选后按返回'); return false; }
  var okBtn = text('确认').findOne(2000) || text('确定').findOne(1500);
  if (okBtn) { okBtn.click(); sleep(1500); }
  note('✅ 时间已自动填');
  return true;
}

// ---- 货物页：两种模式 ----
// 保留模式（{{卸货港}}进港）：确认 APP 带出的货物记录还在
function checkCargo() {
  var tab = clickable(true).textContains('货物').findOne(3000) || textContains('货物').findOne(3000);
  if (!tab) { note('❌ 找不到货物标签'); return false; }
  tab.click(); sleep(2500);
  var page = grabPage(50).slice(0, 900);
  if (page.indexOf('岩、砂、土') > -1) note('✅ 货物记录已带出，保留');
  else note('⚠ 货物页未见「岩、砂、土」: ' + page);
  var backTab = clickable(true).text('申请单').findOne(2000) || text('申请单').findOne(2000);
  if (backTab) { backTab.click(); sleep(1500); note('✅ 已切回申请单页'); }
  else { back(); sleep(1500); }
  return true;
}
// 清空模式（{{装货港}}进港·空船）：删除货物记录
function clearCargo() {
  var tab = clickable(true).textContains('货物').findOne(3000) || textContains('货物').findOne(3000);
  if (!tab) { note('❌ 找不到货物标签'); return false; }
  tab.click(); sleep(2500);
  var page = grabPage(50).slice(0, 600);
  if (page.indexOf('删除') > -1) {
    var del = clickable(true).text('删除').findOne(2000) || text('删除').findOne(2000);
    if (del) {
      del.click(); sleep(1500);
      var ok = text('确认').findOne(2000) || text('确定').findOne(1500);
      if (ok) { ok.click(); sleep(1500); }
      note('✅ 已删除货物记录（空船）');
    } else note('⚠ 有删除按钮但没点到');
  } else if (page.indexOf('暂无') > -1 || page.indexOf('货物信息') === -1) {
    note('✅ 货物页本来就空');
  } else {
    note('⚠ 货物页状态不明，请手动确认删除。页面: ' + page);
  }
  var backTab = clickable(true).text('申请单').findOne(2000) || text('申请单').findOne(2000);
  if (backTab) { backTab.click(); sleep(1500); note('✅ 已切回申请单页'); }
  else { back(); sleep(1500); }
  return true;
}

// ================= {{装货港}}出港专用：新增货物记录 + 填载货量 + 危险品选「否」 =================
function rowChecked(lab) {
  try {
    var lb = lab.bounds();
    var cbs = className('android.widget.CheckBox').find();
    for (var i = 0; i < cbs.size(); i++) {
      var b = cbs.get(i).bounds();
      if (Math.abs(b.centerY() - lb.centerY()) < 45 && b.centerX() < lb.centerX()) return cbs.get(i).checked();
    }
  } catch (e) { }
  return null;
}
function sheetOpen() {
  return textContains('选择货物').findOne(400) !== null || textContains('清空选中').findOne(300) !== null;
}
function openCargoPopup() {
  var w = device.width, h = device.height;
  var plus = null;
  var cl = clickable(true).find();
  for (var i = 0; i < cl.size(); i++) {
    var b = cl.get(i).bounds();
    var tx = String(cl.get(i).text() || '').trim();
    var wd = b.right - b.left, ht = b.bottom - b.top;
    if (b.centerX() > w * 0.7 && b.centerY() > h * 0.6 && b.centerY() < h * 0.93 &&
        (tx === '' || tx.indexOf('+') > -1) && Math.abs(wd - ht) < 40 && wd > 60 && wd < 240) {
      plus = cl.get(i); break;
    }
  }
  if (plus) {
    var pb = plus.bounds();
    note('点「+」@' + pb.centerX() + ',' + pb.centerY());
    if (!plus.click()) click(pb.centerX(), pb.centerY());
  } else {
    var px = Math.round(w * 0.88), py = Math.round(h * 0.79);
    note('「+」没抓到，按坐标点 @' + px + ',' + py);
    click(px, py);
  }
  var t = 0, seen = false;
  while (t < 12000) {
    if (sheetOpen()) seen = true;
    if (seen && (textContains('岩').findOne(400) || textContains('非金属').findOne(300))) {
      note('✅ 浮层已打开且列表已加载（' + Math.round(t / 1000) + ' 秒）');
      return true;
    }
    sleep(1000); t += 1000;
  }
  if (seen) { note('⚠ 浮层开了，但 12 秒内列表没加载出来'); return true; }
  note('⚠ 没弹出浮层，当前: ' + grabPage(30).slice(0, 250));
  return false;
}
function expandParent() {
  var par = textContains('非金属').findOne(1500) || textContains('矿产品').findOne(900);
  if (!par) { note('⚠ 浮层里没有「非金属」父节点'); return false; }
  var pb = par.bounds();
  note('父节点「' + String(par.text()) + '」@' + pb.centerX() + ',' + pb.centerY() +
       ' 尺寸' + (pb.right - pb.left) + 'x' + (pb.bottom - pb.top));
  var pts = [[pb.left - 48, pb.centerY()], [pb.left - 20, pb.centerY()], [pb.left + 14, pb.centerY()]];
  for (var i = 0; i < pts.length; i++) {
    note('点＋号 @' + pts[i][0] + ',' + pts[i][1]);
    click(pts[i][0], pts[i][1]); sleep(1600);
    if (textContains('岩、砂、土').findOne(600) || textContains('激粉').findOne(300)) {
      note('✅ 父节点已展开，出现「岩、砂、土…」'); return true;
    }
  }
  note('⚠ 三次点击都没展开，请看页面: ' + grabPage(30).slice(0, 250));
  return false;
}
function findCargoRow() {
  var keys = ['岩、砂、土', '岩砂土', '激粉'];
  var w = device.width, h = device.height;
  for (var round = 0; round < 6; round++) {
    var row = null;
    for (var k = 0; k < keys.length && !row; k++) {
      var arr = textContains(keys[k]).find();
      for (var i = 0; i < arr.size(); i++) {
        var bb = arr.get(i).bounds();
        if (bb.centerY() < h - 15 && (bb.right - bb.left) > 40) { row = arr.get(i); break; }
      }
    }
    if (!row) {
      if (round < 2) expandParent(); else sleep(1300);
      continue;
    }
    var b = row.bounds();
    if (b.centerY() > h * 0.90) {
      note('货种行在屏幕下缘 y=' + b.centerY() + '，上滑列表');
      swipe(Math.round(w * 0.5), Math.round(h * 0.80), Math.round(w * 0.5), Math.round(h * 0.56), 500);
      sleep(1500); continue;
    }
    if (b.centerY() < h * 0.30) {
      note('货种行太靠上 y=' + b.centerY() + '，下滑列表');
      swipe(Math.round(w * 0.5), Math.round(h * 0.56), Math.round(w * 0.5), Math.round(h * 0.80), 500);
      sleep(1500); continue;
    }
    return row;
  }
  return null;
}
function submitPopup() {
  var w = device.width, h = device.height;
  var ok = text('确定提交').findOne(2000) || textContains('确定提交').findOne(1200);
  var bx, by;
  if (ok) {
    var ob = ok.bounds(); bx = ob.centerX(); by = ob.centerY();
    note('「确定提交」@' + bx + ',' + by);
  } else {
    bx = Math.round(w * 0.80); by = Math.round(h * 0.367);
    note('「确定提交」文字没抓到，按上次成功坐标比例点 @' + bx + ',' + by);
  }
  for (var i = 0; i < 3; i++) {
    click(bx, by); sleep(2000);
    if (!sheetOpen()) { note('抽屉已关闭（第' + (i + 1) + '次点击生效）'); return true; }
    note('第' + (i + 1) + '次点后抽屉还在，再点一次');
  }
  note('⚠ 三次点击抽屉都没关');
  return false;
}
function ensureCargoAdded() {
  var plans = [-75, -88, -105, -60];
  for (var i = 0; i < plans.length; i++) {
    if (sheetOpen()) submitPopup();
    if (!openCargoPopup()) return false;
    if (!textContains('岩、砂、土').findOne(500)) expandParent();
    var row = findCargoRow();
    if (!row) { note('⚠ 浮层里没找到货种行'); return false; }
    var rb = row.bounds();
    var tx = rb.left + plans[i], ty = rb.centerY();
    if (tx < 5) tx = 60;
    note('第' + (i + 1) + '次：点方框 @' + tx + ',' + ty + '（行 x ' + rb.left + '~' + rb.right + ' y=' + rb.centerY() + '）');
    click(tx, ty); sleep(1200);
    var st = rowChecked(row);
    note('勾选状态回读: ' + (st === null ? 'webview 读不到，以提交后列表为准' : st));
    if (st === false) { note('⚠ 没勾上，换偏移再试'); continue; }
    submitPopup();
    sleep(1200);
    if (!sheetOpen() && (pageHas('岩、砂、土') || pageHas('岩砂土'))) {
      note('✅ 第' + (i + 1) + '次成功（抽屉已关，列表已出现货种）');
      return true;
    }
    note('⚠ 第' + (i + 1) + '次未落库（抽屉关=' + (!sheetOpen()) + '），换位置再试');
  }
  note('❌ 四种方案都没勾上，请把上面日志发我');
  return false;
}
// 载货量填写：点框 → setText → 收键盘 → 重抓回读 → 不对就重试
function fillTons() {
  var h = device.height;
  var head = textContains('货物信息').findOne(1200);
  var hy = head ? head.bounds().centerY() : h * 0.30;
  var eds = className('EditText').find();
  var targets = [];
  for (var i = 0; i < eds.size(); i++) {
    var b = eds.get(i).bounds();
    if (b.centerY() <= hy + 40) continue;
    targets.push({ x: b.centerX(), y: b.centerY(), cur: String(eds.get(i).text() || '') });
  }
  note('货物页待填输入框 ' + targets.length + ' 个: ' +
       targets.map(function (t, n) { return '框' + (n + 1) + '@' + t.x + ',' + t.y + '="' + t.cur + '"'; }).join(' / '));
  function freshAt(x, y) {
    var arr = className('EditText').find();
    var best = null, bd = 99999;
    for (var i = 0; i < arr.size(); i++) {
      var b = arr.get(i).bounds();
      var d = Math.abs(b.centerX() - x) + Math.abs(b.centerY() - y);
      if (d < bd) { bd = d; best = arr.get(i); }
    }
    return (best && bd < 150) ? best : null;
  }
  var confirmed = 0;
  for (var n = 0; n < targets.length; n++) {
    var tg = targets[n];
    if (tg.cur.indexOf(CARGO_TONS) >= 0) { confirmed++; note('框' + (n + 1) + ' 已是 ' + CARGO_TONS + '，跳过'); continue; }
    var done = false;
    for (var tryNo = 1; tryNo <= 3 && !done; tryNo++) {
      click(tg.x, tg.y); sleep(700);
      var et = freshAt(tg.x, tg.y);
      if (!et) { note('框' + (n + 1) + ' 第' + tryNo + '次没抓到输入框'); sleep(800); continue; }
      et.setText(CARGO_TONS); sleep(800);
      back(); sleep(900);
      var back2 = freshAt(tg.x, tg.y);
      var val = back2 ? String(back2.text() || '') : '';
      note('框' + (n + 1) + ' 第' + tryNo + '次填入 → 回读 [' + val + ']');
      if (val.indexOf(CARGO_TONS) >= 0) done = true;
    }
    if (done) confirmed++;
    else note('❌ 框' + (n + 1) + ' 三次都没回读到 ' + CARGO_TONS + '，完成页会是 0，请手动补填！');
  }
  if (confirmed === targets.length && targets.length > 0) {
    note('✅ 载货量已确认填入 ' + confirmed + '/' + targets.length + ' 个框（全部回读通过）');
  } else {
    note('⚠ 载货量回读确认 ' + confirmed + '/' + targets.length + ' 个，未确认的框请到完成页核对！');
  }
  checkDangerous();
  return confirmed > 0;
}
// ★v4.1 修复：危险品选「否」（控件文本带图标前缀 " 否" 也能定位）
function checkDangerous() {
  var dan = textContains('危险品').findOne(2500);
  if (!dan && pageHas('货物信息')) {
    note('危险品没抓到但还在货物页 → 收一次键盘再找');
    back(); sleep(900);
    dan = textContains('危险品').findOne(2500);
  }
  if (!dan) { note('⚠ 页面没有「危险品」字段（不按返回，避免退出表单）'); return false; }
  var w = device.width, h = device.height;
  for (var s = 0; s < 4; s++) {
    var db0 = dan.bounds();
    if (db0.top > 60 && db0.bottom < h * 0.92) break;
    note('危险品不在可视区 y=' + db0.centerY() + ' → 上滑一屏');
    swipe(Math.round(w * 0.5), Math.round(h * 0.75), Math.round(w * 0.5), Math.round(h * 0.42), 500);
    sleep(1300);
    dan = textContains('危险品').findOne(2000);
    if (!dan) { note('⚠ 上滑后找不到「危险品」了'); return false; }
  }
  var db = dan.bounds();
  note('危险品标签 @' + db.centerX() + ',' + db.centerY() + '（已确保在可视区）');

  // ★旧版 /^否$/ 严格全匹配抓不到带图标的「 否」→ 改宽松收集
  function norm(e) { return String(e.text() || '').replace(/[\s\u200b]/g, ''); }
  function collect(kw) {
    var arr = textContains(kw).find(), out = [], seen = {};
    for (var i = 0; i < arr.size(); i++) {
      var e = arr.get(i), tx = norm(e);
      if (tx.length > 3) continue;                       // 排除「是否单次出港」等长文本
      var b = e.bounds();
      var key = Math.round(b.centerX()) + '_' + Math.round(b.centerY());
      if (seen[key]) continue;
      seen[key] = true;
      out.push({ e: e, b: b, tx: tx });
    }
    return out;
  }
  var noList = collect('否'), yesList = collect('是');
  note('危险品候选：否 ' + noList.length + ' 个 / 是 ' + yesList.length + ' 个');

  // ① 原生 RadioButton 优先
  var rbs = className('android.widget.RadioButton').find();
  var noR = null, noT = null, bestD = 99999;
  for (var m = 0; m < rbs.size(); m++) {
    var rb4 = rbs.get(m), rb4b = rb4.bounds(), t4 = norm(rb4);
    if (rb4b.top < db.top - 70 || rb4b.top > db.bottom + 220) continue;
    if (t4.indexOf('否') < 0 || t4.length > 3) continue;
    var d4 = Math.abs(rb4b.centerY() - db.centerY());
    if (d4 < bestD) { bestD = d4; noR = rb4; noT = rb4b; }
  }
  if (noR) {
    note('危险品「否」是原生单选 @' + noT.centerX() + ',' + noT.centerY() + ' 当前选中=' + noR.checked());
    var steps = ['本体', '左45', '左25', '右30'];
    for (var k = 0; k < steps.length; k++) {
      if (noR.checked()) { note('✅ 危险品已选「否」（状态回读确认）'); return true; }
      if (steps[k] === '本体') {
        if (!noR.click()) click(noT.centerX(), noT.centerY());
        note('点单选按钮本身 @' + noT.centerX() + ',' + noT.centerY());
      } else {
        var dx = steps[k] === '左45' ? -45 : steps[k] === '左25' ? -25 : 30;
        click(noT.centerX() + dx, noT.centerY());
        note('点' + steps[k] + ' @' + (noT.centerX() + dx) + ',' + noT.centerY());
      }
      sleep(1100);
      rbs = className('android.widget.RadioButton').find();
      noR = null;
      for (var m2 = 0; m2 < rbs.size(); m2++) {
        var b2 = rbs.get(m2).bounds();
        if (Math.abs(b2.centerY() - noT.centerY()) < 40 && norm(rbs.get(m2)).indexOf('否') >= 0) noR = rbs.get(m2);
      }
      if (!noR) break;
    }
    if (noR && noR.checked()) { note('✅ 危险品已选「否」（状态回读确认）'); return true; }
    note('⚠ 原生单选点了多次仍未确认选中，交给完成页核对');
    return true;
  }

  // ② 兜底：webview 自定义控件 → 与「是」成对、且离危险品标签最近的「否」
  var best = null, bd = 99999;
  for (var i = 0; i < noList.length; i++) {
    var nb = noList[i].b;
    if (nb.centerY() < db.top - 70 || nb.centerY() > db.bottom + 220) continue;
    var pair = false;
    for (var j = 0; j < yesList.length; j++) {
      if (Math.abs(yesList[j].b.centerY() - nb.centerY()) < 45) { pair = true; break; }
    }
    var d = Math.abs(nb.centerY() - db.centerY()) + (pair ? 0 : 150);
    if (d < bd) { bd = d; best = noList[i]; }
  }
  if (!best) {
    for (var i = 0; i < noList.length; i++) {
      var d2 = Math.abs(noList[i].b.centerY() - db.centerY());
      if (d2 < bd) { bd = d2; best = noList[i]; }
    }
  }
  if (!best) { note('⚠ 危险品行附近没找到「否」，页面: ' + grabPage(25).slice(0, 200)); return false; }
  var nb3 = best.b;
  note('危险品「否」@' + nb3.centerX() + ',' + nb3.centerY() + '（宽松匹配，文本=' + best.tx + '）');
  click(nb3.centerX(), nb3.centerY()); sleep(900);
  click(nb3.left - 30, nb3.centerY()); sleep(900);
  note('✅ 危险品已点「否」（webview 无原生状态可读，提交前请肉眼核对）');
  return true;
}
function fillCargo() {
  var tab = findLoose('货物', 4000);
  if (!tab) { note('❌ 找不到货物标签'); return false; }
  var tb = tab.bounds();
  if (!tab.click()) click(tb.centerX(), tb.centerY());
  sleep(2500);
  note('货物页: ' + grabPage(60).slice(0, 500));
  if (pageHas('岩、砂、土') || pageHas('岩砂土')) {
    note('✅ 货种已带出（不用新增）');
  } else {
    note('货物记录为空 → 新增一条');
    ensureCargoAdded();
    if (sheetOpen()) submitPopup();
  }
  note('货物区现状: ' + grabPage(40).slice(0, 300));
  fillTons();
  if (pageHas('报告变更') && pageHas('报告撤销')) {
    note('❌ 已离开申请单（退回了首页），请手动进「出港报告」后重跑');
    return false;
  }
  var backTab = findLoose('申请单', 2500);
  if (backTab) { backTab.click(); sleep(1500); note('✅ 已切回申请单页'); }
  else note('⚠ 没找到「申请单」标签，请手动切回');
  return true;
}

// ================= 完成页（停在提交前；只有{{装货港}}出港做 0 吨/危险品体检） =================
function goFinish(checkTons) {
  var tab = findLoose('完成', 5000);
  if (!tab) { note('❌ 没找到「完成」，请在手机上手动点一下「完成」再点「提交」'); return false; }
  var b = tab.bounds();
  if (!tab.click()) click(b.centerX(), b.centerY());
  sleep(2500);
  var ok = false;
  for (var i = 0; i < 8; i++) { if (pageHas('提交')) { ok = true; break; } sleep(1000); }
  if (!ok) { click(b.centerX(), b.centerY()); sleep(2500); }
  note('== 完成页内容 == ' + grabPage(40).slice(0, 500));
  if (checkTons) {
    var sum = grabPage(40).replace(/\s/g, '');
    var bad = false;
    if (sum.indexOf('实载货量|0吨') >= 0 || sum.indexOf('本港装货|0吨') >= 0) {
      note('❌❌ 完成页显示载货量 0 吨！不要提交，请回到货物页手动补填 ' + CARGO_TONS + ' 后再核对提交');
      bad = true;
    }
    // ★旧版只查 '危险品是'（页面是分开控件，永远命中不了）→ 放宽 + 明确提示人工核对
    if (sum.indexOf('危险品是') >= 0 || sum.indexOf('危险品|是') >= 0) {
      note('❌❌ 完成页危险品疑似=是！不要提交，请回到货物页手动改回「否」');
      bad = true;
    }
    if (!bad) note('✅ 完成页体检通过：载货量非 0。危险品脚本已尝试选「否」，提交前请再肉眼核对这个字段');
  }
  note('✅ 已到完成页，请核对后点「提交」');
  return true;
}

// ================= 报告变更专用 =================
function pickReason() {
  var reasonOpen = textContains('货物或旅客增减').findOne(700) !== null;
  if (!reasonOpen) {
    var rc = textContains('变更原因').findOne(4000);
    if (!rc) { note('⚠ 页面上没有[变更原因]字段'); return false; }
    var rb = rc.bounds();
    if (!rc.click()) click(rb.centerX(), rb.centerY());
    sleep(1800);
  }
  var opt = textContains('延迟或提早').findOne(3500);
  if (!opt) { note('⚠ 浮层里没看到「延迟或提早」这个选项'); return false; }
  var ob = opt.bounds();
  if (!opt.click()) click(ob.centerX(), ob.centerY());
  sleep(1800);
  if (textContains('货物或旅客增减').findOne(700)) { note('⚠ 选项点完浮层还在，再点一次'); click(ob.centerX(), ob.centerY()); sleep(1500); }
  note('✅ 变更原因：延迟或提早进/出港(变更)');
  return true;
}
function tapAt(x, y) {
  try { press(x, y, 120); } catch (e) { click(x, y); }
  sleep(300);
}
function tapChangeBtn() {
  var btn = text('变更报告').findOne(800) || textContains('变更报告').findOne(800);
  if (btn) {
    var bb = btn.bounds();
    tapAt(bb.centerX(), bb.centerY());
    note('点文字「变更报告」@' + bb.centerX() + ',' + bb.centerY());
    sleep(3500);
    if (pageHas('前吃水')) { note('✅ 已进变更表单'); return true; }
  }
  var rc = textContains('变更原因').findOne(2000);
  if (rc) {
    var rb = rc.bounds();
    var offs = [90, 150, 45];
    for (var i = 0; i < offs.length; i++) {
      var cx = Math.round(device.width * 0.75), cy = rb.bottom + offs[i];
      tapAt(cx, cy);
      note('试右侧按钮 @' + cx + ',' + cy);
      sleep(3500);
      if (pageHas('前吃水')) { note('✅ 已进变更表单'); return true; }
    }
  }
  var cl = clickable(true).find();
  var cands = [];
  for (var i = 0; i < cl.size(); i++) {
    var e = cl.get(i), b = e.bounds();
    if (String(e.text() || '').trim()) continue;
    if (b.right - b.left < 80 || b.bottom - b.top < 30) continue;
    if (b.centerY() < device.height * 0.45) continue;
    cands.push({ e: e, b: b });
  }
  cands.sort(function (a, b) { return b.b.centerX() - a.b.centerX(); });
  for (var i = 0; i < cands.length && i < 3; i++) {
    var cx2 = cands[i].b.centerX(), cy2 = cands[i].b.centerY();
    try { cands[i].e.click(); } catch (e) { }
    tapAt(cx2, cy2);
    note('试无字元素 @' + cx2 + ',' + cy2);
    sleep(3500);
    if (pageHas('前吃水')) { note('✅ 已进变更表单'); return true; }
  }
  return false;
}
function waitChangeForm(maxMs) {
  var t = 0, streak = 0;
  while (t < maxMs) {
    if (broken()) { note('⚠ 变更表单加载时查询失败'); return false; }
    if (textContains('完成').findOne(350) &&
        (textContains('预抵时间').findOne(300) || textContains('预离时间').findOne(300)) &&
        textContains('前吃水').findOne(300)) {
      streak++; if (streak >= 2) return true;
    } else streak = 0;
    sleep(1200); t += 1200;
  }
  return false;
}
function changeOnce() {
  if (!gotoReportForm('报告变更', arriveChange, '报告变更页')) return false;
  note('页面内容: ' + grabPage(40).slice(0, 400));
  pickReason();
  note('选原因后: ' + grabPage(30).slice(0, 300));
  if (!tapChangeBtn()) note('⚠ 「变更报告」按钮可能没点动，继续等表单');
  if (!waitChangeForm(12000)) {
    note('❌ 没进到变更表单，当前: ' + grabPage(30).slice(0, 250));
    return false;
  }
  var label = textContains('预抵时间').findOne(500) ? '预抵时间' : '预离时间';
  note('✅ 已进变更表单（改 ' + label + '），字段: ' + grabPage(40).slice(0, 400));
  if (broken()) { note('⚠ 表单页报了查询失败'); return false; }
  pickTime5(15, label);
  if (broken()) { note('⚠ 改时间时报了查询失败'); return false; }
  try {
    var idx = dialogs.select(label + '已按默认（当前+15分钟）填好，要改吗？',
                             ['不改（就用默认：15分钟）', '改成30分钟']);
    if (idx === 1) { pickTime5(30, label); toast('已改为：30分钟'); }
  } catch (e) { toast('弹窗不可用，保持默认'); }
  if (broken()) { note('⚠ 改时间后报了查询失败'); return false; }
  return goFinish(false);
}
function runChange() {
  var ok = false;
  note('==== 报告变更 ' + new Date().toLocaleTimeString() + ' ====');
  for (var round = 1; round <= 2 && !ok; round++) {
    if (round > 1) note('—— 第 2 轮 ——');
    ok = changeOnce();
    if (!ok) {
      if (broken()) {
        note('⚠ 第' + round + '轮没走通（查询失败）→ 清缓存后重来');
        killError(); selfHeal(); sleep(2500);
      } else {
        note('⚠ 第' + round + '轮没走通（不是查询失败），' + (round < 2 ? '直接再试一次' : ''));
      }
    }
  }
  if (!ok) note('❌ 两轮都没走通，请手动打开海事通处理后重跑。当前: ' + grabPage(25).slice(0, 200));
}

// ================= 四条航线 =================
// ① {{装货港}}进港（{{卸货港}}→宁波·空船）：海河 | 吃水自动带出 | 删货物 | 预抵+3.5h
function runInDx() {
  note('==== {{装货港}}进港（{{卸货港}}→宁波·空船） ' + new Date().toLocaleTimeString() + ' ====');
  if (!gotoReportForm('进港报告', arriveIn, '进港表单')) return;
  note('✅ 已到进港申请单页');
  if (!formReadyKeys(18000, ['前吃水', '完成', '预抵港口'])) {
    note('⚠ 表单没出来，重新导航一次');
    gotoReportForm('进港报告', arriveIn, '进港表单');
    formReadyKeys(12000, ['前吃水', '完成', '预抵港口']);
  }
  if (!arriveIn()) { note('❌ 还是没进到进港表单，请手动点进「进港报告」后重跑。当前抓到: ' + grabPage(30).slice(0, 200)); return; }
  if (!checkDir('舟山', '宁波')) return;
  pickBerth('海河');
  if (pageHas('{{装货港}}')) note('✅ 机构: {{装货港}}海事处');
  else note('⚠ 未见{{装货港}}海事处（机构是自动带出的，若没有则不能申报）');
  // ★v4.8：前吃水/后吃水/水面以上最大高度由 APP 自动带出，不再填写
  note('✅ 吃水/高度由 APP 自动带出，不填写');
  pickTime5(210, '预抵时间');
  try {
    var idx = dialogs.select('预抵时间已按默认（当前+3.5小时）填好，要改吗？',
                             ['不改（就用默认：当前+3.5小时）', '改成15分钟', '改成4.5小时']);
    if (idx === 1) { pickTime5(15, '预抵时间'); toast('已改为：15分钟'); }
    if (idx === 2) { pickTime5(270, '预抵时间'); toast('已改为：4.5小时'); }
  } catch (e) { toast('弹窗不可用，保持默认'); }
  clearCargo();
  goFinish(false);
}
// ② {{卸货港}}进港（宁波→{{卸货港}}·重载）：围垦区 | 吃水自动带出 | 保留货物 | 预抵+12h
function runInZhoushan() {
  note('==== {{卸货港}}进港（宁波→{{卸货港}}·重载） ' + new Date().toLocaleTimeString() + ' ====');
  if (!gotoReportForm('进港报告', arriveIn, '进港表单')) return;
  note('✅ 已到进港申请单页');
  if (!formReadyKeys(18000, ['前吃水', '完成', '预抵港口'])) {
    note('⚠ 表单没出来，重新导航一次');
    gotoReportForm('进港报告', arriveIn, '进港表单');
    formReadyKeys(12000, ['前吃水', '完成', '预抵港口']);
  }
  if (!arriveIn()) { note('❌ 还是没进到进港表单，请手动点进「进港报告」后重跑。当前抓到: ' + grabPage(30).slice(0, 200)); return; }
  if (!checkDir('宁波', '舟山')) return;
  pickBerth('围垦区');
  if (pageHas('{{卸货港}}海事处')) note('✅ 机构: {{卸货港}}海事处');
  else note('⚠ 未见{{卸货港}}海事处');
  // ★v4.8：前吃水/后吃水/水面以上最大高度由 APP 自动带出，不再填写
  note('✅ 吃水/高度由 APP 自动带出，不填写');
  pickTimeHour(720);
  try {
    var idx = dialogs.select('预抵时间已按默认（当前+12小时）填好，要改吗？',
                             ['不改（就用默认+12小时）', '改成15分钟', '改成30分钟']);
    if (idx === 1) { pickTimeHour(15); toast('已改为：15分钟'); }
    if (idx === 2) { pickTimeHour(30); toast('已改为：30分钟'); }
  } catch (e) { toast('弹窗不可用，保持默认'); }
  checkCargo();
  goFinish(false);
}
// ③ {{装货港}}出港（宁波→舟山·重载{{载货量}}吨）：舟山 | 3.58/4.10/13.90 | 岩砂土{{载货量}}吨 | 危险品否 | 预离+2h
function runOutDx() {
  note('==== {{装货港}}出港（宁波→舟山·重载{{载货量}}吨） ' + new Date().toLocaleTimeString() + ' ====');
  if (!gotoReportForm('出港报告', arriveOut, '出港表单')) return;
  note('✅ 已到出港申请单页');
  if (!formReadyKeys(18000, ['开航前自查', '下一港口', '前吃水', '完成'])) {
    note('⚠ 表单没出来，重新导航一次');
    gotoReportForm('出港报告', arriveOut, '出港表单');
    formReadyKeys(12000, ['开航前自查', '下一港口', '前吃水', '完成']);
  }
  if (!arriveOut()) { note('❌ 还是没进到出港表单，请手动点进「出港报告」后重跑。当前抓到: ' + grabPage(30).slice(0, 200)); return; }
  note('页面字段: ' + grabPage(50).slice(0, 600));
  pickTime5(120, '预离时间');
  sleep(1200);
  setOutDraft('3.58', '4.10');     // ★v4.8：高度 = 18 - 4.10 = 13.90
  checkSelf();
  try {
    var idx = dialogs.select('预离时间已按默认（当前+2小时）填好，要改吗？',
                             ['不改（就用默认：2小时）', '改成23小时', '改成15分钟', '改成4小时']);
    if (idx === 1) { pickTime5(1380, '预离时间'); toast('已改为：23小时'); }
    if (idx === 2) { pickTime5(15, '预离时间'); toast('已改为：15分钟'); }
    if (idx === 3) { pickTime5(240, '预离时间'); toast('已改为：4小时'); }
  } catch (e) { toast('弹窗不可用，保持默认'); }
  pickNextPort('舟山');
  fillCargo();
  goFinish(true);
}
// ④ {{卸货港}}出港（{{卸货港}}→宁波·空船）：宁波 | 0.4/2.5/15.50（高度=18-2.5） | 预离+1h50m
function runOutZhoushan() {
  note('==== {{卸货港}}出港（{{卸货港}}→宁波·空船） ' + new Date().toLocaleTimeString() + ' ====');
  if (!gotoReportForm('出港报告', arriveOut, '出港表单')) return;
  note('✅ 已到出港申请单页');
  if (!formReadyKeys(18000, ['开航前自查', '下一港口', '前吃水', '完成'])) {
    note('⚠ 表单没出来，重新导航一次');
    gotoReportForm('出港报告', arriveOut, '出港表单');
    formReadyKeys(12000, ['开航前自查', '下一港口', '前吃水', '完成']);
  }
  if (!arriveOut()) { note('❌ 还是没进到出港表单，请手动点进「出港报告」后重跑。当前抓到: ' + grabPage(30).slice(0, 200)); return; }
  note('页面字段: ' + grabPage(50).slice(0, 600));
  pickTime15(110);
  sleep(1200);
  setOutDraft('0.4', '2.5');       // ★v4.9：高度 = 18 - 2.5 = 15.50
  checkSelf();
  try {
    var idx = dialogs.select('预离时间已按默认（当前+1小时50分）填好，要改吗？',
                             ['不改（就用默认1小时50分）', '改成15分钟', '改成3小时', '改成4小时']);
    if (idx === 1) { pickTime15(15); toast('已改为：15分钟'); }
    if (idx === 2) { pickTime15(180); toast('已改为：3小时'); }
    if (idx === 3) { pickTime15(240); toast('已改为：4小时'); }
  } catch (e) { toast('弹窗不可用，保持默认'); }
  pickNextPort('宁波');
  goFinish(false);
}

// ================= 总控入口：两级弹窗选业务 =================
var done = false;
var action = null;
try {
  var c1 = dialogs.select('海事通报告助手 — 请选业务', ['进港报告', '出港报告', '报告变更']);
  if (c1 === 0) {
    var c2 = dialogs.select('进港报告 — 请选航线',
                            ['{{装货港}}进港（{{卸货港}}→宁波·空船）', '{{卸货港}}进港（宁波→{{卸货港}}·重载）']);
    if (c2 === 0) { action = runInDx; done = true; }
    else if (c2 === 1) { action = runInZhoushan; done = true; }
    else toast('已取消');
  } else if (c1 === 1) {
    var c3 = dialogs.select('出港报告 — 请选航线',
                            ['{{装货港}}出港（宁波→舟山·重载{{载货量}}吨）', '{{卸货港}}出港（{{卸货港}}→宁波·空船）']);
    if (c3 === 0) { action = runOutDx; done = true; }
    else if (c3 === 1) { action = runOutZhoushan; done = true; }
    else toast('已取消');
  } else if (c1 === 2) {
    action = runChange; done = true;
  } else {
    toast('已取消，未做任何操作');
  }
} catch (e) {
  if (String(e) !== 'STOP') note('❌ 异常: ' + e + ' 页面: ' + grabPage(30).slice(0, 300));
}
if (done) {
  // ★v4.1：每次运行前先清一次缓存（独立于 selfHeal 自救次数）
  clearCacheBeforeRun();
  try { action(); } catch (e) { if (String(e) !== 'STOP') note('❌ 业务执行异常: ' + e); }
  setClip(logLines.join('\n'));
  toast('脚本结束。已到完成页的话，核对无误后点「提交」；有问题把剪贴板日志发我');
}
