import en from './en';
import te from './te';
import hi from './hi';

export const LANG_STORAGE_KEY = 'rk_ui_language';

export const SUPPORTED_LANGUAGES = [
  { code: 'en', label: 'English', native: 'English' },
  { code: 'te', label: 'Telugu', native: 'తెలుగు' },
  { code: 'hi', label: 'Hindi', native: 'हिंदी' },
];

export const DICTIONARIES = { en, te, hi };

export function normalizeLanguage(lang) {
  if (lang === 'te' || lang === 'hi' || lang === 'en') return lang;
  if (lang === 'tenglish') return 'te';
  return 'en';
}

export function getSavedLanguage() {
  try {
    return normalizeLanguage(localStorage.getItem(LANG_STORAGE_KEY) || 'en');
  } catch {
    return 'en';
  }
}

export function saveLanguage(lang) {
  const code = normalizeLanguage(lang);
  try {
    localStorage.setItem(LANG_STORAGE_KEY, code);
  } catch {
    // ignore storage quota
  }
  return code;
}

export function translate(lang, key, vars = {}) {
  const code = normalizeLanguage(lang);
  const dict = DICTIONARIES[code] || en;
  const parts = key.split('.');
  let val = dict;
  for (const p of parts) {
    if (val && typeof val === 'object' && p in val) val = val[p];
    else {
      val = undefined;
      break;
    }
  }
  if (val === undefined) {
    let fallback = en;
    for (const p of parts) {
      if (fallback && typeof fallback === 'object' && p in fallback) fallback = fallback[p];
      else {
        fallback = key;
        break;
      }
    }
    val = fallback;
  }
  if (typeof val !== 'string') return String(val ?? key);
  return val.replace(/\{(\w+)\}/g, (_, k) => (k in vars ? String(vars[k]) : `{${k}}`));
}

export function translateStatus(lang, status) {
  if (!status) return status;
  const code = normalizeLanguage(lang);
  const statuses = (DICTIONARIES[code] && DICTIONARIES[code].statuses) || en.statuses;
  return statuses[status] || status;
}
