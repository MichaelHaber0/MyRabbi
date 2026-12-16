# ruff: noqa: E501
"""Static assets served from memory (no files, no CDN, no external requests)."""

from __future__ import annotations

CSS = """\
:root{--bg:#f6f7f9;--fg:#15202b;--muted:#4a5663;--card:#fff;--line:#c9d1d9;--accent:#0b5cad;
--accent-fg:#fff;--warn-bg:#fff4d6;--warn-line:#b7791f;--warn-fg:#4a3200;--ok-bg:#e3f6e8;
--ok-line:#2f855a;--ok-fg:#14432a;--bad-bg:#fde8e8;--bad-line:#c53030;--bad-fg:#5a1111;
--demo:#6b21a8;--radius:8px;--gap:1rem}
*{box-sizing:border-box}
html{font-size:100%}
body{margin:0;background:var(--bg);color:var(--fg);font-family:system-ui,-apple-system,"Segoe UI",
Roboto,"Noto Sans","Noto Sans Hebrew","Arial Hebrew",Arial,sans-serif;line-height:1.55;font-size:1.0625rem}
a{color:var(--accent)}
a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,
[role=tab]:focus-visible,summary:focus-visible{outline:3px solid #ff9f1c;outline-offset:2px}
.skip{position:absolute;inset-inline-start:-999px;top:0;background:#000;color:#fff;padding:.5rem 1rem;z-index:10}
.skip:focus{inset-inline-start:0}
header.top{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem 1rem;padding:.6rem 1rem;
background:#102a43;color:#fff}
header.top a{color:#fff}
header.top .brand{font-weight:700;font-size:1.15rem;text-decoration:none}
header.top nav{display:flex;flex-wrap:wrap;gap:.25rem 1rem;flex:1}
header.top .who{display:flex;flex-wrap:wrap;gap:.5rem;align-items:center}
header.top form{display:inline}
main{max-width:70rem;margin:0 auto;padding:1rem}
main:focus{outline:none}
h1{font-size:1.6rem;margin:.4rem 0 1rem}
h2{font-size:1.25rem;margin:1.6rem 0 .6rem;border-bottom:2px solid var(--line);padding-bottom:.25rem}
h3{font-size:1.05rem;margin:1rem 0 .4rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:1rem;
margin:.75rem 0}
.banner{border:2px solid var(--warn-line);background:var(--warn-bg);color:var(--warn-fg);
border-radius:var(--radius);padding:.7rem 1rem;margin:.75rem 0;font-weight:600}
.banner.demo{border-color:var(--demo);background:#f3e8ff;color:#3b0764}
.banner.ok{border-color:var(--ok-line);background:var(--ok-bg);color:var(--ok-fg)}
.banner.bad{border-color:var(--bad-line);background:var(--bad-bg);color:var(--bad-fg)}
.banner small{display:block;font-weight:400}
.chip{display:inline-block;border-radius:999px;padding:.05rem .65rem;font-size:.85rem;font-weight:600;
border:1px solid var(--line);background:#eef2f6;margin-inline-end:.35rem}
.chip.draft{background:var(--warn-bg);border-color:var(--warn-line);color:var(--warn-fg)}
.chip.ok{background:var(--ok-bg);border-color:var(--ok-line);color:var(--ok-fg)}
.chip.bad{background:var(--bad-bg);border-color:var(--bad-line);color:var(--bad-fg)}
.chip.demo{background:#f3e8ff;border-color:var(--demo);color:#3b0764}
table.list{width:100%;border-collapse:collapse;background:var(--card)}
table.list th,table.list td{padding:.55rem .6rem;border-bottom:1px solid var(--line);text-align:start;
vertical-align:top}
table.list th{background:#eaeff4}
.source{margin:.5rem 0;padding:.75rem 1rem;border-inline-start:6px solid #94a3b8;background:#f1f5f9;
white-space:pre-wrap;overflow-wrap:anywhere;font-family:"Noto Serif","Noto Serif Hebrew",Georgia,serif}
.untrusted{font-size:.85rem;font-weight:700;color:var(--bad-fg);text-transform:uppercase;letter-spacing:.03em}
.drafttext{white-space:pre-wrap;overflow-wrap:anywhere;border-inline-start:6px solid var(--warn-line);
padding:.5rem 1rem;background:#fffbea}
.meta{color:var(--muted);font-size:.92rem}
dl.kv{display:grid;grid-template-columns:max-content 1fr;gap:.25rem 1rem;margin:0}
dl.kv dt{font-weight:600}
dl.kv dd{margin:0;overflow-wrap:anywhere}
label{display:block;font-weight:600;margin:.8rem 0 .2rem}
label.inline{display:inline;font-weight:400}
input[type=text],input[type=password],select,textarea{width:100%;padding:.55rem .6rem;border:1px solid #6b7785;
border-radius:6px;font:inherit;background:#fff;color:inherit}
textarea{min-height:6rem}
textarea.tall{min-height:11rem}
.hint{font-size:.9rem;color:var(--muted);margin:.1rem 0 0}
button,.btn{font:inherit;font-weight:600;padding:.6rem 1.1rem;border-radius:6px;border:2px solid var(--accent);
background:var(--accent);color:var(--accent-fg);cursor:pointer;text-decoration:none;display:inline-block}
button.secondary,.btn.secondary{background:#fff;color:var(--accent)}
button.danger{background:var(--bad-line);border-color:var(--bad-line)}
button:disabled{opacity:.6;cursor:not-allowed}
.tabs{display:flex;flex-wrap:wrap;gap:.4rem;margin:.5rem 0}
.tabs [role=tab]{background:#fff;color:var(--accent)}
.tabs [role=tab][aria-selected=true]{background:var(--accent);color:var(--accent-fg)}
html.js .panel[hidden]{display:none}
.filters{display:flex;flex-wrap:wrap;gap:.5rem 1rem;align-items:end}
.filters div{min-width:10rem;flex:1}
.errors{border:2px solid var(--bad-line);background:var(--bad-bg);color:var(--bad-fg);padding:.7rem 1rem;
border-radius:var(--radius);margin:.75rem 0}
.errors ul{margin:.3rem 0 0;padding-inline-start:1.2rem}
.field-error{color:var(--bad-fg);font-weight:600;margin:.15rem 0 0}
fieldset{border:1px solid var(--line);border-radius:var(--radius);margin:.8rem 0;padding:.5rem 1rem 1rem}
legend{font-weight:700;padding:0 .4rem}
.evidence{border:1px solid var(--line);border-radius:var(--radius);padding:.6rem .8rem;margin:.6rem 0;
background:#fcfcfd}
footer{max-width:70rem;margin:2rem auto;padding:0 1rem;color:var(--muted);font-size:.9rem}
.login{max-width:30rem;margin:2rem auto}
.countdown{font-variant-numeric:tabular-nums}
@media (max-width:640px){
 body{font-size:1rem}
 main{padding:.6rem}
 table.list thead{position:absolute;inset-inline-start:-9999px}
 table.list tr{display:block;margin:.6rem 0;border:1px solid var(--line);border-radius:var(--radius);
 background:var(--card)}
 table.list td{display:block;border:none;padding:.3rem .7rem}
 table.list td::before{content:attr(data-label) ": ";font-weight:700;color:var(--muted)}
 dl.kv{grid-template-columns:1fr}
 .filters div{min-width:100%}
 button,.btn{width:100%;text-align:center;margin:.25rem 0}
 header.top nav{flex-basis:100%}
}
@media (prefers-reduced-motion:reduce){*{scroll-behavior:auto!important;transition:none!important}}
"""

