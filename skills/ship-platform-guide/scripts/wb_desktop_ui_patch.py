#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""幂等保证 WorkBuddy Linux 桌面版：
1) 侧边栏「最近」合并显示网页版云端任务（DesktopCloudTaskEntry=true，走环境预设 product.<env>.json 压过远端 false）；
2) 电脑端 noVNC 画面铺满无两侧黑边（wbFitFullBleed 按实际渲染尺寸校验重铺 + 鼠标坐标校正），index.html 跳转透传 sharecode；
3) 手机浏览器打开公网链接自动进入极简手机模式：无任何自定义工具条/面板，画面保持桌面原样；
   默认显示左侧历史任务列表可点进任务，点任务后自动转到对话输入区（center 610 输入框左侧），
   单指拖动平移、双指捏合缩放、轻点等于单击；点桌面输入框时拉起手机键盘，直接按手机输入法打字进桌面输入框（经剪贴板基64桥走 CDP insertText），回车即发送。
"""
import json, re, os, re

CLI_DIR = '/opt/WorkBuddy/resources/app.asar.unpacked/cli'
WEBROOT = '/opt/loomy-workbench/webroot'
OVERRIDE_JSON = '/opt/loomy-workbench/product-override.json'

def ensure_product_flags():
    if os.path.isdir(CLI_DIR):
        for name in ('product.internal.json', 'product.external.json', 'product.cloudhosted.json', 'product.selfhosted.json', 'product.ioa.json'):
            p = os.path.join(CLI_DIR, name)
            d = {}
            if os.path.exists(p):
                try:
                    d = json.load(open(p, encoding='utf-8'))
                except Exception:
                    continue
            pf = d.setdefault('productFeatures', {})
            if pf.get('DesktopCloudTaskEntry') is True:
                continue
            pf['DesktopCloudTaskEntry'] = True
            tmp = p + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump(d, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, p)
    os.makedirs(os.path.dirname(OVERRIDE_JSON), exist_ok=True)
    if not os.path.exists(OVERRIDE_JSON):
        with open(OVERRIDE_JSON, 'w', encoding='utf-8') as fh:
            json.dump({'productFeatures': {'DesktopCloudTaskEntry': True}}, fh)


CUSTOM_CSS = r'''<style id="wb-desktop-custom-style">
html, body { margin: 0 !important; padding: 0 !important; overflow: hidden !important; width: 100%; height: 100%; overscroll-behavior: none; background: #000; }
#noVNC_container { width: 100vw !important; height: 100vh !important; overflow: hidden !important; border-radius: 0 !important; background: #000 !important; }
#noVNC_screen, body { background: #000 !important; border-radius: 0 !important; }
#noVNC_control_bar_anchor, #noVNC_status_bar, #noVNC_status { display: none !important; }
#wb-direct-input { position: fixed; left: 0; bottom: 0; width: 1px; height: 1px; opacity: 0.01; font-size: 16px; line-height: 1; border: 0; padding: 0; margin: 0; z-index: -1; background: transparent; color: transparent; caret-color: transparent; resize: none; pointer-events: none; }
</style>'''

CUSTOM_HTML = ''

DESKTOP_SCRIPT = r'''import UI from './app/ui.js';
window.UI = UI;

(function(){
  var WB_BUILD = '20261225m11';
  var qs = new URLSearchParams(location.search);
  var qp = qs.get('mobile');
  function isMobileAuto(){
    var ua = navigator.userAgent || '';
    var touchMac = /Macintosh/.test(ua) && navigator.maxTouchPoints > 1;
    var uaMob = /Android|iPhone|iPad|iPod|Mobile|HarmonyOS|MIUI|Redmi|HUAWEI|OPPO|vivo/i.test(ua) || touchMac;
    var vw0 = window.innerWidth || document.documentElement.clientWidth || 0;
    var vh0 = window.innerHeight || document.documentElement.clientHeight || 0;
    var narrow = Math.min(vw0, vh0) < 560 || vw0 < 760;
    if (qp === '1' || qp === 'true') return true;
    if (qp === '0' || qp === 'false') return false;
    return uaMob || narrow;
  }
  var mobileOn = isMobileAuto();
  var m = { s: 1, tx: 0, ty: 0, inited: false, chatMode: false, touched: false, pinchZoomed: false };

  function el(id){ return document.getElementById(id); }
  function vv(){ return window.visualViewport || null; }
  function vw(){ return (vv() && vv().width) || window.innerWidth || 390; }
  function vh(){ return (vv() && vv().height) || window.innerHeight || 844; }
  function clamp(n, a, b){ return Math.max(a, Math.min(b, n)); }
  function fbSize(){
    var rfb = UI.rfb, d = rfb && rfb._display, cv = d && d._target;
    return { w: (d && d._fbWidth) || (cv && cv.width) || 1280, h: (d && d._fbHeight) || (cv && cv.height) || 640 };
  }
  function autoScale(){ return clamp(vh() / fbSize().h, 0.72, 1.25); }
  function chatScale(){ return autoScale(); }

  function applyMobileCanvas(){
    if (!mobileOn) return;
    var rfb = UI.rfb, d = rfb && rfb._display, cv = d && d._target;
    if (!cv) return;
    var scr = rfb._screen || el('noVNC_container');
    var sr = scr ? scr.getBoundingClientRect() : { left: 0, top: 0 };
    var fb = fbSize();
    cv.style.position = 'absolute';
    cv.style.left = (m.tx - sr.left) + 'px';
    cv.style.top = (m.ty - sr.top) + 'px';
    cv.style.width = (fb.w * m.s) + 'px';
    cv.style.height = (fb.h * m.s) + 'px';
  }
  function clampPan(){
    var fb = fbSize(), W = vw(), H = vh();
    var cw = fb.w * m.s, ch = fb.h * m.s;
    var minL = W - cw - 30, maxL = 30;
    if (minL > maxL) { var midX = (W - cw) / 2; m.tx = clamp(m.tx, midX - 140, midX + 140); }
    else m.tx = clamp(m.tx, minL, maxL);
    var minT = H - ch - 20, maxT = 20;
    if (minT > maxT) { var midY = (H - ch) / 2; m.ty = clamp(m.ty, midY - 120, midY + 120); }
    else m.ty = clamp(m.ty, minT, maxT);
  }

  // 电脑端原铺满模式（非手机模式保持不变）
  function wbFitFullBleed(){
    try {
      if (mobileOn) { applyMobileCanvas(); return; }
      var rfb = UI.rfb;
      if (!rfb || !rfb._display || !rfb._display._target) return;
      var scr = rfb._screen || document.getElementById('noVNC_container');
      if (!scr) return;
      scr.style.overflow = 'hidden';
      scr.style.width = '100vw';
      scr.style.height = '100vh';
      if (rfb.scaleViewport) rfb.scaleViewport = false;
      if (rfb.clipViewport) rfb.clipViewport = false;
      if (rfb.dragViewport) rfb.dragViewport = false;
      var d = rfb._display;
      if (d._scale !== 1) d._rescale(1);
      var cv = d._target;
      var box = scr.getBoundingClientRect();
      var w = Math.max(1, Math.round(box.width));
      var h = Math.max(1, Math.round(box.height));
      cv.style.position = 'absolute';
      cv.style.left = '0px';
      cv.style.top = '0px';
      if (cv.style.width !== (w + 'px') || cv.style.height !== (h + 'px')) {
        cv.style.width = w + 'px';
        cv.style.height = h + 'px';
      }
      hookAbs(cv);
    } catch(e) {}
  }
  window.wbFitFullBleed = wbFitFullBleed;

  function hookAbs(cv){
    if (cv._wbAbsHooked) return;
    cv._wbAbsHooked = true;
    cv.style.touchAction = 'none';
    var d = UI.rfb._display;
    d.absX = function(x){ var r = cv.getBoundingClientRect(); return clamp(Math.round(x * this._fbWidth / (r.width || 1) + (this._viewportLoc ? this._viewportLoc.x : 0)), 0, this._fbWidth - 1); };
    d.absY = function(y){ var r = cv.getBoundingClientRect(); return clamp(Math.round(y * this._fbHeight / (r.height || 1) + (this._viewportLoc ? this._viewportLoc.y : 0)), 0, this._fbHeight - 1); };
  }

  function showSidebarView(){
    if (!mobileOn) return;
    var fb = fbSize();
    m.s = autoScale();
    m.chatMode = false;
    m.pinchZoomed = false;
    m.tx = 0;
    m.ty = (vh() - fb.h * m.s) / 2;
    clampPan();
    applyMobileCanvas();
  }
  function showChatView(){
    if (!mobileOn) return;
    var fb = fbSize();
    m.s = chatScale();
    m.chatMode = true;
    m.pinchZoomed = false;
    m.tx = 14 - 405 * m.s;
    m.ty = (vh() - fb.h * m.s) / 2;
    clampPan();
    applyMobileCanvas();
  }
  function fitInputAboveKeyboard(){
    if (!mobileOn) return;
    var s = m.s, H = vh(), full = window.innerHeight || H;
    if (H >= full - 80) {
      // 手机键盘未弹出：画面回正居中，不留大块黑边
      m.ty = (H - fbSize().h * s) / 2;
      clampPan(); applyMobileCanvas(); return;
    }
    var wantY = Math.min(H - 60, H * 0.55);
    m.ty = wantY - 512 * s;
    clampPan();
    applyMobileCanvas();
  }

  function remoteClickAt(lx, ly, btnMask){
    var rfb = UI.rfb;
    if (!rfb) return;
    try {
      rfb.dragViewport = false;
      rfb._handleMouseMove(lx, ly);
      rfb._handleMouseButton(lx, ly, true, btnMask || 1);
      setTimeout(function(){ try { rfb._handleMouseButton(lx, ly, false, btnMask || 1); } catch(e){} }, 40);
    } catch(e) {}
  }

  // ===== 手机直打通道：隐藏 textarea 承接手机输入法 → 纯 ASCII 基64口令 → 桌面 CDP 插入 =====
  var ta = null, q = [], pumping = false, composing = false, lastVal = '';
  function toB64(str){
    var bytes = new TextEncoder().encode(str), bin = '';
    for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin);
  }
  function sendToken(tok){
    try { if (UI.rfb && UI.rfb.clipboardPasteFrom) UI.rfb.clipboardPasteFrom(tok); } catch(e) {}
  }
  function pump(){
    if (pumping) return;
    if (!q.length) return;
    pumping = true;
    var it = q.shift();
    if (it.k === 'text') sendToken('WB_TYPE_B64:' + toB64(it.v));
    else if (it.k === 'enter') sendToken('WB_KEY:ENTER');
    else if (it.k === 'bs') sendToken('WB_BS:' + it.n);
    setTimeout(function(){ pumping = false; pump(); }, 230);
  }
  function queueText(str){
    if (!str) return;
    var last = q[q.length - 1];
    if (last && last.k === 'text') last.v += str;
    else q.push({ k: 'text', v: str });
    pump();
  }
  function queueBs(n){
    if (n <= 0) return;
    var last = q[q.length - 1];
    if (last && last.k === 'bs') last.n = Math.min(50, last.n + n);
    else q.push({ k: 'bs', n: Math.min(50, n) });
    pump();
  }
  function queueEnter(){ q.push({ k: 'enter' }); pump(); }

  function ensureTa(){
    if (ta) return ta;
    ta = document.createElement('textarea');
    ta.id = 'wb-direct-input';
    ta.setAttribute('autocomplete', 'off');
    ta.setAttribute('autocorrect', 'off');
    ta.setAttribute('autocapitalize', 'none');
    ta.setAttribute('spellcheck', 'false');
    ta.setAttribute('rows', '1');
    document.body.appendChild(ta);
    ta.addEventListener('compositionstart', function(){ composing = true; });
    ta.addEventListener('compositionend', function(){
      composing = false;
      var v = ta.value;
      ta.value = ''; lastVal = '';
      if (v) queueText(v);
    });
    ta.addEventListener('input', function(){
      if (composing) return;
      var v = ta.value;
      if (v.length > lastVal.length) {
        var delta = v.slice(lastVal.length);
        ta.value = ''; lastVal = '';
        if (delta) queueText(delta);
      } else if (v.length < lastVal.length) {
        var cut = lastVal.length - v.length;
        ta.value = ''; lastVal = '';
        queueBs(cut);
      }
    });
    ta.addEventListener('keydown', function(e){
      if (e.key === 'Enter' || e.keyCode === 13) { e.preventDefault(); queueEnter(); return; }
      if ((e.key === 'Backspace' || e.keyCode === 8) && ta.value === '') { e.preventDefault(); queueBs(1); return; }
    });
    return ta;
  }
  function openKeyboard(){
    ensureTa();
    try { ta.focus({ preventScroll: true }); } catch(e){ try { ta.focus(); } catch(_){} }
    setTimeout(function(){ if (mobileOn && document.activeElement === ta) fitInputAboveKeyboard(); }, 260);
    setTimeout(function(){ if (mobileOn && document.activeElement === ta) fitInputAboveKeyboard(); }, 600);
  }
  function closeKeyboard(){
    if (ta && document.activeElement === ta) { try { ta.blur(); } catch(e){} }
  }

  // ===== 触控：单指拖动平移 · 轻点单击 · 长按右键 · 双指捏合缩放 =====
  var touches = {}, tOrder = [];
  var g = { active: false, sx: 0, sy: 0, tx0: 0, ty0: 0, t0: 0, moved: false, lpTimer: null, lpFired: false, pinch: false, d0: 1, s0: 1, ox: 0, oy: 0, dx: 0, dy: 0 };
  function tPos(e){ var out = []; for (var i = 0; i < e.touches.length; i++) out.push({ id: e.touches[i].identifier, x: e.touches[i].clientX, y: e.touches[i].clientY }); return out; }
  function clearLP(){ if (g.lpTimer) { clearTimeout(g.lpTimer); g.lpTimer = null; } }
  function startPinch(list){
    var a = list[0], b = list[1];
    g.pinch = true; g.moved = true; clearLP();
    g.d0 = Math.max(10, Math.hypot(b.x - a.x, b.y - a.y));
    g.s0 = m.s;
    g.ox = (a.x + b.x) / 2 - m.tx; g.oy = (a.y + b.y) / 2 - m.ty;
  }
  function onCanvasTarget(t){ return !ta || t !== ta; }

  document.addEventListener('touchstart', function(e){
    if (!mobileOn || !onCanvasTarget(e.target)) return;
    e.preventDefault(); e.stopPropagation();
    m.touched = true;
    var list = tPos(e);
    list.forEach(function(p){ touches[p.id] = p; if (tOrder.indexOf(p.id) < 0) tOrder.push(p.id); });
    if (list.length === 1 && !g.pinch) {
      clearLP();
      g.active = true; g.moved = false; g.lpFired = false;
      g.sx = list[0].x; g.sy = list[0].y; g.tx0 = m.tx; g.ty0 = m.ty; g.t0 = Date.now(); g.dx = 0; g.dy = 0;
      var lx0 = g.sx, ly0 = g.sy;
      g.lpTimer = setTimeout(function(){
        if (g.active && !g.moved && !g.pinch) {
          var cv = UI.rfb && UI.rfb._display && UI.rfb._display._target;
          if (cv) { var r = cv.getBoundingClientRect(); g.lpFired = true; g.moved = true; remoteClickAt(lx0 - r.left, ly0 - r.top, 4); try { if (navigator.vibrate) navigator.vibrate(35); } catch(_){} }
        }
      }, 620);
    } else if (list.length >= 2) {
      startPinch(list.slice(0, 2));
    }
  }, { capture: true, passive: false });

  document.addEventListener('touchmove', function(e){
    if (!mobileOn || !onCanvasTarget(e.target)) return;
    e.preventDefault(); e.stopPropagation();
    var list = tPos(e);
    list.forEach(function(p){ touches[p.id] = p; });
    if (g.pinch && list.length >= 2) {
      var a = list[0], b = list[1];
      var d = Math.max(10, Math.hypot(b.x - a.x, b.y - a.y));
      var mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      var ns = clamp(g.s0 * d / g.d0, 0.25, 3.0);
      m.s = ns;
      m.pinchZoomed = true;
      m.tx = mx - g.ox * (ns / g.s0);
      m.ty = my - g.oy * (ns / g.s0);
      clampPan(); applyMobileCanvas();
    } else if (g.active && list.length >= 1) {
      var dx = list[0].x - g.sx, dy = list[0].y - g.sy;
      g.dx = dx; g.dy = dy;
      if (Math.hypot(dx, dy) > 10) { g.moved = true; clearLP(); }
      if (g.moved) { m.tx = g.tx0 + dx; m.ty = g.ty0 + dy; clampPan(); applyMobileCanvas(); }
    }
  }, { capture: true, passive: false });

  function endTouch(e){
    if (!mobileOn || !onCanvasTarget(e.target)) return;
    e.preventDefault(); e.stopPropagation();
    var changed = [];
    for (var i = 0; i < e.changedTouches.length; i++) changed.push(e.changedTouches[i].identifier);
    changed.forEach(function(id){ delete touches[id]; var k = tOrder.indexOf(id); if (k >= 0) tOrder.splice(k, 1); });
    var rem = tOrder.map(function(id){ return touches[id]; }).filter(Boolean);
    if (rem.length < 2) g.pinch = false;
    if (rem.length === 1) {
      g.sx = rem[0].x; g.sy = rem[0].y; g.tx0 = m.tx; g.ty0 = m.ty; g.moved = true; g.active = true;
      return;
    }
    clearLP();
    if (!g.moved && !g.lpFired && (Date.now() - g.t0) < 420) {
      var cv = UI.rfb && UI.rfb._display && UI.rfb._display._target;
      if (cv) {
        var r = cv.getBoundingClientRect();
        var fb = fbSize();
        var cx = g.sx, cy = g.sy;
        var lx = cx - r.left, ly = cy - r.top;
        var rx = lx * fb.w / (r.width || 1), ry = ly * fb.h / (r.height || 1);
        if (m.s < 0.62) {
          m.s = autoScale();
          m.tx = vw() / 2 - rx * m.s;
          m.ty = vh() / 2 - ry * m.s;
          clampPan(); applyMobileCanvas();
        } else {
          remoteClickAt(lx, ly, 1);
          if (rx < 288 && ry > 70 && ry < 585) {
            // 点侧边栏（历史任务/新建任务）：等桌面切换会话后自动转到对话输入区
            setTimeout(function(){ if (mobileOn) { closeKeyboard(); showChatView(); } }, 1100);
          } else if (rx >= 385 && rx <= 1155 && ry >= 470 && ry <= 552) {
            // 点桌面输入框：拉起手机键盘，直接打字进入桌面输入框
            openKeyboard();
          } else {
            closeKeyboard();
          }
        }
      }
    } else if (g.moved && !g.pinch && !g.lpFired && !m.pinchZoomed && (Date.now() - g.t0) < 900) {
      var sdx = g.dx || 0, sdy = g.dy || 0;
      if (Math.abs(sdx) > 55 && Math.abs(sdx) > Math.abs(sdy) * 1.4) {
        if (sdx > 0) showSidebarView(); else showChatView();
      }
    }
    g.active = false;
  }
  document.addEventListener('touchend', endTouch, { capture: true, passive: false });
  document.addEventListener('touchcancel', endTouch, { capture: true, passive: false });

  // ===== 剪贴板互通：本地 Ctrl+V / 菜单粘贴 → WB_TYPE_B64 直接 CDP 插入桌面光标；桌面复制 → 回写浏览器剪贴板 =====
  var lastPasteTs = 0;
  function queuePasteText(t){
    if (!t) return;
    var s = String(t).replace(/\r\n/g, '\n').replace(/\r/g, '\n');
    for (var i = 0; i < s.length; i += 3000) q.push({ k: 'text', v: s.slice(i, i + 3000) });
    pump();
  }
  function fallbackRemoteCtrlV(){
    try {
      if (UI.rfb && UI.rfb.sendKey) {
        UI.rfb.sendKey(0xffe3, 'ControlLeft', true);
        UI.rfb.sendKey(0x76, 'KeyV', undefined);
        UI.rfb.sendKey(0xffe3, 'ControlLeft', false);
      }
    } catch(_){}
  }
  window.addEventListener('paste', function(e){
    var t = '';
    try { t = (e.clipboardData && (e.clipboardData.getData('text/plain') || e.clipboardData.getData('text'))) || ''; } catch(_){}
    if (!t) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    lastPasteTs = Date.now();
    queuePasteText(t);
    window.__wbLastPaste = { len: t.length, at: lastPasteTs, mode: 'paste-event' };
  }, true);
  window.addEventListener('keydown', function(e){
    if (mobileOn) return;
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey) return;
    if (e.code !== 'KeyV' && e.key !== 'v' && e.key !== 'V') return;
    // 只拦 noVNC 的 canvas 键盘转发，不 preventDefault，让浏览器照常发出原生 paste 事件（免权限弹窗）
    e.stopImmediatePropagation();
    e.stopPropagation();
    var t0 = lastPasteTs;
    setTimeout(function(){
      if (lastPasteTs !== t0 || Date.now() - lastPasteTs < 300) return;
      try {
        if (navigator.clipboard && navigator.clipboard.readText) {
          navigator.clipboard.readText().then(function(t){
            if (t) {
              lastPasteTs = Date.now();
              queuePasteText(t);
              window.__wbLastPaste = { len: t.length, at: lastPasteTs, mode: 'readText' };
            } else fallbackRemoteCtrlV();
          }).catch(function(){ fallbackRemoteCtrlV(); });
        } else fallbackRemoteCtrlV();
      } catch(_){ fallbackRemoteCtrlV(); }
    }, 180);
  }, true);

  var clipHooked = false;
  function hookClipboard(){
    if (clipHooked || !window.UI || !UI.rfb) return;
    clipHooked = true;
    try {
      UI.rfb.addEventListener('clipboard', function(e){
        var t = (e.detail && e.detail.text) || '';
        window.__wbLastRemoteClip = t;
        if (t && navigator.clipboard && navigator.clipboard.writeText) {
          try { navigator.clipboard.writeText(t).catch(function(){}); } catch(_){}
        }
      });
    } catch(_){}
  }
  hookClipboard();
  setInterval(hookClipboard, 1000);
  window.wbClip = { queuePaste: queuePasteText, state: function(){ return { hooked: clipHooked, last: window.__wbLastPaste || null, lastRemoteClip: window.__wbLastRemoteClip || null }; } };

  window.wbMobile = {
    build: WB_BUILD,
    isOn: function(){ return mobileOn; },
    state: function(){ return { on: mobileOn, s: m.s, tx: m.tx, ty: m.ty, inited: m.inited, chatMode: m.chatMode, build: WB_BUILD }; },
    showSidebar: showSidebarView,
    showChat: showChatView,
    focusRemoteAt: function(rx, ry, s){ if (s) m.s = s; m.tx = vw() / 2 - rx * m.s; m.ty = vh() / 2 - ry * m.s; clampPan(); applyMobileCanvas(); }
  };

  function handleResize(){
    if (!mobileOn) { wbFitFullBleed(); return; }
    if (document.activeElement === ta) { fitInputAboveKeyboard(); }
    else if (!m.touched && !m.inited) { showSidebarView(); }
    else { clampPan(); applyMobileCanvas(); }
  }
  window.addEventListener('resize', function(){ setTimeout(handleResize, 60); setTimeout(handleResize, 350); });
  if (vv()) {
    vv().addEventListener('resize', function(){ setTimeout(handleResize, 30); });
    vv().addEventListener('scroll', function(){ if (mobileOn) setTimeout(handleResize, 30); });
  }

  if (mobileOn) document.body.classList.add('wb-mobile-on');
  var wbFitTimer = setInterval(function(){
    try {
      if (!UI.rfb || !UI.rfb._display || !UI.rfb._display._target) return;
      var rfb = UI.rfb, d = rfb._display, cv = d._target;
      hookAbs(cv);
      try { rfb.focusOnClick = !mobileOn; } catch(e) {}
      // 手机模式下禁止 noVNC 把焦点抢回 canvas（如 closeControlbar 调用 rfb.focus()），
      // 否则隐藏输入框约 100ms 后失焦、手机软键盘立刻收起
      try {
        if (mobileOn && !rfb._wbFocusNoop) {
          rfb._wbFocusNoop = true;
          rfb.focus = function(){};
          rfb.blur = function(){};
        }
      } catch(e) {}
      if (rfb.clipViewport || rfb.scaleViewport || rfb.dragViewport) {
        rfb.clipViewport = false; rfb.scaleViewport = false; rfb.dragViewport = false;
      }
      if (d._scale !== 1) d._rescale(1);
      if (mobileOn) {
        if (!m.inited) { ensureTa(); showSidebarView(); m.inited = true; return; }
        var fb = fbSize(), cr = cv.getBoundingClientRect();
        var ew = fb.w * m.s, eh = fb.h * m.s;
        var sr = (rfb._screen || el('noVNC_container')).getBoundingClientRect();
        if (Math.abs(cr.width - ew) > 1 || Math.abs(cr.height - eh) > 1 ||
            Math.abs(cr.left - (sr.left + m.tx)) > 1 || Math.abs(cr.top - (sr.top + m.ty)) > 1) {
          applyMobileCanvas();
        }
      } else {
        var scr = rfb._screen || el('noVNC_container');
        var box = scr.getBoundingClientRect(), cr2 = cv.getBoundingClientRect();
        if (Math.abs(Math.round(box.width) - Math.round(cr2.width)) > 1 ||
            Math.abs(Math.round(box.height) - Math.round(cr2.height)) > 1 ||
            Math.abs(cr2.left - box.left) > 1 || Math.abs(cr2.top - box.top) > 1) {
          wbFitFullBleed();
        }
      }
    } catch(e) {}
  }, 450);
  setTimeout(wbFitFullBleed, 300);
  setTimeout(wbFitFullBleed, 1000);
  setTimeout(wbFitFullBleed, 3000);
})();
'''


def ensure_ssh_sandbox_allow():
    """把桌面版 settings.json 沙箱 ~/.ssh/ 的 read/write 放行，避免 ssh 读钥匙 Operation not permitted 反复弹审批（GF-88）。"""
    p = '/root/.workbuddy/settings.json'
    try:
        with open(p, encoding='utf-8') as fh:
            d = json.load(fh)
        sb = d.setdefault('sandbox', {})
        of = sb.setdefault('orderedRules', {}).setdefault('file', {})
        of['customized'] = True
        rules = of.setdefault('rules', [])
        hit = False
        for r in rules:
            if r.get('id') == 'file-preset-1' or r.get('path') in ('~/.ssh/', '/root/.ssh/'):
                r['path'] = '~/.ssh/'
                r['read'] = 'allow'
                r['write'] = 'allow'
                r.setdefault('delete', 'ask')
                hit = True
        if not hit:
            rules.insert(0, {'id': 'custom-ssh-allow', 'source': 'custom', 'path': '~/.ssh/',
                             'isDirectory': True, 'read': 'allow', 'write': 'allow', 'delete': 'ask'})
        tmp = p + '.wbssh.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(d, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, p)
    except Exception as e:
        print('ssh sandbox allow warn:', e)
    # 桌面沙箱以 nobody 运行，OpenSSH 取 passwd 家目录 /nonexistent 而非 HOME=/root；同步钥匙过去（GF-88）
    try:
        import shutil
        dst = '/nonexistent/.ssh'
        os.makedirs(dst, mode=0o700, exist_ok=True)
        os.chmod(dst, 0o700)
        for name in os.listdir('/root/.ssh'):
            if name.endswith('.pub') or name in ('config', 'known_hosts') or not name.startswith(('id_', 'gitee_', 'authorized', 'known_hosts')):
                if not (name in ('config', 'known_hosts') or os.path.isfile(os.path.join('/root/.ssh', name))):
                    continue
            sp = os.path.join('/root/.ssh', name)
            if not os.path.isfile(sp):
                continue
            dp = os.path.join(dst, name)
            with open(sp, 'rb') as fi:
                content = fi.read()
            need_write = True
            if os.path.exists(dp):
                try:
                    with open(dp, 'rb') as f2:
                        need_write = (f2.read() != content)
                except Exception:
                    need_write = True
            if need_write:
                tmpd = dp + '.tmp'
                with open(tmpd, 'wb') as fo:
                    fo.write(content)
                os.chmod(tmpd, 0o600)
                os.replace(tmpd, dp)
            else:
                os.chmod(dp, 0o600)
    except Exception as e:
        print('ssh nonexistent sync warn:', e)


def _strip_legacy_vnc_injections(s):
    # 去掉旧版重复插入的 wb-fit-fullbleed-style 样式块（修历史幂等判断误查选择器 #id 的 bug）
    s = re.sub(r'<style[^>]*id="wb-fit-fullbleed-style"[^>]*>.*?</style>\s*', '', s, flags=re.S)
    s = re.sub(r'<style>\s*html, body \{ margin: 0 !important; padding: 0 !important; overflow: hidden !important; width: 100%; height: 100%; \}.*?</style>\s*', '', s, flags=re.S)
    # 去掉旧 wb-ime-bar 块
    s = re.sub(r'<div id="wb-ime-bar"[^>]*>.*?</div>\s*', '', s, flags=re.S)
    # 去掉旧注入的 module 内联脚本（按 import UI from './app/ui.js' 特征精确匹配，不动 src="app/ui.js"）
    s = re.sub(r'<script type="module">\s*import UI from [\'"]\./app/ui\.js[\'"];.*?</script>\s*', '', s, flags=re.S)
    # 去掉任何历史标记块（如重复执行）
    s = re.sub(r'<!-- WB_DESKTOP_PATCH_START -->.*?<!-- WB_DESKTOP_PATCH_END -->\s*', '', s, flags=re.S)
    return s

def ensure_openbox_rc_clean():
    """清理旧版 openbox rc.xml 中的 WorkBuddy <maximized>true</maximized> 规则：
    该规则会让 WorkBuddy 窗口在重启后停在 IsUnMapped（画面冻结、鼠标点不动），
    实测移除后 xdotool windowmap 即可恢复可见可点，最大化改由 stack.sh 的 wmctrl 兜底。"""
    import shutil, subprocess
    p = os.path.expanduser('~/.config/openbox/rc.xml')
    if not os.path.exists(p):
        return
    try:
        s = open(p, encoding='utf-8').read()
    except Exception:
        return
    m = re.search(r'\n?\s*<applications>.*?</applications>', s, re.S)
    if not m or 'WorkBuddy' not in m.group(0):
        return
    env = dict(os.environ, DISPLAY=':0')
    try:
        bak = p + '.bak'
        if not os.path.exists(bak):
            shutil.copy2(p, bak)
        s2 = s[:m.start()] + '\n  <applications></applications>' + s[m.end():]
        tmp = p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            fh.write(s2)
        os.replace(tmp, p)
    except Exception:
        return
    try:
        subprocess.run(['openbox', '--reconfigure'], env=env, timeout=5,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
    try:
        out = subprocess.run(['wmctrl', '-l'], env=env, capture_output=True, text=True, timeout=5).stdout
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[3] == 'WorkBuddy':
                subprocess.run(['xdotool', 'windowmap', parts[0]], env=env, timeout=5,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def ensure_vnc_patch():
    vp = os.path.join(WEBROOT, 'vnc.html')
    if not os.path.exists(vp):
        return
    s = open(vp, encoding='utf-8').read()
    s2 = _strip_legacy_vnc_injections(s)
    block = ('<!-- WB_DESKTOP_PATCH_START -->\n' + CUSTOM_CSS + '\n' + CUSTOM_HTML +
             '\n<script type="module">\n' + DESKTOP_SCRIPT + '\n</script>\n<!-- WB_DESKTOP_PATCH_END -->\n')
    s2 = s2.replace('</body>', block + '</body>', 1)
    if s2 != s:
        tmp = vp + '.tmp'
        open(tmp, 'w', encoding='utf-8').write(s2)
        os.replace(tmp, vp)

    ip = os.path.join(WEBROOT, 'index.html')
    if os.path.exists(ip):
        io = open(ip, encoding='utf-8').read()
        io2 = io
        if 'location.replace' not in io2:
            io2 = io2.replace('<meta http-equiv="refresh"',
                '''<script>setTimeout(function(){var q=location.search?location.search.replace(/^\\?/,'&'):'';location.replace('vnc.html?autoconnect=1&resize=scale&reconnect=1&v=20261225m11'+q);},600);</script>
<meta http-equiv="refresh"''', 1)
            io2 = io2.replace('reconnect=1', 'reconnect=1&v=20261225m11')
        io2 = re.sub(r'v=20261225m\d+', 'v=20261225m11', io2)
        if 'v=20261225m' not in io2:
            io2 = io2.replace('reconnect=1', 'reconnect=1&v=20261225m11')
        if io2 != io:
            tmp = ip + '.tmp'
            open(tmp, 'w', encoding='utf-8').write(io2)
            os.replace(tmp, ip)
        elif os.path.exists(ip + '.tmp'):
            os.remove(ip + '.tmp')


SUP_CONF_PATH = '/usr/local/share/supervisor/wb-desktop.conf'
SUP_PROG_NAME = 'wb-desktop-novnc'
SUP_CONF = """[program:wb-desktop-novnc]
command=/bin/bash /opt/loomy-workbench/ensure_stack.sh 6080
autostart=true
autorestart=true
startsecs=3
startretries=999
stopsignal=TERM
stopwaitsecs=5
stopasgroup=true
killasgroup=true
stdout_logfile=/tmp/wb-novnc-supervisor.log
stderr_logfile=/tmp/wb-novnc-supervisor-err.log
"""

def ensure_supervisor_autostart():
    """在平台 supervisord(PID 1) 下注册桌面+noVNC 自启（写持久 drop-in 并由 reloadConfig 增量加载）。"""
    import subprocess
    try:
        pid1 = open('/proc/1/cmdline', 'rb').read().decode('utf-8', 'ignore')
        if 'supervisord' not in pid1 or not os.path.isdir('/opt/loomy-workbench'):
            return
        os.makedirs(os.path.dirname(SUP_CONF_PATH), exist_ok=True)
        old_conf = open(SUP_CONF_PATH, encoding='utf-8').read() if os.path.exists(SUP_CONF_PATH) else ''
        if old_conf != SUP_CONF:
            tmp = SUP_CONF_PATH + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as fh:
                fh.write(SUP_CONF)
            os.replace(tmp, SUP_CONF_PATH)
    except Exception:
        return
    try:
        sock_path = None
        for line in open('/proc/net/unix', encoding='utf-8'):
            if 'cs-supervisor.sock' in line:
                sock_path = line.strip().split()[-1]
                break
        if not sock_path:
            return
        import socket, xmlrpc.client, http.client
        class _UConn(http.client.HTTPConnection):
            def __init__(self, sp):
                super().__init__('localhost'); self.sp = sp
            def connect(self):
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.connect(self.sp); self.sock = s
        class _UTrans(xmlrpc.client.Transport):
            def __init__(self, sp):
                super().__init__(); self.sp = sp
            def make_connection(self, host):
                return _UConn(self.sp)
        sup = xmlrpc.client.ServerProxy('http://localhost/RPC2', transport=_UTrans(sock_path)).supervisor
        infos = [i for i in sup.getAllProcessInfo() if i.get('group') == SUP_PROG_NAME]
        if not infos:
            sup.reloadConfig()  # only diffs ini files, never restarts unchanged platform programs
            infos = [i for i in sup.getAllProcessInfo() if i.get('group') == SUP_PROG_NAME]
        for info in infos:
            if info.get('state') not in (20, 10):  # not RUNNING and not STARTING
                sup.startProcess(info['name'])
    except Exception as e:
        print('supervisor autostart warn:', e)


if __name__ == '__main__':
    ensure_openbox_rc_clean()
    ensure_ssh_sandbox_allow()
    ensure_product_flags()
    ensure_vnc_patch()
    ensure_supervisor_autostart()
    print('WB_DESKTOP_UI_PATCH_OK')
