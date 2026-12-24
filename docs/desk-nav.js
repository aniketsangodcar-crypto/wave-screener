/* One menu across every tool, plus when the shared data was last pulled. */
(() => {
  const base = new URL('.', document.currentScript.src).href;
  const here = location.href.split(/[?#]/)[0].replace(/index\.html$/, '');
  const links = [['unified/', 'Desk'], ['', 'Wave'], ['darvas/', 'Darvas'], ['ticker/', 'Ticker'], ['value/', 'Value'],
    ['daily/', 'Daily'], ['radar/', 'Radar'], ['grok/', 'Grok']];
  const cur = links.filter(([p]) => here.startsWith(base + p)).sort((a, b) => b[0].length - a[0].length)[0];
  const bar = document.createElement('nav');
  bar.id = 'desk-nav'; bar.setAttribute('aria-label', 'All tools');
  bar.innerHTML = `<style>
#desk-nav{all:initial;display:flex;gap:2px;align-items:center;overflow-x:auto;scrollbar-width:none;background:#14171a;padding:0 10px;
font:500 14px/1 system-ui,sans-serif;position:relative;z-index:50}
#desk-nav::-webkit-scrollbar{display:none}
#desk-nav a{all:unset;cursor:pointer;color:#c3c9ce;padding:14px 10px;white-space:nowrap;border-bottom:2px solid transparent}
#desk-nav a:hover{color:#fff}#desk-nav a:focus-visible{outline:2px solid #8ab4ff;outline-offset:-3px}
#desk-nav a[aria-current]{color:#fff;border-color:#f2b84b}
#desk-nav span{margin-left:auto;padding-left:14px;color:#98a1a8;white-space:nowrap;font-size:12px}</style>` +
    links.map(l => `<a href="${base}${l[0]}"${l === cur ? ' aria-current="page"' : ''}>${l[1]}</a>`).join('') + '<span></span>';
  document.body.prepend(bar);
  const on = bar.querySelector('[aria-current]');
  if (on) bar.scrollLeft = on.offsetLeft - 60;
  fetch(base + 'status.json?v=' + Date.now()).then(r => r.json()).then(s => {
    const failed = Object.values(s.tools || {}).filter(t => !t.ok).map(t => t.title);
    const at = s.pull && s.pull.at ? new Date(s.pull.at).toLocaleString('en-IN', {timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit'}) : 'not yet';
    bar.querySelector('span').textContent = 'Data ' + at + (failed.length ? ' · failed: ' + failed.join(', ') : '');
  }).catch(() => {});
})();
