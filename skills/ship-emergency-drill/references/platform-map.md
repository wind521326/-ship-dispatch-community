# 平台定位手册（hytx.cjris.com.cn:8085）

## iframe 结构

顶层是 `webpages/Main.html`；业务菜单在 `iframe[0]`（可用 `document.querySelectorAll('iframe')[0].contentDocument` 取菜单）。

进入 8 应急准备 → 船舶训练后，页面框架为：

```
Main.html
└─ iframe0: webpages/YJXLYX/CBXLZXList.html   （页签容器）
   ├─ iframe0: webpages/YJXLYX/cbxlzxlist.html （船舶训练实施 列表）
   └─ iframe1 / iframe2: about:blank
```

演习：`CBYXJHSSList.html` → `cbyxjhlist.html`（年计划）/ `cbyxzxlist.html`（船舶演习实施）。

**snapshot 只覆盖顶层**，业务元素必须递归 frames 定位。推荐写法：

```js
(function(){
function find(win, urlKey){
  for(var i=0;i<win.frames.length;i++){
    var w=win.frames[i];
    try{
      if(w.location.href.indexOf(urlKey)>=0) return w.document;
    }catch(e){}
    var r=find(w,urlKey); if(r) return r;
  }
  return null;
}
var d=find(window,'cbxlzxlist');   // 或 'cbyxzxlist'
return d? 'ok' : 'nf';
})()
```

- `bu.js()` 传函数表达式时必须**包成 IIFE** 并以 `return` 结尾，否则报 `Illegal return statement`。
- 弹窗表单 iframe：`webpages/TemplateHtmls/yjxlcbzx/def/dopage.html?xlid=<记录id>&do=&r=...`（演习为 yjxlcbzx 同类路径），用 `find(window,'dopage.html')` 取。
- 点击用 `element.click()`；坐标点击 `bu.click_xy(x,y)` 传的是 1280×960 视口归一化后的像素换算（`x/1280*1000`）。

## 字段 id

训练（dopage）：

| 字段 | id |
|---|---|
| 训练日期 | `xlrqdate` |
| 训练方法 | `tx_xlff` |
| 训练地点 | `tx_xldd` |
| 参加人员 | `tax_xlcjry` |
| 训练记录 | `tax_xljl` |
| 训练评价 | `tax_xlpj` |
| 评价日期 | `xlpjrqdate` |

演习（dopage）：

| 字段 | id |
|---|---|
| 演习日期 | `yxrqdate` |
| 演习形式 | `tx_yxxs` |
| 演习地点 | `tx_yxdd` |
| 参加人员 | `tax_yxcjry` |
| 演习过程 | `tax_yxgc` |
| 记录日期 | `yxjlrqdate` |
| 演习评价 | `tax_yxpj` |
| 评价日期 | `yxpjrqdate` |

赋值一律 `e.value=v; e.dispatchEvent(new Event('input',{bubbles:true})); e.dispatchEvent(new Event('change',{bubbles:true}))`。

## 按钮名

- 列表行操作：训练 `记录 / 回退 / 终止 / 评价 / 作废 / 查看 / 编辑 / 删除`；演习 `过程记录 / 回退 / 终止 / 评价 / 作废 / 查看 / 编辑 / 删除`。
- 弹窗内：`保存`、`提交`、`评价`、`开启演习`、`取消`；`img.close_tc` 为关闭图。
- 提交确认弹层：`.layui-layer-btn0` 是"确定"，`.layui-layer-btn1` 是"取消"，在 dopage iframe 内查找。
- 列表按钮：`查询 / 新增 / 导出pdf`；分页 `.layui-laypage-skip input` + `.layui-laypage-btn`。

## 已知坑

- 弹窗用右上角 X 关闭不保存数据；改完必须点"保存"。
- {{船长}}侧列表是缓存快照，{{大副}}提交后要点一次"查询"刷新才会出现"评价"。
- 行序号会随状态/排序变化，定位行要用"项目名 + 状态"文本匹配，不要依赖序号。
- 两个账号各占一个标签页，切换用 `bu.switch_tab(targetId)`；tab 曾整页丢失，需重新登录。
- 平台船端账号看不到"登录日志"，出口 IP 只能在管理员后台查。
