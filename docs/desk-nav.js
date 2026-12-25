/* The separate tool pages are now one page. Any old address goes there, straight to the stock when it names one. */
(() => {
  const s = new URLSearchParams(location.search).get('s') || new URLSearchParams(location.search).get('symbol');
  location.replace(new URL('./', document.currentScript.src).href + (s ? '#' + encodeURIComponent(s.toUpperCase().replace('.NS', '')) : ''));
})();
