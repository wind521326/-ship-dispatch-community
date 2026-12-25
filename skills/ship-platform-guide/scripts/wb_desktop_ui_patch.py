#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""幂等保证 WorkBuddy Linux 桌面版：
1) 侧边栏「最近」合并显示网页版云端任务（DesktopCloudTaskEntry=true，走环境预设 product.<env>.json 压过远端 false）；
2) 电脑端 noVNC 画面铺满无两侧黑边（wbFitFullBleed 按实际渲染尺寸校验重铺 + 鼠标坐标校正），index.html 跳转透传 sharecode；
3) 手机浏览器自动进入手机自适应办公模式（原大清晰比例 + 单指平移 + 双指缩放 + 快捷分区 + 手机拼音输入面板），电脑端不受影响。
"""
import json, os, re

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
html, body { margin: 0 !important; padding: 0 !important; overflow: hidden !important; width: 100%; height: 100%; overscroll-behavior: none; }
#noVNC_container { width: 100vw !important; height: 100vh !important; overflow: hidden !important; border-radius: 0 !important; background: #000 !important; }
#noVNC_screen, body { background: #000 !important; border-radius: 0 !important; }
body.wb-mobile-on #noVNC_status_bar { display: none !important; }
#wb-ime-bar { position: fixed; top: 6px; right: 215px; z-index: 99999; display: flex; gap: 8px; font-family: sans-serif; }
#wb-ime-bar button { padding: 6px 14px; border-radius: 6px; font-size: 15px; font-weight: bold; cursor: pointer; box-shadow: 0 2px 6px rgba(0,0,0,.2); }
#wb-ime-zh { border: 2px solid #15803d; background: #16a34a; color: #fff; }
#wb-ime-en { border: 2px solid #64748b; background: #f1f5f9; color: #334155; }
body.wb-mobile-on #wb-ime-bar, body.wb-mobile-on #noVNC_control_bar_anchor { display: none !important; }
#wb-top-bar, #wb-mobile-bar, #wb-mobile-panel, #wb-mtoast, #wb-restore-bar { font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif; box-sizing: border-box; }
#wb-top-bar { position: fixed; top: 0; left: 0; right: 0; z-index: 100002; display: none; align-items: center; gap: 6px; padding: 4px 8px; background: #111827; color: #fff; font-size: 13px; }
body.wb-mobile-on #wb-top-bar { display: flex; }
#wb-top-bar .wb-badge { background: #2563eb; color: #fff; border-radius: 5px; padding: 4px 7px; font-weight: 700; white-space: nowrap; font-size: 12px; }
#wb-zoom-label { min-width: 40px; text-align: center; font-variant-numeric: tabular-nums; color: #e5e7eb; }
#wb-top-bar .wb-sp { flex: 1; }
.wb-mbtn { appearance: none; -webkit-appearance: none; border: 1px solid rgba(255,255,255,.25); background: #374151; color: #f9fafb; border-radius: 8px; font-size: 14px; font-weight: 600; min-height: 44px; padding: 6px 2px; cursor: pointer; touch-action: manipulation; user-select: none; -webkit-user-select: none; white-space: nowrap; }
.wb-mbtn:active { background: #4b5563; transform: scale(.97); }
.wb-mbtn.wb-on { background: #2563eb; border-color: #60a5fa; color: #fff; }
#wb-top-bar .wb-mbtn { min-height: 30px; font-size: 12px; padding: 3px 7px; border-radius: 6px; }
#wb-mobile-bar { position: fixed; left: 0; right: 0; bottom: 0; z-index: 100001; display: none; background: rgba(17,24,39,.95); padding: 6px 6px calc(6px + env(safe-area-inset-bottom, 0px)); box-shadow: 0 -2px 10px rgba(0,0,0,.25); }
body.wb-mobile-on #wb-mobile-bar { display: block; }
#wb-mobile-bar .wb-row { display: grid; gap: 5px; margin-bottom: 5px; }
#wb-mobile-bar .wb-row:last-child { margin-bottom: 0; }
#wb-mobile-bar .wb-r6 { grid-template-columns: repeat(6, minmax(0, 1fr)); }
#wb-mobile-bar .wb-r5 { grid-template-columns: repeat(5, minmax(0, 1fr)); }
#wb-mobile-bar .wb-mbtn { font-size: 13px; min-height: 42px; }
@media (max-height: 480px) { #wb-mobile-bar .wb-mbtn { min-height: 36px; font-size: 12px; } #wb-mobile-bar { padding: 4px 5px; } #wb-mobile-bar .wb-row { margin-bottom: 4px; gap: 4px; } }
#wb-mobile-bar #wb-mobile-more { display: none; }
#wb-mobile-bar #wb-mobile-more.wb-show { display: grid; }
#wb-mobile-panel { position: fixed; left: 8px; right: 8px; bottom: 110px; z-index: 100003; display: none; background: #ffffff; border-radius: 12px; box-shadow: 0 6px 24px rgba(0,0,0,.32); padding: 10px; color: #111827; }
body.wb-mobile-on #wb-mobile-panel.wb-show { display: block; }
#wb-mobile-panel .wb-ptitle { font-size: 14px; font-weight: 700; margin-bottom: 6px; display: flex; justify-content: space-between; align-items: center; }
#wb-mobile-panel .wb-pclose { border: 0; background: #f3f4f6; color: #374151; border-radius: 6px; padding: 4px 10px; font-size: 13px; }
#wb-mtext { width: 100%; box-sizing: border-box; font-size: 16px; line-height: 1.45; padding: 8px; border: 1px solid #cbd5e1; border-radius: 8px; resize: none; color: #111827; background: #fff; }
#wb-mobile-panel .wb-prow { display: grid; grid-template-columns: 1.25fr 1fr .8fr; gap: 6px; margin-top: 8px; }
#wb-mobile-panel .wb-mbtn { background: #eff6ff; color: #1d4ed8; border: 1px solid #93c5fd; font-size: 14px; min-height: 44px; }
#wb-mobile-panel .wb-mbtn.wb-primary { background: #2563eb; color: #fff; border-color: #2563eb; }
#wb-mtoast { position: fixed; left: 50%; transform: translateX(-50%); z-index: 100010; background: rgba(17,24,39,.92); color: #fff; font-size: 14px; line-height: 1.4; padding: 8px 14px; border-radius: 999px; max-width: 92vw; text-align: center; pointer-events: none; opacity: 0; transition: opacity .2s; }
#wb-mtoast.wb-show { opacity: 1; }
#wb-restore-bar { position: fixed; right: 10px; bottom: 12px; z-index: 100004; display: none; min-height: 38px; font-size: 13px; padding: 4px 12px; border-radius: 999px; opacity: .9; }
#wb-restore-bar.wb-show { display: block !important; }
</style>'''

CUSTOM_HTML = r'''<div id="wb-ime-bar">
  <button id="wb-ime-zh" type="button">中文输入</button>
  <button id="wb-ime-en" type="button">英文输入</button>
</div>
<div id="wb-top-bar">
  <span class="wb-badge">手机办公</span>
  <span id="wb-zoom-label">100%</span>
  <button class="wb-mbtn" type="button" data-mact="ime_zh">中文</button>
  <button class="wb-mbtn" type="button" data-mact="ime_en">英文</button>
  <span class="wb-sp"></span>
  <button class="wb-mbtn" type="button" data-mact="tog_pc">电脑版</button>
  <button class="wb-mbtn" type="button" data-mact="reload">刷新</button>
</div>
<div id="wb-mobile-bar">
  <div class="wb-row wb-r6">
    <button class="wb-mbtn" type="button" data-mpreset="tasks">任务栏</button>
    <button class="wb-mbtn" type="button" data-mpreset="chat">正文</button>
    <button class="wb-mbtn" type="button" data-mpreset="input">输入区</button>
    <button class="wb-mbtn" type="button" data-mpreset="overview">整屏</button>
    <button class="wb-mbtn" type="button" data-mact="zoom_out">－</button>
    <button class="wb-mbtn" type="button" data-mact="zoom_in">＋</button>
  </div>
  <div class="wb-row wb-r5">
    <button class="wb-mbtn" type="button" data-mact="type_panel" id="wb-btn-type">打字</button>
    <button class="wb-mbtn" type="button" data-mkey="backspace">退格</button>
    <button class="wb-mbtn" type="button" data-mkey="enter">回车</button>
    <button class="wb-mbtn" type="button" data-mact="scroll_down">滚屏↓</button>
    <button class="wb-mbtn" type="button" data-mact="more">更多</button>
  </div>
  <div class="wb-row wb-r5" id="wb-mobile-more">
    <button class="wb-mbtn" type="button" data-mact="scroll_up">滚屏↑</button>
    <button class="wb-mbtn" type="button" data-mact="right_click">右键</button>
    <button class="wb-mbtn" type="button" data-mkey="esc">Esc</button>
    <button class="wb-mbtn" type="button" data-mkey="tab">Tab</button>
    <button class="wb-mbtn" type="button" data-mact="hide_bar">收起栏</button>
  </div>
</div>
<div id="wb-mobile-panel">
  <div class="wb-ptitle"><span>手机打字 → 填进桌面核对</span><button class="wb-pclose" type="button" data-mact="close_panel" style="white-space:nowrap;">收起</button></div>
  <textarea id="wb-mtext" rows="2" autocomplete="off" autocorrect="off" spellcheck="false" placeholder="在这里用手机自带拼音打字（如：帮我查一下今天天气）"></textarea>
  <div class="wb-prow">
    <button class="wb-mbtn wb-primary" type="button" data-mact="fill_text">填入桌面</button>
    <button class="wb-mbtn" type="button" data-mact="fill_send">填入并回车</button>
    <button class="wb-mbtn" type="button" data-mact="clear_text">清空</button>
  </div>
</div>
<div id="wb-mtoast"></div>
<button id="wb-restore-bar" class="wb-mbtn" type="button" data-mact="show_bar">工具栏</button>'''

# PC 铺满 + 手机自适应模式：同一套 absX/absY 按 canvas 实际渲染矩形比例换算，两种模式通吃。
DESKTOP_SCRIPT = r'''import UI from './app/ui.js';
window.UI = UI;

(function(){
  var WB_BUILD = '20261225m4';
  var STG_KEY = 'wbMobileModePref';
  var qs = new URLSearchParams(location.search);
  var qp = qs.get('mobile');
  var pref = null;
  try { pref = localStorage.getItem(STG_KEY); } catch(e) {}
  if (qp === '1' || qp === 'true') pref = '1';
  if (qp === '0' || qp === 'false') pref = '0';
  function isMobileAuto(){
    var ua = navigator.userAgent || '';
    var touchMac = /Macintosh/.test(ua) && navigator.maxTouchPoints > 1;
    var uaMob = /Android|iPhone|iPad|iPod|Mobile|HarmonyOS|MIUI|Redmi|HUAWEI|OPPO|vivo/i.test(ua) || touchMac;
    var vw = window.innerWidth || document.documentElement.clientWidth || 0;
    var vh0 = window.innerHeight || document.documentElement.clientHeight || 0;
    var narrow = Math.min(vw, vh0) < 560 || vw < 760;
    if (pref === '1') return true;
    if (pref === '0') return false;
    return uaMob || narrow;
  }
  var mobileOn = isMobileAuto();
  var m = { s: 1, tx: 0, ty: 0, inited: false, barHidden: false, toastTimer: null };
  var ZOOMS = [0.4, 0.55, 0.7, 0.85, 1.0, 1.15, 1.3, 1.5, 1.8, 2.2];

  function el(id){ return document.getElementById(id); }
  function vvH(){ return window.visualViewport ? window.visualViewport.height : window.innerHeight; }
  function kbOffset(){ return window.visualViewport ? Math.max(0, window.innerHeight - visualViewport.height - visualViewport.offsetTop) : 0; }
  function fbSize(){
    var rfb = UI.rfb, d = rfb && rfb._display, cv = d && d._target;
    return { w: (d && d._fbWidth) || (cv && cv.width) || 1280, h: (d && d._fbHeight) || (cv && cv.height) || 640 };
  }
  function toast(msg, ms){
    var t = el('wb-mtoast'); if (!t) return;
    t.textContent = msg;
    var topH = (el('wb-top-bar') && el('wb-top-bar').offsetHeight) || 38;
    t.style.top = (topH + 8) + 'px';
    t.classList.add('wb-show');
    clearTimeout(m.toastTimer);
    m.toastTimer = setTimeout(function(){ t.classList.remove('wb-show'); }, ms || 1900);
  }

  function sendIme(token){
    if (UI.rfb && UI.rfb.clipboardPasteFrom) {
      UI.rfb.clipboardPasteFrom(token);
      setTimeout(function(){ try { if (UI.rfb) UI.rfb.focus(); } catch(e){} }, 120);
    }
  }
  function bindIme(){
    var z = el('wb-ime-zh'), e = el('wb-ime-en');
    if (z && !z._wbBound) { z._wbBound = true; z.addEventListener('click', function(ev){ ev.preventDefault(); ev.stopPropagation(); sendIme('WB_IME_ZH'); }); }
    if (e && !e._wbBound) { e._wbBound = true; e.addEventListener('click', function(ev){ ev.preventDefault(); ev.stopPropagation(); sendIme('WB_IME_EN'); }); }
  }

  function chromeMetrics(){
    var tb = el('wb-top-bar'), bb = el('wb-mobile-bar'), pn = el('wb-mobile-panel');
    var topH = tb ? tb.offsetHeight : 36;
    var kb = kbOffset();
    var barH = (bb && !m.barHidden) ? bb.offsetHeight : 0;
    if (bb) bb.style.bottom = kb + 'px';
    if (pn && pn.classList.contains('wb-show')) pn.style.bottom = (barH + kb + 6) + 'px';
    var panelH = (pn && pn.classList.contains('wb-show') && document.activeElement && document.activeElement.id === 'wb-mtext') ? pn.offsetHeight + barH : 0;
    var usableH = Math.max(160, vvH() - topH - barH);
    return { topH: topH, barH: barH, kb: kb, usableH: usableH, usableCenterY: topH + usableH/2, inputAnchorY: topH + usableH*0.68, panelH: panelH };
  }
  function layoutChrome(){
    chromeMetrics();
    if (mobileOn) clampPan();
    applyMobileCanvas();
  }

  function clampPan(){
    var fb = fbSize(), W = window.innerWidth, topH = (el('wb-top-bar') ? el('wb-top-bar').offsetHeight : 38);
    var bot = vvH() - ((m.barHidden) ? 0 : ((el('wb-mobile-bar') && el('wb-mobile-bar').offsetHeight) || 0)) - kbOffset();
    var cw = fb.w * m.s, ch = fb.h * m.s;
    var minL = W - cw - 30, maxL = 30;
    if (minL > maxL) { var mid = (W - cw)/2; m.tx = Math.max(mid - 140, Math.min(mid + 140, m.tx)); }
    else m.tx = Math.max(minL, Math.min(maxL, m.tx));
    var minT = bot - ch - 20, maxT = topH + 20;
    if (minT > maxT) { var midY = (topH + bot - ch)/2; m.ty = Math.max(midY - 120, Math.min(midY + 120, m.ty)); }
    else m.ty = Math.max(minT, Math.min(maxT, m.ty));
  }

  function applyMobileCanvas(){
    if (!mobileOn) return;
    var rfb = UI.rfb, d = rfb && rfb._display, cv = d && d._target;
    if (!cv) return;
    var scr = rfb._screen || el('noVNC_container');
    var sr = scr ? scr.getBoundingClientRect() : { left: 0, top: 0 };
    var fb = fbSize();
    var w = fb.w * m.s, h = fb.h * m.s;
    cv.style.position = 'absolute';
    cv.style.left = (m.tx - sr.left) + 'px';
    cv.style.top = (m.ty - sr.top) + 'px';
    cv.style.width = w + 'px';
    cv.style.height = h + 'px';
    var zl = el('wb-zoom-label');
    if (zl) { var zt = Math.round(m.s * 100) + '%'; if (zl.textContent !== zt) zl.textContent = zt; }
  }

  // 电脑端原铺满模式：保持不变（仅在非手机模式下运行）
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
    d.absX = function(x){
      var r = cv.getBoundingClientRect();
      return Math.max(0, Math.min(this._fbWidth - 1, Math.round(x * this._fbWidth / (r.width || 1) + (this._viewportLoc ? this._viewportLoc.x : 0))));
    };
    d.absY = function(y){
      var r = cv.getBoundingClientRect();
      return Math.max(0, Math.min(this._fbHeight - 1, Math.round(y * this._fbHeight / (r.height || 1) + (this._viewportLoc ? this._viewportLoc.y : 0))));
    };
  }

  function autoScale(){
    var fb = fbSize(), cm = chromeMetrics();
    return Math.max(0.72, Math.min(1.25, cm.usableH / fb.h));
  }
  function setScaleAt(ns, cx, cy){
    ns = Math.max(0.25, Math.min(3.0, ns));
    var k = ns / m.s;
    m.tx = cx - (cx - m.tx) * k;
    m.ty = cy - (cy - m.ty) * k;
    m.s = ns;
    clampPan();
    applyMobileCanvas();
  }
  function focusRemoteAt(rx, ry, s, anchorX, anchorY){
    var fb = fbSize();
    m.s = s;
    m.tx = anchorX - rx * s;
    m.ty = anchorY - ry * s;
    clampPan();
    applyMobileCanvas();
  }

  function preset(name){
    if (!mobileOn) return;
    var W = window.innerWidth, fb = fbSize(), cm = chromeMetrics();
    var s0 = autoScale();
    if (name === 'tasks') {
      focusRemoteAt(140, 300, Math.max(s0, 1.0), W * 0.45, cm.usableCenterY);
    } else if (name === 'chat') {
      m.s = s0; m.tx = W/2 - 740*s0; m.ty = cm.topH; clampPan(); applyMobileCanvas();
    } else if (name === 'input') {
      focusRemoteAt(760, 520, Math.max(s0, 0.95), W/2, cm.inputAnchorY);
    } else if (name === 'overview') {
      var s = Math.min(W / fb.w, cm.usableH / fb.h);
      m.s = s;
      m.tx = (W - fb.w * s) / 2;
      m.ty = cm.topH + (cm.usableH - fb.h * s) / 2;
    }
    applyMobileCanvas();
  }

  function sendBridgeToken(tok){
    if (UI.rfb && UI.rfb.clipboardPasteFrom) { try { UI.rfb.focus(); } catch(e){} UI.rfb.clipboardPasteFrom(tok); }
  }
  function sendEnter(){
    sendBridgeToken('WB_KEY:ENTER');
  }
  function toB64Utf8(str){
    var bytes = new TextEncoder().encode(str), bin = '';
    for (var i=0;i<bytes.length;i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin);
  }
  function pasteTextToDesktop(text, thenEnter){
    if (!UI.rfb || !text) { if (!text) toast('请先输入文字'); return false; }
    try { UI.rfb.focus(); } catch(e) {}
    var token = (thenEnter ? 'WB_SEND_B64:' : 'WB_TYPE_B64:') + toB64Utf8(text);
    UI.rfb.clipboardPasteFrom(token);
    return true;
  }
  function remoteClickAt(lx, ly, btnMask){
    var rfb = UI.rfb;
    if (!rfb) return;
    try {
      rfb.dragViewport = false;
      rfb._handleMouseMove(lx, ly);
      rfb._handleMouseButton(lx, ly, true, btnMask || 1);
      setTimeout(function(){ try { rfb._handleMouseButton(lx, ly, false, btnMask || 1); } catch(e){} }, 40);
      rfb.focus();
    } catch(e) {}
  }

  function setMobile(on, savePref){
    mobileOn = !!on;
    if (savePref) { try { localStorage.setItem(STG_KEY, mobileOn ? '1' : '0'); } catch(e){} }
    document.body.classList.toggle('wb-mobile-on', mobileOn);
    if (mobileOn) {
      var rfb = UI.rfb;
      if (rfb) {
        if (rfb.scaleViewport) rfb.scaleViewport = false;
        if (rfb.clipViewport) rfb.clipViewport = false;
        rfb.dragViewport = false;
      }
      var cm = chromeMetrics();
      if (!m.inited) { preset('chat'); m.inited = true; }
      else { applyMobileCanvas(); layoutChrome(); }
      var rb0 = el('wb-restore-bar'); if (rb0) rb0.classList.remove('wb-show');
      var rbTxt0 = el('wb-btn-pc-back'); if (rbTxt0) rbTxt0.remove();
    } else {
      var pn = el('wb-mobile-panel'); if (pn) pn.classList.remove('wb-show');
      var rbTxt = el('wb-btn-pc-back'); if (!rbTxt) { rbTxt = document.createElement('button'); rbTxt.id = 'wb-btn-pc-back'; rbTxt.type = 'button'; rbTxt.className = 'wb-mbtn'; rbTxt.textContent = '切回手机版'; rbTxt.style.cssText = 'position:fixed;right:12px;bottom:14px;z-index:100005;min-height:40px;padding:6px 14px;border-radius:999px;background:#2563eb;color:#fff;'; rbTxt.addEventListener('click', function(ev){ ev.preventDefault(); ev.stopPropagation(); setMobile(true, false); var b = el('wb-btn-pc-back'); if (b) b.remove(); }); document.body.appendChild(rbTxt); }
      var ta = el('wb-mtext'); if (ta) ta.blur();
      var tb = el('wb-mobile-bar'); if (tb) tb.style.display = 'none';
      m.barHidden = false;
      setTimeout(function(){ if (!mobileOn && tb) tb.style.display = ''; wbFitFullBleed(); }, 30);
      wbFitFullBleed();
    }
  }

  // 触控手势：单指拖动平移画面（不拖乱远程鼠标），轻点单击，长按右键，双指捏合缩放。
  var touches = {}, tOrder = [];
  var g = { active: false, sx: 0, sy: 0, tx0: 0, ty0: 0, t0: 0, moved: false, lpTimer: null, lpFired: false,
            pinch: false, d0: 1, s0: 1, ox: 0, oy: 0, mx0: 0, my0: 0 };
  function isChromeTarget(t){
    if (!t || !t.closest) return false;
    return !!t.closest('#wb-mobile-bar, #wb-mobile-panel, #wb-top-bar, #wb-restore-bar, #noVNC_control_bar_anchor, #wb-ime-bar');
  }
  function tPos(e){ var out = []; for (var i=0;i<e.touches.length;i++) out.push({ id: e.touches[i].identifier, x: e.touches[i].clientX, y: e.touches[i].clientY }); return out; }
  function clearLP(){ if (g.lpTimer) { clearTimeout(g.lpTimer); g.lpTimer = null; } }
  function startPinch(list){
    var a = list[0], b = list[1];
    g.pinch = true; g.moved = true; clearLP();
    g.d0 = Math.max(10, Math.hypot(b.x - a.x, b.y - a.y));
    g.s0 = m.s;
    g.mx0 = (a.x + b.x)/2; g.my0 = (a.y + b.y)/2;
    g.ox = g.mx0 - m.tx; g.oy = g.my0 - m.ty;
  }

  document.addEventListener('touchstart', function(e){
    if (!mobileOn || isChromeTarget(e.target)) return;
    e.preventDefault(); e.stopPropagation();
    var list = tPos(e);
    list.forEach(function(p){ touches[p.id] = p; if (tOrder.indexOf(p.id) < 0) tOrder.push(p.id); });
    if (list.length === 1 && !g.pinch) {
      clearLP();
      g.active = true; g.moved = false; g.lpFired = false;
      g.sx = list[0].x; g.sy = list[0].y; g.tx0 = m.tx; g.ty0 = m.ty; g.t0 = Date.now();
      var lx0 = g.sx, ly0 = g.sy;
      g.lpTimer = setTimeout(function(){
        if (g.active && !g.moved && !g.pinch) {
          var cv = UI.rfb && UI.rfb._display && UI.rfb._display._target;
          if (cv) { var r = cv.getBoundingClientRect(); g.lpFired = true; g.moved = true; remoteClickAt(lx0 - r.left, ly0 - r.top, 4); if (navigator.vibrate) try{navigator.vibrate(35);}catch(_){} toast('已右键点击'); }
        }
      }, 620);
    } else if (list.length >= 2) {
      startPinch(list.slice(0, 2));
    }
  }, { capture: true, passive: false });

  document.addEventListener('touchmove', function(e){
    if (!mobileOn || isChromeTarget(e.target)) return;
    e.preventDefault(); e.stopPropagation();
    var list = tPos(e);
    list.forEach(function(p){ touches[p.id] = p; });
    if (g.pinch && list.length >= 2) {
      var a = list[0], b = list[1];
      var d = Math.max(10, Math.hypot(b.x - a.x, b.y - a.y));
      var mx = (a.x + b.x)/2, my = (a.y + b.y)/2;
      var ns = Math.max(0.25, Math.min(3.0, g.s0 * d / g.d0));
      m.s = ns;
      m.tx = mx - g.ox * (ns / g.s0);
      m.ty = my - g.oy * (ns / g.s0);
      clampPan(); applyMobileCanvas();
    } else if (g.active && list.length >= 1) {
      var dx = list[0].x - g.sx, dy = list[0].y - g.sy;
      if (Math.hypot(dx, dy) > 10) { g.moved = true; clearLP(); }
      if (g.moved) { m.tx = g.tx0 + dx; m.ty = g.ty0 + dy; clampPan(); applyMobileCanvas(); }
    }
  }, { capture: true, passive: false });

  function endTouch(e){
    if (!mobileOn || isChromeTarget(e.target)) return;
    e.preventDefault(); e.stopPropagation();
    var changed = [];
    for (var i=0;i<e.changedTouches.length;i++) changed.push(e.changedTouches[i].identifier);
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
        var cx = g.sx, cy = g.sy;
        if (m.s < 0.62) {
          var rx = (cx - r.left) * fbSize().w / (r.width || 1);
          var ry = (cy - r.top) * fbSize().h / (r.height || 1);
          focusRemoteAt(rx, ry, autoScale(), window.innerWidth/2, chromeMetrics().usableCenterY);
          toast('已放大到此区域；点「整屏」可回看全图');
        } else {
          remoteClickAt(cx - r.left, cy - r.top, 1);
        }
      }
    }
    g.active = false;
  }
  document.addEventListener('touchend', endTouch, { capture: true, passive: false });
  document.addEventListener('touchcancel', endTouch, { capture: true, passive: false });

  function doAction(act){
    var s = m.s;
    var zx = window.innerWidth/2, zy = chromeMetrics().usableCenterY;
    if (act === 'ime_zh') { sendIme('WB_IME_ZH'); toast('已切到桌面拼音'); }
    else if (act === 'ime_en') { sendIme('WB_IME_EN'); toast('已切到桌面英文'); }
    else if (act === 'tog_pc') { setMobile(false, false); toast('已切电脑铺满版；右下角可切回手机办公'); }
    else if (act === 'reload') { location.reload(); }
    else if (act === 'zoom_in') {
      var next = ZOOMS.filter(function(z){ return z > s + 0.02; })[0] || 2.4;
      setScaleAt(next, zx, zy);
    } else if (act === 'zoom_out') {
      var prev = ZOOMS.slice().reverse().filter(function(z){ return z < s - 0.02; })[0] || 0.25;
      setScaleAt(prev, zx, zy);
    } else if (act === 'more') {
      var mr = el('wb-mobile-more'); if (mr) mr.classList.toggle('wb-show');
      layoutChrome();
    } else if (act === 'hide_bar') {
      m.barHidden = true; var bb = el('wb-mobile-bar'); if (bb) bb.style.display = 'none';
      var rb = el('wb-restore-bar'); if (rb) rb.classList.add('wb-show');
      layoutChrome();
    } else if (act === 'show_bar') {
      m.barHidden = false; var bb = el('wb-mobile-bar'); if (bb) bb.style.display = '';
      var rb = el('wb-restore-bar'); if (rb) rb.classList.remove('wb-show');
      layoutChrome();
    } else if (act === 'type_panel') {
      var pn = el('wb-mobile-panel'), ta = el('wb-mtext'), btn = el('wb-btn-type');
      var open = !pn.classList.contains('wb-show');
      if (open) {
        pn.classList.add('wb-show'); if (btn) btn.classList.add('wb-on');
        layoutChrome();
        if (ta) { try { ta.focus({ preventScroll: true }); } catch(e){ ta.focus(); } }
        preset('input');
        setTimeout(function(){ layoutChrome(); preset('input'); }, 350);
        toast('打字后点「填入桌面」，确认桌面有字再点「回车」', 2600);
      } else {
        pn.classList.remove('wb-show'); if (btn) btn.classList.remove('wb-on');
        if (ta) ta.blur();
        layoutChrome();
      }
    } else if (act === 'close_panel') {
      var pn2 = el('wb-mobile-panel'); if (pn2) pn2.classList.remove('wb-show');
      var ta2 = el('wb-mtext'); if (ta2) ta2.blur();
      var btn2 = el('wb-btn-type'); if (btn2) btn2.classList.remove('wb-on');
      layoutChrome();
    } else if (act === 'clear_text') {
      var ta3 = el('wb-mtext'); if (ta3) { ta3.value = ''; ta3.focus(); }
    } else if (act === 'fill_text') {
      var v1 = (el('wb-mtext') && el('wb-mtext').value) || '';
      if (pasteTextToDesktop(v1, false)) { toast('正在把文字打进桌面输入框，请看画面确认', 2400); }
    } else if (act === 'fill_send') {
      var v2 = (el('wb-mtext') && el('wb-mtext').value) || '';
      if (pasteTextToDesktop(v2, true)) { var ta5 = el('wb-mtext'); if (ta5) ta5.value = ''; toast('已下发打字并回车，请看桌面', 2200); }
    } else if (act === 'right_click') {
      var cv = UI.rfb && UI.rfb._display && UI.rfb._display._target;
      if (cv) { var r = cv.getBoundingClientRect(); remoteClickAt(window.innerWidth/2 - r.left, zy - r.top, 4); }
    } else if (act === 'scroll_down' || act === 'scroll_up') {
      var mask = act === 'scroll_down' ? 0x10 : 0x08;
      var cv2 = UI.rfb && UI.rfb._display && UI.rfb._display._target;
      if (cv2) {
        var r2 = cv2.getBoundingClientRect();
        for (var k=0;k<4;k++) { var lx = zx - r2.left, ly = zy - r2.top; UI.rfb._handleMouseButton(lx, ly, true, mask); UI.rfb._handleMouseButton(lx, ly, false, mask); }
      }
    }
  }
  function doKey(k){
    if (k === 'enter') sendEnter();
    else if (k === 'backspace') sendBridgeToken('WB_KEY:BACKSPACE');
    else if (k === 'esc') sendBridgeToken('WB_KEY:ESC');
    else if (k === 'tab') sendBridgeToken('WB_KEY:TAB');
  }

  document.addEventListener('click', function(e){
    var b = e.target && e.target.closest ? e.target.closest('[data-mact],[data-mpreset],[data-mkey]') : null;
    if (!b) return;
    e.preventDefault(); e.stopPropagation();
    if (b.hasAttribute('data-mpreset')) { preset(b.getAttribute('data-mpreset')); }
    else if (b.hasAttribute('data-mkey')) { doKey(b.getAttribute('data-mkey')); }
    else { doAction(b.getAttribute('data-mact')); }
  }, true);

  window.wbMobile = {
    build: WB_BUILD,
    isOn: function(){ return mobileOn; },
    state: function(){ return { on: mobileOn, s: m.s, tx: m.tx, ty: m.ty, inited: m.inited, build: WB_BUILD }; },
    setMode: function(on){ setMobile(on, false); },
    preset: preset,
    centerOn: function(rx, ry){ focusRemoteAt(rx, ry, autoScale(), window.innerWidth/2, chromeMetrics().usableCenterY); }
  };

  window.addEventListener('resize', function(){
    setTimeout(function(){ if (mobileOn) { layoutChrome(); if (!m.inited) { preset('chat'); m.inited = true; } } else wbFitFullBleed(); }, 50);
    setTimeout(function(){ if (!mobileOn) wbFitFullBleed(); }, 300);
  });
  if (window.visualViewport) {
    window.visualViewport.addEventListener('resize', layoutChrome);
    window.visualViewport.addEventListener('scroll', layoutChrome);
  }

  bindIme();
  if (mobileOn) document.body.classList.add('wb-mobile-on');
  var wbFitTimer = setInterval(function(){
    try {
      if (!UI.rfb || !UI.rfb._display || !UI.rfb._display._target) return;
      var rfb = UI.rfb, d = rfb._display, cv = d._target;
      hookAbs(cv);
      if (rfb.clipViewport || rfb.scaleViewport || rfb.dragViewport) {
        rfb.clipViewport = false; rfb.scaleViewport = false; rfb.dragViewport = false;
      }
      if (d._scale !== 1) d._rescale(1);
      if (mobileOn) {
        if (!m.inited) { preset('chat'); m.inited = true; return; }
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
        if 'location.replace' not in io:
            io = io.replace('<meta http-equiv="refresh"',
                '''<script>setTimeout(function(){var q=location.search?location.search.replace(/^\\?/,'&'):'';location.replace('vnc.html?autoconnect=1&resize=scale&reconnect=1&v=20261225m4'+q);},600);</script>
<meta http-equiv="refresh"''', 1)
            tmp = ip + '.tmp'
            open(tmp, 'w', encoding='utf-8').write(io)
        elif 'v=20261225m' not in io:
            io = io.replace('reconnect=1', 'reconnect=1&v=20261225m4')
            tmp = ip + '.tmp'
            open(tmp, 'w', encoding='utf-8').write(io)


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
    ensure_product_flags()
    ensure_vnc_patch()
    ensure_supervisor_autostart()
    print('WB_DESKTOP_UI_PATCH_OK')
