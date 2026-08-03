import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export type ThemeMode = "light" | "dark";

type ThemeContextValue = {
  theme: ThemeMode;
  setTheme: (mode: ThemeMode) => void;
  toggleTheme: () => void;
};

const STORAGE_KEY = "hrai-nexus-theme";

const ThemeContext = createContext<ThemeContextValue | null>(null);

function readStoredTheme(): ThemeMode {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw === "dark" || raw === "light") return raw;
    const legacy = localStorage.getItem("hr-analytics-theme");
    if (legacy === "dark" || legacy === "light") return legacy;
  } catch {
    /* ignore */
  }
  return "dark";
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemeMode>(() =>
    typeof window === "undefined" ? "dark" : readStoredTheme(),
  );

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem(STORAGE_KEY, theme);
    } catch {
      /* ignore */
    }
  }, [theme]);

  const setTheme = useCallback((mode: ThemeMode) => setThemeState(mode), []);
  const toggleTheme = useCallback(
    () => setThemeState((prev) => (prev === "light" ? "dark" : "light")),
    [],
  );

  const value = useMemo(() => ({ theme, setTheme, toggleTheme }), [theme, setTheme, toggleTheme]);

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used within ThemeProvider");
  return ctx;
}

/** Colors for Recharts that follow the active theme. */
export function useChartPalette() {
  const { theme } = useTheme();
  return useMemo(
    () =>
      theme === "dark"
        ? {
            axis: "rgba(232, 238, 249, 0.65)",
            grid: "rgba(59, 130, 246, 0.12)",
            accent: "#3b82f6",
            secondary: "#f59e0b",
            danger: "#ef4444",
            success: "#10b981",
            blue: "#60a5fa",
            muted: "#8b9bb4",
          }
        : {
            axis: "#64748b",
            grid: "rgba(15, 23, 42, 0.08)",
            accent: "#2563eb",
            secondary: "#d97706",
            danger: "#dc2626",
            success: "#059669",
            blue: "#3b82f6",
            muted: "#64748b",
          },
    [theme],
  );
}
