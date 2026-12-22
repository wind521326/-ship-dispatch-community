#!/usr/bin/env python3
# qw_login.py — QwenWork 沙箱 playwright 登录 SOP 现成件（2026-12-22 228B 实测沉淀）
# 用法: python3 qw_login.py <账号> <口令> <姓名首字> [1=先导航登录页] [tag]
# 依赖: 浏览器 default 会话（命名会话在部分构建不可复用，勿用 --session）;
#       识图通道 /opt/agent-skills/media-read/scripts/describe.py（算式放大6倍原色读，GP-19 禁黑白化）。
import subprocess, sys, re, json, base64, os

acct, pwd, expect = sys.argv[1], sys.argv[2], sys.argv[3]
goto = len(sys.argv) > 4 and sys.argv[4] == '1'
TAG = (sys.argv[5] if len(sys.argv) > 5 else 'acct')
W = '/opt/agent-skills/media-read/scripts/describe.py'

def runcode(js, timeout=120):
    o = subprocess.run(['playwright-cli', 'run-code', js], capture_output=True, text=True, timeout=timeout)
    s = o.stdout + o.stderr
    m = re.search(r'### Result\n(.*?)(?:\n###|\Z)', s, re.S)
    return (m.group(1).strip() if m else 'ERR:' + s[-300:])

def grab(js):
    s = runcode(js)
    m = re.search(r'^(["\']).*?\1$', s.strip(), re.S)
    raw = s.strip()[1:-1] if m else s.strip()
    try:
        return json.loads(raw)
    except Exception:
        return raw

if goto:
    runcode("""async page => { await page.goto('https://hytx.cjris.com.cn:8085/webpages/ulogin.html'); await page.waitForSelector('#txtUserName', {timeout: 20000}); return 'GOTO_OK'; }""")

FILL = """async page => {
  await page.evaluate(a => {
    const sd = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value');
    for (const [sel, val] of [['#txtUserName', a[0]], ['#txtUserPwd', a[1]]]) {
      const el = document.querySelector(sel);
      sd.set.call(el, val);
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
    }
    const im = [...document.querySelectorAll('img')].find(i => /Verify_code/i.test(i.src));
    im.src = 'https://hytx.cjris.com.cn:8085/DataOperate/Verify_code.ashx?t=' + Date.now();
  }, [%s, %s]);
  await page.waitForFunction(() => { const im = document.querySelector('img[src*="Verify_code"]'); return im && im.complete && im.naturalWidth > 0; }, {timeout: 20000});
  return await page.evaluate(() => {
    const im = document.querySelector('img[src*="Verify_code"]');
    if (document.getElementById('__cap')) document.getElementById('__cap').remove();
    const cv = document.createElement('canvas'); cv.id = '__cap';
    const F = 6; cv.width = im.naturalWidth * F; cv.height = im.naturalHeight * F;
    cv.style.cssText = 'position:fixed;left:0;top:0;background:#fff;';
    document.body.appendChild(cv);
    const g = cv.getContext('2d');
    g.imageSmoothingEnabled = false; g.fillStyle = '#fff'; g.fillRect(0, 0, cv.width, cv.height);
    g.drawImage(im, 0, 0, cv.width, cv.height);
    return JSON.stringify({nw: im.naturalWidth});
  });
}""" % (json.dumps(acct), json.dumps(pwd))

def shoot():
    s = runcode("async page => { return await page.evaluate(() => document.getElementById('__cap') ? document.getElementById('__cap').toDataURL('image/png') : 'NO_CANVAS'); }")
    m = re.search(r'data:image/png;base64,([A-Za-z0-9+/=]+)', s)
    if not m:
        return False
    open('/tmp/qw_%s_cap.png' % TAG, 'wb').write(base64.b64decode(m.group(1)))
    return True

ans = None
for _ in range(3):
    runcode(FILL)
    if not shoot():
        continue
    p = subprocess.run(['python3', W, '--image', '/tmp/qw_%s_cap.png' % TAG, '--prompt',
        'Arithmetic captcha with digits and one operator. Reply exactly: EXPR=<expression as shown> ANSWER=<computed value>. Nothing else.'],
        capture_output=True, text=True, timeout=140)
    m = re.search(r'EXPR\s*[=:：]\s*([0-9+\-x×*./=？? ]+?)\s*ANSWER\s*[=:：]\s*([0-9]+)', p.stdout)
    if m:
        expr, cand = m.group(1), m.group(2)
        ev = re.sub(r'[=？?].*$', '', expr.replace('x', '*').replace('×', '*')).strip().rstrip('=')
        try:
            if eval(ev) == int(cand):
                ans = cand
                break
        except Exception:
            pass
if not ans:
    print('CAPTCHA_READ_FAIL (非不得已才接管，三条触发见 SKILL 登录节)')
    sys.exit(2)

SUBMIT = """async page => {
  await page.evaluate(v => {
    const el = document.querySelector('#txtCode');
    Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set.call(el, v);
    el.dispatchEvent(new Event('input', { bubbles: true }));
    const c = document.getElementById('__cap'); if (c) c.remove();
    CheckUserDataValid();
  }, '%s');
  await page.waitForTimeout(6000);
  return page.url();
}""" % ans
url = str(grab(SUBMIT))
ok = 'mainpage' in url
tk = (re.search(r'token=([0-9a-zA-Z]{8,})', url) or [None, ''])[1]
print('LOGIN_' + ('OK' if ok else 'FAIL'), TAG, 'token=' + tk[:8])
sys.exit(0 if ok else 3)
