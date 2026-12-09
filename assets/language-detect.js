/* Only the neutral homepage auto-selects a locale. All explicit URLs stay stable. */
(function () {
  'use strict';
  const key = 'cpp2il.locale.v1';
  const normalize = value => String(value || '').trim().replace(/_/g, '-').toLowerCase();
  const available = new Map();
  document.querySelectorAll('link[rel="alternate"][hreflang]').forEach(link => {
    const code = normalize(link.hreflang);
    if (code === 'x-default') return;
    try {
      const dest = new URL(link.href, location.href);
      // Canonical links may have a different origin in local previews. Only use their path.
      if (dest.hostname === 'cpp2il.com' || dest.origin === location.origin) available.set(code, dest.pathname);
    } catch (_) {}
  });
  function match(value) {
    const code = normalize(value);
    if (available.has(code)) return code;
    if (code === 'zh' || code.startsWith('zh-')) {
      const traditional = /(?:^|-)(hant|tw|hk|mo)(?:-|$)/.test(code);
      const simplified = /(?:^|-)(hans|cn|sg)(?:-|$)/.test(code);
      if (traditional && !simplified && available.has('zh-tw')) return 'zh-tw';
      if (available.has('zh-cn')) return 'zh-cn';
    }
    const base = code.split('-')[0];
    if (available.has(base)) return base;
    if (base === 'pt' && available.has('pt-br')) return 'pt-br';
    if (base === 'tl' && available.has('fil')) return 'fil';
    return null;
  }
  function remember(code) { try { localStorage.setItem(key, code); } catch (_) {} }
  function saved() { try { return localStorage.getItem(key); } catch (_) { return null; } }
  document.addEventListener('click', function (event) {
    const link = event.target.closest && event.target.closest('.v4-language-picker a[data-site-locale]');
    if (link) remember(normalize(link.dataset.siteLocale));
  });
  if (!['/', '/index.html'].includes(location.pathname)) return;
  const current = new URL(location.href);
  const requested = current.searchParams.get('lang');
  const explicit = requested ? match(requested) : null;
  if (explicit) remember(explicit);
  const browser = Array.from(navigator.languages || []).concat(navigator.language || '');
  const selected = explicit || match(saved()) || browser.map(match).find(Boolean) || match('en') || match('zh-CN');
  if (!selected || !available.has(selected)) return;
  if (explicit) current.searchParams.delete('lang');
  current.pathname = available.get(selected);
  if (current.pathname !== location.pathname && !(current.pathname === '/' && location.pathname === '/index.html')) {
    location.replace(current.pathname + current.search + current.hash);
  } else if (explicit && current.href !== location.href) {
    try { history.replaceState(history.state, '', current.pathname + current.search + current.hash); } catch (_) {}
  }
})();
