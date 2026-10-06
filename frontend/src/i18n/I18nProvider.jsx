import { useCallback, useEffect, useMemo, useState } from "react";
import { I18nContext } from "./context";
import en from "./en";
import ur from "./ur";

const DICTIONARIES = { en, ur };
const RTL = new Set(["ur"]);
const STORAGE_KEY = "farmora_lang";

function readStoredLang() {
  // ?lang=ur in a link (e.g. one shared in a WhatsApp group) wins, and is
  // remembered like a choice made with the header toggle.
  const fromUrl = new URLSearchParams(window.location.search).get("lang");
  if (fromUrl in DICTIONARIES) {
    try {
      localStorage.setItem(STORAGE_KEY, fromUrl);
    } catch {
      // private mode
    }
    return fromUrl;
  }
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    return stored in DICTIONARIES ? stored : "en";
  } catch {
    return "en";
  }
}

/**
 * Language + text direction for the whole app. Strings live in en.js /
 * ur.js under dotted keys; a key missing from Urdu falls back to English,
 * so untranslated screens still read correctly instead of showing keys.
 */
export default function I18nProvider({ children }) {
  const [lang, setLangState] = useState(readStoredLang);
  const dir = RTL.has(lang) ? "rtl" : "ltr";

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = dir;
  }, [lang, dir]);

  const setLang = useCallback((next) => {
    setLangState(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // private mode — the choice just won't persist
    }
  }, []);

  const t = useCallback(
    (key, vars) => {
      let text = DICTIONARIES[lang][key] ?? en[key] ?? key;
      if (vars) {
        Object.entries(vars).forEach(([name, value]) => {
          text = text.replaceAll(`{${name}}`, value);
        });
      }
      return text;
    },
    [lang]
  );

  const value = useMemo(() => ({ lang, dir, setLang, t }), [lang, dir, setLang, t]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}
