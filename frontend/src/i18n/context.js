import { createContext, useContext } from "react";

export const I18nContext = createContext({
  lang: "en",
  dir: "ltr",
  setLang: () => {},
  t: (key) => key,
});

/** { lang, dir, setLang, t } — t("home.search", { count: 3 }) */
export const useI18n = () => useContext(I18nContext);
