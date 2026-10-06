import { createContext, useContext, useState, useEffect } from "react";

const ThemeContext = createContext(null);

// Keep this in sync with the inline script in index.html, which sets the
// class synchronously before React mounts (avoids a flash of the wrong
// theme on load — see index.html for why that has to happen there and
// not here).
const STORAGE_KEY = "farmora_theme";

function applyTheme(theme) {
  document.documentElement.classList.toggle("dark", theme === "dark");
}

export function ThemeProvider({ children }) {
  const [theme, setTheme] = useState(
    () => localStorage.getItem(STORAGE_KEY) || (document.documentElement.classList.contains("dark") ? "dark" : "light")
  );

  useEffect(() => {
    applyTheme(theme);
    localStorage.setItem(STORAGE_KEY, theme);
  }, [theme]);

  const toggleTheme = () => setTheme((t) => (t === "dark" ? "light" : "dark"));

  return <ThemeContext.Provider value={{ theme, toggleTheme }}>{children}</ThemeContext.Provider>;
}

export const useTheme = () => useContext(ThemeContext);