JS = """\
(function(){
'use strict';
document.documentElement.classList.add('js');
// Action tabs: progressive enhancement (without JS every panel is simply shown in sequence).
document.querySelectorAll('[data-tabs]').forEach(function(root){
  var tabs=Array.prototype.slice.call(root.querySelectorAll('[role=tab]'));
  var panels=Array.prototype.slice.call(document.querySelectorAll('[data-panel]'));
  function select(id,focus){
    tabs.forEach(function(t){var on=t.getAttribute('data-target')===id;
      t.setAttribute('aria-selected',on?'true':'false');t.tabIndex=on?0:-1;if(on&&focus){t.focus();}});
    panels.forEach(function(p){p.hidden=p.getAttribute('data-panel')!==id;});
  }
  tabs.forEach(function(t,i){
    t.addEventListener('click',function(){select(t.getAttribute('data-target'),false);});
    t.addEventListener('keydown',function(ev){
      var n=null;
      if(ev.key==='ArrowRight'||ev.key==='ArrowDown'){n=tabs[(i+1)%tabs.length];}
      if(ev.key==='ArrowLeft'||ev.key==='ArrowUp'){n=tabs[(i-1+tabs.length)%tabs.length];}
      if(n){ev.preventDefault();select(n.getAttribute('data-target'),true);}
    });
  });
  var first=root.getAttribute('data-initial')||tabs[0].getAttribute('data-target');
  if(window.location.hash&&root.querySelector('[data-target="'+CSS.escape(window.location.hash.slice(1))+'"]')){
    first=window.location.hash.slice(1);}
  select(first,false);
});
// Idle-timeout countdown: purely informational, the server enforces the timeout.
var cd=document.querySelector('[data-idle-seconds]');
if(cd){
  var left=parseInt(cd.getAttribute('data-idle-seconds'),10);
  var out=cd.querySelector('.countdown');
  var tick=function(){
    if(left<=0){window.location.href='/login';return;}
    if(out){out.textContent=Math.floor(left/60)+':'+('0'+(left%60)).slice(-2);}
    left-=1;
  };
  tick();window.setInterval(tick,1000);
}
// Prevent double submission of signing forms.
document.querySelectorAll('form[data-once]').forEach(function(f){
  f.addEventListener('submit',function(){
    f.querySelectorAll('button[type=submit]').forEach(function(b){
      window.setTimeout(function(){b.disabled=true;},0);});
  });
});
// Copy a selected passage excerpt into a quote field.
document.querySelectorAll('[data-use-selection]').forEach(function(btn){
  btn.addEventListener('click',function(){
    var sel=String(window.getSelection?window.getSelection():'').trim();
    var target=document.getElementById(btn.getAttribute('data-use-selection'));
    if(sel&&target){target.value=sel;target.focus();}
  });
});
})();
"""
