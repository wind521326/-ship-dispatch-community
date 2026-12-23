#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
qw_login_http.py — 无浏览器环境下的平台 HTTP 直连件（豆包沙箱实测沉淀，坑库 GP-23/GP-24）

为什么要它：豆包沙箱 browser 通道常 BROWSER_NOT_READY、也没有 playwright-cli，
但平台 https://hytx.cjris.com.cn:8085 本身可达，用 curl+cookie 就能登录取数。

核心口径（踩过的坑，别改）：
  1. 登录参数是**双层编码**：先 base32（小写、去=），再 URL-safe base64。
     只做 base64 一层，服务端必回 {"checkvalue":"error","msg":"系统繁忙"}——那是编码错，不是密码错。
  2. 除 action / token / u 三个键外，所有参数值都要 URL-safe base64。
  3. 列表类查询 **bt/et 不能空**，空则恒「未获取到数据」；先 getyhxx 判会话是否通。
  4. token 短命（GP-17/19），探活用 getSysConfig，返回空即失效，重登不重试。

用法：
  python3 qw_login_http.py cap                      # 取验证码图 → /tmp/cap.png（同时刷 6 倍放大图）
  python3 qw_login_http.py login <账号> <口令> <答案>  # 登录，打印 token
  python3 qw_login_http.py probe <token>            # token 探活（空=失效）
  python3 qw_login_http.py yhxx <token>             # 会话自检（船名/职务）
  python3 qw_login_http.py selfcheck <token> <bt> <et>  # 开航前自查列表（日期必填）
"""
import base64
import json
import os
import subprocess
import sys
import time

BASE = "https://hytx.cjris.com.cn:8085"
CJ = os.environ.get("PLAT_CJ", "/tmp/cj_http.txt")  # 会话 cookie 罐：token 与 cookie 双绑定（GP-19），换罐即 timeout
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0"


def b32(s: str) -> str:
    return base64.b32encode(s.encode("utf-8")).decode().rstrip("=").lower()


def b64(s: str) -> str:
    return base64.b64encode(s.encode("utf-8")).decode().replace("+", "-").replace("/", "_").replace("=", "")


def enc(s: str) -> str:
    """平台参数编码：base32 → base64（GP-23）"""
    return b64(b32(s)) if s else ""


def _curl(args, extra_headers=None):
    cmd = ["curl", "-sS", "-k", "-b", CJ, "-c", CJ, "-H", "User-Agent: " + UA]
    for h in extra_headers or []:
        cmd += ["-H", h]
    return subprocess.run(cmd + args, capture_output=True, text=True, timeout=60)


def post(path, body, referer=None):
    hdr = ["X-Requested-With: XMLHttpRequest", "Content-Type: application/x-www-form-urlencoded; charset=UTF-8"]
    if referer:
        hdr.append("Referer: %s/%s" % (BASE, referer))
    return _curl(["-X", "POST", "--data-raw", body, BASE + "/" + path], hdr).stdout


def cap():
    _curl(["-o", "/dev/null", BASE + "/webpages/ulogin.html"])
    _curl(["-o", "/tmp/cap.png", BASE + "/DataOperate/Verify_code.ashx?t=%d" % int(time.time() * 1000)])
    subprocess.run(["python3", "-c",
                    "from PIL import Image;im=Image.open('/tmp/cap.png').convert('RGB');"
                    "im.resize((im.width*7,im.height*7),Image.LANCZOS).save('/tmp/cap_big.png')"])
    print("/tmp/cap_big.png")


def login(acct, pwd, code):
    body = "action=login&user_Account=%s&userPwd=%s&code=%s" % (enc(acct), enc(pwd), b64(code))
    print(post("DataOperate/LoginHandler.ashx", body, "webpages/ulogin.html"))


def probe(token):
    # 探活口径实测修正（GP-24 补）：SysConfigHandler.ashx 不存在，会误报 TOKEN_DEAD；
    # 可靠活口＝DataHandler 的 getyhxx，返回含 "cbmc" 即会话有效（且能顺带看船名/职务）。
    out = post("DataOperate/DataHandler.ashx", "action=getyhxx&token=" + token, "webpages/GJXCZ/khqzclist.html")
    print("TOKEN_OK" if '"cbmc"' in out else ("TOKEN_DEAD(" + out.strip()[:60] + ")"))


def yhxx(token):
    print(post("DataOperate/DataHandler.ashx", "action=getyhxx&token=" + token, "webpages/GJXCZ/khqzclist.html"))


def selfcheck(token, bt, et):
    # 注意：业务查询参数只做**一层** base64（getParm）；双层只用于登录账号/口令（GP-23）。
    body = ("action=getcbkhqzclist&cbid=%s&bt=%s&et=%s&yxzt=%s&token=%s&pgidx=%s&pgsize=%s"
            % (b64("{{人员id}}"), b64(bt), b64(et), b64("all"), token, b64("1"), b64("10")))
    d = json.loads(post("DataOperate/DataHandler.ashx", body, "webpages/GJXCZ/khqzclist.html"))
    for r in d.get("rows", []):
        print(r.get("dqgk"), "|", r.get("yxzt"), "|", r.get("zcid"), "|", r.get("optime"))


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "cap":
        cap()
    elif a[0] == "login":
        login(a[1], a[2], a[3])
    elif a[0] == "probe":
        probe(a[1])
    elif a[0] == "yhxx":
        yhxx(a[1])
    elif a[0] == "selfcheck":
        selfcheck(a[1], a[2], a[3])
