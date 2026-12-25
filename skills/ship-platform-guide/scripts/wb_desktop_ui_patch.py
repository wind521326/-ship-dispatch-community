#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""幂等保证 WorkBuddy Linux 桌面版：
1) 侧边栏「最近」合并显示网页版云端任务（DesktopCloudTaskEntry=true，走环境预设 product.<env>.json 压过远端 false）；
2) noVNC 画面全比例铺满无两侧黑边（wbFitFullBleed 按实际渲染尺寸校验重铺 + 鼠标坐标校正），index.html 跳转透传 sharecode。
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

FIT_SCRIPT = r'''function wbFitFullBleed(){
  try {
    var rfb = UI.rfb;
    if (!rfb || !rfb._display || !rfb._display._target) return;
    var scr = rfb._screen || document.getElementById('noVNC_container');
    if (!scr) return;
    scr.style.overflow = 'hidden';
    scr.style.width = '100vw';
    scr.style.height = '100vh';
    if (rfb.scaleViewport) rfb.scaleViewport = false;
    if (rfb.clipViewport) rfb.clipViewport = false;
    var d = rfb._display;
    if (d._scale !== 1) d._rescale(1);
    var cv = d._target;
    var box = scr.getBoundingClientRect();
    var w = Math.max(1, Math.round(box.width));
    var h = Math.max(1, Math.round(box.height));
    if (cv.style.width !== (w + 'px') || cv.style.height !== (h + 'px')) {
      cv.style.width = w + 'px';
      cv.style.height = h + 'px';
    }
    if (cv.style.position !== 'absolute') cv.style.position = 'absolute';
    if (cv.style.left !== '0px') cv.style.left = '0px';
    if (cv.style.top !== '0px') cv.style.top = '0px';
    if (!cv._wbAbsHooked) {
      cv._wbAbsHooked = true;
      d.absX = function(x){
        var r = cv.getBoundingClientRect();
        return Math.max(0, Math.min(this._fbWidth - 1, Math.round(x * this._fbWidth / (r.width || 1) + this._viewportLoc.x)));
      };
      d.absY = function(y){
        var r = cv.getBoundingClientRect();
        return Math.max(0, Math.min(this._fbHeight - 1, Math.round(y * this._fbHeight / (r.height || 1) + this._viewportLoc.y)));
      };
    }
  } catch(e) {}
}
window.wbFitFullBleed = wbFitFullBleed;
window.addEventListener('resize', function(){
  setTimeout(wbFitFullBleed, 50);
  setTimeout(wbFitFullBleed, 300);
  setTimeout(wbFitFullBleed, 1000);
});
document.addEventListener('DOMContentLoaded', function(){
  document.addEventListener('click', function(){
    setTimeout(wbFitFullBleed, 100);
  }, true);
});
var wbFitTimer = setInterval(function(){
  if (!UI.rfb || !UI.rfb._display || !UI.rfb._display._target) return;
  var scr = UI.rfb._screen || document.getElementById('noVNC_container');
  if (!scr) return;
  var box = scr.getBoundingClientRect();
  var cr = UI.rfb._display._target.getBoundingClientRect();
  if (Math.abs(Math.round(box.width) - Math.round(cr.width)) > 1 ||
      Math.abs(Math.round(box.height) - Math.round(cr.height)) > 1 ||
      UI.rfb._display._scale !== 1) {
    wbFitFullBleed();
  }
}, 500);
setTimeout(wbFitFullBleed, 300);
setTimeout(wbFitFullBleed, 1000);
setTimeout(wbFitFullBleed, 3000);'''

def ensure_vnc_patch():
    vp = os.path.join(WEBROOT, 'vnc.html')
    if not os.path.exists(vp):
        return
    s = open(vp, encoding='utf-8').read()
    changed = False
    if '#wb-fit-fullbleed-style' not in s:
        css = '<style id="wb-fit-fullbleed-style">html, body { margin: 0 !important; padding: 0 !important; overflow: hidden !important; width: 100%; height: 100%; } #noVNC_container { width: 100vw !important; height: 100vh !important; overflow: hidden !important; }</style>'
        s = s.replace('<div id="wb-ime-bar"', css + '\n<div id="wb-ime-bar"', 1)
        changed = True
    if 'cv._wbAbsHooked' not in s:
        if '// 两侧黑边消除' in s:
            i0 = s.index('// 两侧黑边消除')
            i1 = s.index('</script>', i0)
            s = s[:i0] + '// 两侧黑边消除\n' + FIT_SCRIPT + '\n' + s[i1:]
        else:
            hook = '<script type="module">\nimport UI from "./app/ui.js";\nwindow.UI = UI;\n' + FIT_SCRIPT + '\n</script>'
            s = s.replace('</body>', hook + '\n</body>', 1)
        changed = True
    elif 'cv._wbAbsHooked' in s and 'Math.round(cr.width)' not in s:
        i0 = s.index('// 两侧黑边消除')
        i1 = s.index('</script>', i0)
        s = s[:i0] + '// 两侧黑边消除\n' + FIT_SCRIPT + '\n' + s[i1:]
        changed = True
    if changed:
        open(vp, 'w', encoding='utf-8').write(s)

    ip = os.path.join(WEBROOT, 'index.html')
    if os.path.exists(ip):
        io = open(ip, encoding='utf-8').read()
        if 'location.replace' not in io:
            io = io.replace('<meta http-equiv="refresh"',
                '''<script>setTimeout(function(){var q=location.search?location.search.replace(/^\\?/,'&'):'';location.replace('vnc.html?autoconnect=1&resize=scale&reconnect=1'+q);},600);</script>
<meta http-equiv="refresh"''', 1)
            open(ip, 'w', encoding='utf-8').write(io)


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
