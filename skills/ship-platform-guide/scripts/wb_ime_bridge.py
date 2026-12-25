#!/usr/bin/env python3
"""noVNC 网页辅助桥：监听 X11 剪贴板中的专用 ASCII 指令并立即清空剪贴板。
指令来源均为纯 ASCII（base64/固定英文），不受 RFB ClientCutText Latin-1 限制。
动作执行统一走 WorkBuddy 自带 CDP（127.0.0.1:9222），不经过 X11 键盘映射与 Fcitx5 拦截：
- WB_IME_ZH / WB_IME_EN：fcitx5-remote 切换桌面拼音/英文（供电脑端手动打字用）；
- WB_TYPE_B64:<base64-utf8>：CDP 真实点击当前可见聊天编辑器并 Input.insertText 填入中文/多行文本（不按回车）；
- WB_SEND_B64:<base64-utf8>：同上填入后发送 CDP Enter 键；
- WB_KEY:ENTER|BACKSPACE|ESC|TAB：CDP 原生按键（不受 Fcitx5 吞键影响）。
"""
import base64, json, os, subprocess, time, urllib.request
import websocket

ENV = dict(os.environ,
           DISPLAY=':0',
           LC_ALL='C.UTF-8',
           LANG='C.UTF-8',
           DBUS_SESSION_BUS_ADDRESS='unix:path=/tmp/runtime-root/bus',
           HOME='/root')

KEYMAP = {
    'ENTER':     {'key': 'Enter', 'code': 'Enter', 'windowsVirtualKeyCode': 13},
    'BACKSPACE': {'key': 'Backspace', 'code': 'Backspace', 'windowsVirtualKeyCode': 8},
    'ESC':       {'key': 'Escape', 'code': 'Escape', 'windowsVirtualKeyCode': 27},
    'TAB':       {'key': 'Tab', 'code': 'Tab', 'windowsVirtualKeyCode': 9},
}

def read_clip():
    try:
        r = subprocess.run(['timeout', '1', 'xclip', '-selection', 'clipboard', '-o'],
                           env=ENV, capture_output=True, timeout=2)
        if r.returncode == 0:
            return r.stdout.decode('utf-8', 'ignore')
    except Exception:
        pass
    return ''

def clear_clip():
    try:
        proc = subprocess.Popen(['xclip', '-selection', 'clipboard', '-i'],
                                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=ENV)
        proc.stdin.write(b'')
        proc.stdin.close()
    except Exception:
        pass

def sh(cmd, timeout=5):
    subprocess.run(['bash', '-lc', cmd], env=ENV, timeout=timeout)

def cdp_session():
    pages = json.loads(urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=3).read().decode('utf-8'))
    target = next((p for p in pages if p.get('type') == 'page' and 'renderer/index.html' in p.get('url', '')), None)
    if not target:
        return None
    ws = websocket.create_connection(target['webSocketDebuggerUrl'], timeout=6)
    state = {'id': 0}
    def call(method, params=None):
        state['id'] += 1
        mid = state['id']
        ws.send(json.dumps({'id': mid, 'method': method, 'params': params or {}}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get('id') == mid:
                return msg
    return ws, call

def cdp_key(call, name):
    k = KEYMAP[name]
    ev = dict(k)
    ev['type'] = 'keyDown'
    call('Input.dispatchKeyEvent', ev)
    ev2 = dict(k)
    ev2['type'] = 'keyUp'
    call('Input.dispatchKeyEvent', ev2)

def insert_via_cdp(text, then_enter=False):
    sess = cdp_session()
    if not sess:
        return False
    ws, call = sess
    try:
        try:
            call('Page.bringToFront')
        except Exception:
            pass
        r = call('Runtime.evaluate', {
            'expression': """(() => {
              const ae = document.activeElement;
              const isEd = (e) => !!e && (e.isContentEditable || e.tagName === 'TEXTAREA');
              const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 100 && r.height > 20 && e.offsetParent !== null; };
              if (isEd(ae) && vis(ae)) return {skipClick: true};
              const els = Array.from(document.querySelectorAll('[contenteditable="true"], textarea')).filter(vis);
              if (!els.length) return null;
              const e = els[0]; const b = e.getBoundingClientRect();
              return {x: b.left + Math.min(b.width*0.25, 180), y: b.top + Math.min(b.height*0.3, 40)};
            })()""",
            'returnByValue': True
        })
        pt = (r.get('result', {}).get('result', {}).get('value'))
        if pt and not pt.get('skipClick'):
            for t in ('mouseMoved', 'mousePressed', 'mouseReleased'):
                params = {'type': t, 'x': pt['x'], 'y': pt['y']}
                if t != 'mouseMoved':
                    params['button'] = 'left'
                    params['clickCount'] = 1
                call('Input.dispatchMouseEvent', params)
            time.sleep(0.18)
        if text:
            call('Input.insertText', {'text': text})
            time.sleep(0.15)
        if then_enter:
            cdp_key(call, 'ENTER')
        return True
    finally:
        try:
            ws.close()
        except Exception:
            pass

while True:
    try:
        txt = read_clip().strip()
        if txt in ('WB_IME_ZH', 'WB_IME_EN'):
            clear_clip()
            if txt == 'WB_IME_ZH':
                sh('fcitx5-remote -s pinyin; fcitx5-remote -o')
            else:
                sh('fcitx5-remote -c')
        elif txt.startswith('WB_TYPE_B64:') or txt.startswith('WB_SEND_B64:'):
            then_enter = txt.startswith('WB_SEND_B64:')
            payload = txt.split(':', 1)[1].strip()
            clear_clip()
            if len(payload) <= 30000:
                raw = base64.b64decode(payload, validate=True).decode('utf-8', 'strict')
                if len(raw) <= 8000:
                    insert_via_cdp(raw, then_enter)
        elif txt.startswith('WB_KEY:'):
            kname = txt.split(':', 1)[1].strip().upper()
            clear_clip()
            if kname in KEYMAP:
                sess = cdp_session()
                if sess:
                    ws, call = sess
                    try:
                        try:
                            call('Page.bringToFront')
                        except Exception:
                            pass
                        cdp_key(call, kname)
                    finally:
                        ws.close()
        elif txt.startswith('WB_BS:'):
            try:
                n = max(1, min(50, int(txt.split(':', 1)[1].strip())))
            except Exception:
                n = 1
            clear_clip()
            sess = cdp_session()
            if sess:
                ws, call = sess
                try:
                    try:
                        call('Page.bringToFront')
                    except Exception:
                        pass
                    for _ in range(n):
                        cdp_key(call, 'BACKSPACE')
                        time.sleep(0.02)
                finally:
                    ws.close()
    except Exception as e:
        try:
            with open('/tmp/ime_bridge.log', 'a') as fh:
                fh.write('%s err %r\n' % (time.strftime('%F %T'), e))
        except Exception:
            pass
    time.sleep(0.12)
