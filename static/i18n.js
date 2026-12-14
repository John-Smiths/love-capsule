"use strict";

const CapsuleLocale = (() => {
  const catalogs = CapsuleCatalog;
  const locales = Object.keys(catalogs);
  const translated = catalogs.en.ui;

  function read(key) {
    try { return localStorage.getItem("capsule." + key); }
    catch { return null; }
  }

  function write(key, value) {
    try { localStorage.setItem("capsule." + key, value); }
    catch { /* Preferences still work during this visit. */ }
  }

  function browserLanguage() {
    for (const language of navigator.languages) {
      const tag = language.toLowerCase();
      if (/^zh-(hant|tw|hk|mo)(-|$)/.test(tag)) return "zh-TW";
      const base = tag.split("-")[0];
      const supported = locales.find((option) => option.split("-")[0] === base);
      if (supported) return supported;
    }
    return "en";
  }

  const initial = read("language");
  let locale = locales.includes(initial) ? initial : browserLanguage();
  const menu = document.getElementById("language");
  for (const code of locales) {
    const option = document.createElement("option");
    option.value = code;
    option.lang = code;
    option.dir = catalogs[code].dir;
    option.textContent = catalogs[code].name;
    menu.append(option);
  }

  function t(key, values = {}) {
    const template = catalogs[locale].ui[key] || translated[key] || key;
    return template.replace(/\{(\w+)\}/g, (token, name) => Object.hasOwn(values, name) ? values[name] : token);
  }

  // Capture the static shell. User-authored text stays in its original language.
  const shell = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const text = walker.currentNode;
    const value = text.data.trim();
    if (Object.hasOwn(translated, value)) {
      shell.push(() => { text.data = text.data.replace(text.data.trim(), t(value)); });
    }
  }
  for (const element of document.querySelectorAll("[aria-label], [placeholder]")) {
    for (const attribute of ["aria-label", "placeholder"]) {
      const value = element.getAttribute(attribute);
      if (Object.hasOwn(translated, value)) shell.push(() => element.setAttribute(attribute, t(value)));
    }
  }

  function setLanguage(value) {
    if (locales.includes(value)) locale = value;
    document.documentElement.lang = locale;
    document.documentElement.dir = catalogs[locale].dir;
    document.title = t("恋爱时间胶囊");
    menu.value = locale;
    for (const update of shell) update();
  }

  function apiError(value, status) {
    if (Object.hasOwn(translated, value)) return t(value);
    return t(status === 413 ? "文件太大，请减少照片大小。" : "请求失败，请稍后再试。");
  }

  return { t, read, write, setLanguage, apiError, get locale() { return locale; } };
})();

