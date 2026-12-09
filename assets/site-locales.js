/* Fill the homepage language picker with the full published locale catalog.
   Built pages get a server-rendered .v4-language-picker and remove this
   container, so this file becomes a safe no-op there. */
(function () {
  var LOCALES = [
    { code: "zh-CN", name: "简体中文", prefix: "" },
    { code: "en", name: "English", prefix: "en" },
    { code: "zh-TW", name: "繁體中文", prefix: "zh-tw" },
    { code: "ja", name: "日本語", prefix: "ja" },
    { code: "ko", name: "한국어", prefix: "ko" },
    { code: "ru", name: "Русский", prefix: "ru" },
    { code: "de", name: "Deutsch", prefix: "de" },
    { code: "fr", name: "Français", prefix: "fr" },
    { code: "es", name: "Español", prefix: "es" },
    { code: "pt-BR", name: "Português (Brasil)", prefix: "pt-br" },
    { code: "vi", name: "Tiếng Việt", prefix: "vi" },
    { code: "id", name: "Bahasa Indonesia", prefix: "id" },
    { code: "th", name: "ไทย", prefix: "th" },
    { code: "tr", name: "Türkçe", prefix: "tr" },
    { code: "ar", name: "العربية", prefix: "ar" },
    { code: "hi", name: "हिन्दी", prefix: "hi" },
    { code: "pl", name: "Polski", prefix: "pl" },
    { code: "it", name: "Italiano", prefix: "it" },
    { code: "uk", name: "Українська", prefix: "uk" },
    { code: "nl", name: "Nederlands", prefix: "nl" },
    { code: "ms", name: "Bahasa Melayu", prefix: "ms" },
    { code: "fil", name: "Filipino", prefix: "fil" },
    { code: "sv", name: "Svenska", prefix: "sv" },
    { code: "cs", name: "Čeština", prefix: "cs" },
    { code: "ro", name: "Română", prefix: "ro" },
    { code: "hu", name: "Magyar", prefix: "hu" },
    { code: "el", name: "Ελληνικά", prefix: "el" },
    { code: "he", name: "עברית", prefix: "he" },
    { code: "fa", name: "فارسی", prefix: "fa" },
    { code: "bn", name: "বাংলা", prefix: "bn" }
  ];

  function currentLocale() {
    return document.documentElement.dataset.lang || document.documentElement.lang || "zh-CN";
  }

  function targetHref(prefix) {
    return prefix ? "/" + prefix + "/" : "/";
  }

  function render() {
    var picker = document.getElementById("site-locale-picker");
    if (!picker) return;
    var current = currentLocale();
    var active = null;
    var i;
    for (i = 0; i < LOCALES.length; i++) {
      if (LOCALES[i].code === current) active = LOCALES[i];
    }
    var label = document.getElementById("site-locale-current");
    if (label) label.textContent = active ? active.name : LOCALES[0].name;
    var menu = document.getElementById("site-locale-menu");
    if (!menu) return;
    menu.textContent = "";
    for (i = 0; i < LOCALES.length; i++) {
      var locale = LOCALES[i];
      var link = document.createElement("a");
      link.href = targetHref(locale.prefix);
      link.hreflang = locale.code;
      link.lang = locale.code;
      link.setAttribute("data-site-locale", locale.code);
      if (locale.code === current) link.setAttribute("aria-current", "page");
      link.textContent = locale.name;
      menu.appendChild(link);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", render);
  } else {
    render();
  }
})();
