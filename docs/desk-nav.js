/* One menu across every tool, plus when the shared data was last pulled. Lives in a shadow root outside <body>, so
   page styles and margins cannot change it. */
(() => {
  const base = new URL('.', document.currentScript.src).href;
  const here = location.href.split(/[?#]/)[0].replace(/index\.html$/, '');
  const links = [['unified/', 'Desk'], ['', 'Wave'], ['darvas/', 'Darvas'], ['ticker/', 'Ticker'], ['value/', 'Value'],
    ['daily/', 'Daily'], ['radar/', 'Radar'], ['grok/', 'Grok']];
  const cur = links.filter(([p]) => here.startsWith(base + p)).sort((a, b) => b[0].length - a[0].length)[0];
  const host = document.createElement('div');
  host.id = 'desk-nav'; host.style.cssText = 'all:initial;display:block';
  const bar = host.attachShadow({mode: 'open'});
  bar.innerHTML = `<style>
nav{display:flex;gap:2px;align-items:center;overflow-x:auto;scrollbar-width:none;background:#14171a;padding:0 10px;font:500 14px/1 system-ui,sans-serif}
nav::-webkit-scrollbar{display:none}
a{color:#c3c9ce;text-decoration:none;padding:14px 10px;white-space:nowrap;border-bottom:2px solid transparent}
a:hover{color:#fff}a:focus-visible{outline:2px solid #8ab4ff;outline-offset:-3px}
a[aria-current]{color:#fff;border-color:#f2b84b}
span{margin-left:auto;padding-left:14px;color:#98a1a8;white-space:nowrap;font-size:12px}
@media print{nav{display:none}}</style><nav aria-label="All tools">` +
    links.map(l => `<a href="${base}${l[0]}"${l === cur ? ' aria-current="page"' : ''}>${l[1]}</a>`).join('') + '<span></span></nav>';
  document.documentElement.insertBefore(host, document.body);
  const on = bar.querySelector('[aria-current]');
  if (on) bar.querySelector('nav').scrollLeft = on.offsetLeft - 60;
  fetch(base + 'status.json?v=' + Date.now()).then(r => r.json()).then(s => {
    const failed = Object.values(s.tools || {}).filter(t => !t.ok).map(t => t.title);
    const at = s.pull && s.pull.at ? new Date(s.pull.at).toLocaleString('en-IN', {timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit'}) : 'not yet';
    bar.querySelector('span').textContent = 'Data ' + at + (failed.length ? ' · failed: ' + failed.join(', ') : '');
  }).catch(() => {});
})();
