/* {{船名}} · 平台预检与自愈脚本（2026-11-25 v1）
 *
 * ⚠️ 已并入公共脚本：`ship-platform-guide/scripts/platform_core.js`（对外名 `window.__plat`，
 *    同时兼容挂 `window.__pre`）。新任务请直接注入 platform_core.js，不要再用本文件；
 *    本文件保留只为旧调用不失效，内容与公共脚本一致（check/locate/rebind/isLoginPage）。
 *
 * 目的：把“现在在哪个页面、登录还在不在、表单在第几层 iframe”这三件事一次问清，
 *       避免每次操作前反复截图判断。
 *
 * 在外层页面（mainpage.aspx）上下文执行：
 *   window.__pre.check()          → {loggedIn, url, frames:[{i,url,title,has:{...}}]}
 *   window.__pre.locate('航行计划表') → 返回含关键字的 frame 路径数组（按层递进）
 *   window.__pre.isLoginPage()    → true 表示掉登录，需重登
 */
(function () {
  if (window.__pre) return;

  const LOGIN_HINTS = ['用户名', '密码', '验证码', '登 录', '登录'];
  const FORM_HINTS = ['航行计划表', '航次指令', '航次计划', '风险评估', '人员培训'];

  function isLoginPage(doc) {
    try {
      const t = (doc.body && doc.body.innerText) || '';
      return LOGIN_HINTS.some(h => t.includes(h)) && t.length < 400;
    } catch (e) { return false; }
  }

  function scanDoc(doc, depth, path, out) {
    out.frames.push({ path, url: doc.location && doc.location.href, title: doc.title });
    const t = (doc.body && doc.body.innerText) || '';
    out.text = (out.text + ' ' + t.slice(0, 3000));
    out.has = out.has || {};
    FORM_HINTS.forEach(h => { if (t.includes(h)) out.has[h] = true; });
    const ifr = doc.querySelectorAll('iframe');
    ifr.forEach((f, i) => {
      let d = null;
      try { d = f.contentDocument; } catch (e) { d = null; }
      if (!d) { out.frames.push({ path: path + '/f' + i, url: f.src, note: 'cross-origin 或未加载' }); return; }
      if (depth < 4) scanDoc(d, depth + 1, path + '/f' + i, out);
    });
  }

  function check() {
    const out = { frames: [], text: '', has: {} };
    scanDoc(document, 0, 'L0', out);
    const login = isLoginPage(document);
    return {
      loggedIn: !login,
      needRelogin: login,
      url: location.href,
      textHead: out.text.replace(/\s+/g, ' ').trim().slice(0, 200),
      hits: out.has,
      frames: out.frames
    };
  }

  function locate(keyword) {
    const found = [];
    function walk(doc, depth, path) {
      const t = (doc.body && doc.body.innerText) || '';
      if (t.includes(keyword)) found.push({ path, depth, url: doc.location && doc.location.href });
      doc.querySelectorAll('iframe').forEach((f, i) => {
        let d = null; try { d = f.contentDocument; } catch (e) { d = null; }
        if (d && depth < 4) walk(d, depth + 1, path + '/f' + i);
      });
    }
    walk(document, 0, 'L0');
    return found;
  }

  /* 自愈：页面崩/白屏后重新绑定最内层业务 frame，返回其路径 */
  function rebind(keyword) {
    const hits = locate(keyword || '航次计划');
    if (!hits.length) return { ok: false, msg: '未找到业务 frame，可能已跳登录页', needRelogin: isLoginPage(document) };
    const deepest = hits.sort((a, b) => b.depth - a.depth)[0];
    return { ok: true, path: deepest.path, depth: deepest.depth, url: deepest.url };
  }

  window.__pre = { check, locate, rebind, isLoginPage };
  return 'ok';
})();
