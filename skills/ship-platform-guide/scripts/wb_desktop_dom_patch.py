#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给 WorkBuddy 桌面端注入精简侧边栏（CDP 127.0.0.1:9222，幂等、随页面重载自动重注）：
1) 只保留「新建任务」+「最近」历史任务列表，隐藏助理/专家/定时任务/资料库/发现/发现应用等入口；
2) 隐藏覆盖在列表上的 .conversation-space-section-overlay-anchor（原「分组」浮层）并隐藏分组区
   ——修复历史任务被浮层遮住点不进去的问题；
3) 自动展开「查看更多」并隐藏该按钮，让全部历史任务直接可见；条目过多时自动紧凑行高以免被裁。
手机与电脑共用同一桌面会话，两端同时生效。
"""
import json, time, urllib.request
import websocket

CSS = '''
.conversation-list-tabs > *:not(:first-child) { display:none !important; }
.conversation-list-logo-row .industry-template-switcher__host { display:none !important; }
.conversation-space-section-overlay-anchor { display:none !important; pointer-events:none !important; }
.conversation-section-groups { display:none !important; }
.conversation-show-more-button { display:none !important; }
body.wb-dense .conversation-item { height:26px !important; min-height:26px !important; padding-top:2px !important; padding-bottom:2px !important; }
body.wb-dense .conversation-item * { line-height:22px !important; }
'''

JS = '''(() => {
  try {
    var id = 'wb-simple-sidebar-style';
    var s = document.getElementById(id);
    if (!s) {
      s = document.createElement('style');
      s.id = id;
      (document.head || document.documentElement).appendChild(s);
    }
    var css = %s;
    if (s.textContent !== css) s.textContent = css;
    // 自动展开“查看更多”（只点一次/1.5s 内防抖），让全部历史任务直接可见
    try {
      var btn = document.querySelector('.conversation-show-more-button');
      if (btn && /查看更多/.test(btn.innerText || '')) {
        var now = Date.now();
        if (!window.__wbLastExpand || now - window.__wbLastExpand > 1500) {
          window.__wbLastExpand = now;
          btn.click();
        }
      }
    } catch (e) {}
    // 条目超出容器时自动紧凑行高
    try {
      var cont = document.querySelector('.conversation-list-content');
      if (cont) {
        var dense = cont.scrollHeight > cont.clientHeight + 2;
        if (dense && !document.body.classList.contains('wb-dense')) document.body.classList.add('wb-dense');
        else if (!dense && document.body.classList.contains('wb-dense')) document.body.classList.remove('wb-dense');
      }
    } catch (e) {}
    return 'OK';
  } catch (e) { return 'ERR:' + e; }
})()''' % json.dumps(CSS)


def inject_once():
    pages = json.loads(urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=2).read().decode('utf-8'))
    target = next((p for p in pages if p.get('type') == 'page' and 'renderer/index.html' in p.get('url', '')), None)
    if not target:
        return False
    ws = None
    try:
        ws = websocket.create_connection(target['webSocketDebuggerUrl'], timeout=3)
        ws.send(json.dumps({'id': 1, 'method': 'Runtime.evaluate', 'params': {'expression': JS, 'returnByValue': True}}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get('id') == 1:
                val = msg.get('result', {}).get('result', {}).get('value')
                return val == 'OK'
    finally:
        if ws:
            try:
                ws.close()
            except Exception:
                pass


if __name__ == '__main__':
    ok_logged = False
    while True:
        try:
            ok = inject_once()
            if ok and not ok_logged:
                with open('/tmp/wb_desktop_dom_patch.log', 'a') as fh:
                    fh.write('%s injected\n' % time.strftime('%F %T'))
                ok_logged = True
            elif not ok:
                ok_logged = False
        except Exception:
            ok_logged = False
        time.sleep(1.2)
