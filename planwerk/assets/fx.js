(function () {
  if (window.__nmmPlanwerkFx) { return; }
  window.__nmmPlanwerkFx = true;
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function fmt(v, f) {
    if (f === 'pct') { return v.toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' %'; }
    if (f === 'dec') { return v.toLocaleString('de-DE', { minimumFractionDigits: 1, maximumFractionDigits: 1 }); }
    return Math.round(v).toLocaleString('de-DE');
  }
  function count(el) {
    el.setAttribute('data-done', '1');
    var to = parseFloat(el.getAttribute('data-to')) || 0, f = el.getAttribute('data-fmt') || 'int';
    if (reduce) { el.textContent = fmt(to, f); return; }
    var t0 = performance.now();
    function step(t) {
      var p = Math.min(1, (t - t0) / 1100), e = 1 - Math.pow(1 - p, 4);
      el.textContent = fmt(to * e, f);
      if (p !== 1) { requestAnimationFrame(step); }
    }
    requestAnimationFrame(step);
  }
  function scan() { document.querySelectorAll('.cnt[data-to]:not([data-done])').forEach(count); }
  new MutationObserver(scan).observe(document.body, { childList: true, subtree: true });
  scan();
})();
