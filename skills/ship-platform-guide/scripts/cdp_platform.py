#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CDP 直连平台封装（2026-12-27 230B 返单固化，GP-38 落点）。

用途：不依赖桌面/VNC，直接用 Chrome 的 --remote-debugging-port 驱动本平台页面：
  python3 cdp_platform.py tabs                      # 列标签
  python3 cdp_platform.py cap  <tabid> <png>        # 截当前登录页验证码
  python3 cdp_platform.py login <tabid> <user> <pwd> <code>
  python3 cdp_platform.py eval <tabid> "<js>"       # 在顶层页面执行 JS
  python3 cdp_platform.py forms <tabid>             # 递归列出含表单锚点的 frame

要点：① WebSocket 必须带 origin="http://127.0.0.1"，否则 9222 回 403（GP-38）；
     ② 验证码时效：读图 → 同一会话内一次填完并点登录，中途不穿插其它调用；
     ③ 一账号一标签，各持各的 URL token，互不顶号。
"""
import sys, json, time, base64, urllib.request, urllib.parse

try:
    import websocket
except ImportError:
    sys.exit("需要 websocket-client：pip install websocket-client")


def _tabs():
    return json.load(urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=8))


def newtab(url="about:blank"):
    req = urllib.request.Request("http://127.0.0.1:9222/json/new?" + urllib.parse.quote(url, safe=""), method="PUT")
    return json.load(urllib.request.urlopen(req, timeout=10))


class Tab:
    def __init__(self, tid=None):
        self.t = [x for x in _tabs() if x["type"] == "page"][0] if tid is None else \
                 [x for x in _tabs() if x["id"] == tid][0]
        self.ws = websocket.create_connection(self.t["webSocketDebuggerUrl"], timeout=60,
                                              max_size=80 * 1024 * 1024, origin="http://127.0.0.1")
        self.i = 0

    def cmd(self, method, params=None):
        self.i += 1
        self.ws.send(json.dumps({"id": self.i, "method": method, "params": params or {}}))
        while True:
            r = json.loads(self.ws.recv())
            if r.get("id") == self.i:
                return r

    def ev(self, js):
        r = self.cmd("Runtime.evaluate", {"expression": js, "returnByValue": True, "awaitPromise": True})
        v = r.get("result", {}).get("result", {})
        return v.get("value") if "value" in v else r

    def nav(self, url, wait=5):
        self.cmd("Page.enable")
        self.cmd("Page.navigate", {"url": url})
        time.sleep(wait)

    def rect(self, sel):
        return self.ev("(()=>{var e=document.querySelector(%r);if(!e)return null;var r=e.getBoundingClientRect();"
                       "return [r.x,r.y,r.width,r.height];})()" % sel)

    def shot(self, path, clip=None):
        p = {"format": "png"}
        if clip:
            p["clip"] = dict(x=clip[0], y=clip[1], width=clip[2], height=clip[3], scale=2)
        r = self.cmd("Page.captureScreenshot", p)
        open(path, "wb").write(base64.b64decode(r["result"]["data"]))
        return path

    def captcha(self, png, sel="#Verify_codeImag"):
        r = self.rect(sel)
        if not r:
            return None
        return self.shot(png, [max(0, r[0] - 6), max(0, r[1] - 6), r[2] + 12, r[3] + 12])

    def login(self, user, pwd, code):
        js = """(function(){function set(e,v){e.focus();e.value=v;
          e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));}
          set(document.getElementById('txtUserName'),%s);set(document.getElementById('txtUserPwd'),%s);
          set(document.getElementById('txtCode'),%s);document.querySelector('input[type=button]').click();
          return 'clicked';})()""" % (json.dumps(user), json.dumps(pwd), json.dumps(code))
        return self.ev(js)


FORMS = r"""(function(){var out=[];function walk(w,dep,p){if(dep>7)return;var d=null;try{d=w.document;}catch(e){return;}
 var ids=[].filter.call(d.querySelectorAll('[id]'),function(e){return /^(tx_hc|tx_zhc|tx_khsj|jhzxsj|btn_save|btn_submit|btn_bzrqr|yj_1)/.test(e.id)}).map(function(e){return e.id});
 if(ids.length)out.push(p+' :: '+ids.join(',')+' :: '+(d.location?d.location.href:'').slice(-50));
 var fs=d.querySelectorAll?d.querySelectorAll('iframe'):[];for(var i=0;i<fs.length;i++){try{walk(fs[i].contentWindow,dep+1,p+'/'+i);}catch(e){}}}
 walk(window,0,'top');return out.join('\n')||'(no form)';})()"""


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    c = sys.argv[1]
    if c == "tabs":
        for t in _tabs():
            if t["type"] == "page":
                print(t["id"], t.get("url", "")[:100])
    elif c == "newtab":
        print(newtab(sys.argv[2] if len(sys.argv) > 2 else "about:blank")["id"])
    elif c == "cap":
        print(Tab(sys.argv[2]).captcha(sys.argv[3]))
    elif c == "login":
        print(Tab(sys.argv[2]).login(sys.argv[3], sys.argv[4], sys.argv[5]))
    elif c == "eval":
        print(Tab(sys.argv[2]).ev(sys.argv[3]))
    elif c == "forms":
        print(Tab(sys.argv[2]).ev(FORMS))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
