"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, ReactNode } from "react";
import { usePathname } from "next/navigation";

export type ThemePreference = "system" | "light" | "dark";
export type ResolvedTheme = "light" | "dark";
export type AccentPreset = "violet" | "electric-blue" | "emerald" | "rose" | "cyan" | "amber" | "custom";
export type GlowIntensity = "off" | "subtle" | "medium" | "strong";

export type AccentOption = {
  id: Exclude<AccentPreset, "custom">;
  label: string;
  hex: string;
  hoverHex: string;
  textDark: string;
  textLight: string;
};

export const ACCENT_PRESETS: AccentOption[] = [
  { id: "violet", label: "Violet", hex: "#8B5CF6", hoverHex: "#7C3AED", textDark: "#A78BFA", textLight: "#7C3AED" },
  { id: "electric-blue", label: "Electric Blue", hex: "#3B82F6", hoverHex: "#2563EB", textDark: "#60A5FA", textLight: "#1D4ED8" },
  { id: "emerald", label: "Emerald", hex: "#10B981", hoverHex: "#059669", textDark: "#34D399", textLight: "#047857" },
  { id: "rose", label: "Rose", hex: "#F43F5E", hoverHex: "#E11D48", textDark: "#FB7185", textLight: "#BE123C" },
  { id: "cyan", label: "Cyan", hex: "#06B6D4", hoverHex: "#0891B2", textDark: "#22D3EE", textLight: "#0E7490" },
  { id: "amber", label: "Amber", hex: "#F59E0B", hoverHex: "#D97706", textDark: "#FBBF24", textLight: "#B45309" },
];

export const GLOW_OPTIONS: GlowIntensity[] = ["off", "subtle", "medium", "strong"];

export const THEME_STORAGE_KEY = "renoai.theme";
export const ACCENT_STORAGE_KEY = "reno.accent";
export const CUSTOM_HEX_STORAGE_KEY = "reno.accentHex";
export const GLOW_STORAGE_KEY = "reno.glow";

const PREFERENCES: ThemePreference[] = ["system", "light", "dark"];
const MEDIA_QUERY = "(prefers-color-scheme: dark)";

export function themeApplies(pathname: string): boolean {
  return !pathname.startsWith("/widget/");
}

function isPreference(value: unknown): value is ThemePreference {
  return typeof value === "string" && (PREFERENCES as string[]).includes(value);
}

function isValidHex(hex: string): boolean {
  return /^#[0-9a-fA-F]{6}$/.test(hex.trim());
}

function hexToRgb(hex: string): [number, number, number] {
  const clean = hex.replace("#", "");
  return [
    parseInt(clean.slice(0, 2), 16),
    parseInt(clean.slice(2, 4), 16),
    parseInt(clean.slice(4, 6), 16),
  ];
}

function darkenHex(hex: string, amount = 0.14): string {
  const [r, g, b] = hexToRgb(hex);
  const f = 1 - amount;
  const toHex = (n: number) => Math.max(0, Math.min(255, Math.round(n * f))).toString(16).padStart(2, "0");
  return `#${toHex(r)}${toHex(g)}${toHex(b)}`;
}

function lightenHex(hex: string, amount = 0.25): string {
  const [r, g, b] = hexToRgb(hex);
  const toHex = (n: number) => Math.max(0, Math.min(255, Math.round(n + (255 - n) * amount))).toString(16).padStart(2, "0");
  return `#${toHex(r)}${toHex(g)}${toHex(b)}`;
}

export function readStoredTheme(): ThemePreference {
  if (typeof window === "undefined") return "dark";
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (isPreference(stored)) return stored;
  } catch {
    // Storage can be unavailable.
  }
  const match = document.cookie.match(/(?:^|;\s*)renoai\.theme=(system|light|dark)/);
  return match ? (match[1] as ThemePreference) : "dark";
}

export function resolveTheme(preference: ThemePreference): ResolvedTheme {
  if (preference !== "system") return preference;
  if (typeof window === "undefined") return "dark";
  return window.matchMedia(MEDIA_QUERY).matches ? "dark" : "light";
}

export function applyTheme(resolved: ResolvedTheme) {
  const root = document.documentElement;
  root.dataset.theme = resolved;
  let meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]');
  if (!meta) {
    meta = document.createElement("meta");
    meta.name = "theme-color";
    document.head.appendChild(meta);
  }
  const canvas = getComputedStyle(root).getPropertyValue("--canvas").trim();
  meta.content = canvas || (resolved === "dark" ? "#090D18" : "#f8fafc");
}

export function applyAccentAndGlow(accent: AccentPreset, customHex: string, glow: GlowIntensity, resolved: ResolvedTheme) {
  const root = document.documentElement;
  root.dataset.glow = glow;

  if (accent === "violet") {
    delete root.dataset.accent;
    root.style.removeProperty("--accent-override");
    root.style.removeProperty("--accent-override-hover");
    root.style.removeProperty("--accent-override-text");
    root.style.removeProperty("--accent-override-soft");
    root.style.removeProperty("--accent-override-line");
    root.style.removeProperty("--accent-override-rgb");
    return;
  }

  const preset = ACCENT_PRESETS.find((p) => p.id === accent);
  const hex = preset ? preset.hex : isValidHex(customHex) ? customHex : "#8B5CF6";
  const hoverHex = preset ? preset.hoverHex : darkenHex(hex, 0.14);
  const textShade = preset
    ? (resolved === "dark" ? preset.textDark : preset.textLight)
    : (resolved === "dark" ? lightenHex(hex, 0.25) : darkenHex(hex, 0.18));
  const [r, g, b] = hexToRgb(hex);

  root.dataset.accent = accent;
  root.style.setProperty("--accent-override", hex);
  root.style.setProperty("--accent-override-hover", hoverHex);
  root.style.setProperty("--accent-override-text", textShade);
  root.style.setProperty("--accent-override-soft", `rgba(${r}, ${g}, ${b}, ${resolved === "dark" ? "0.14" : "0.10"})`);
  root.style.setProperty("--accent-override-line", `rgba(${r}, ${g}, ${b}, ${resolved === "dark" ? "0.36" : "0.28"})`);
  root.style.setProperty("--accent-override-rgb", `${r}, ${g}, ${b}`);
}

function withTransition(change: () => void) {
  const root = document.documentElement;
  root.setAttribute("data-theme-transition", "");
  void root.offsetWidth;
  change();
  window.setTimeout(() => root.removeAttribute("data-theme-transition"), 300);
}

type ThemeContextValue = {
  preference: ThemePreference;
  resolved: ResolvedTheme;
  accent: AccentPreset;
  customHex: string;
  glow: GlowIntensity;
  setTheme: (preference: ThemePreference) => void;
  setAccent: (accent: AccentPreset, customHex?: string) => void;
  setGlow: (glow: GlowIntensity) => void;
  resetAppearance: () => void;
};

const ThemeContext = createContext<ThemeContextValue | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const applies = themeApplies(pathname);
  const [preference, setPreference] = useState<ThemePreference>("dark");
  const [resolved, setResolved] = useState<ResolvedTheme>("dark");
  const [accent, setAccentState] = useState<AccentPreset>("violet");
  const [customHex, setCustomHex] = useState<string>("#8B5CF6");
  const [glow, setGlowState] = useState<GlowIntensity>("medium");

  useEffect(() => {
    if (!applies) {
      delete document.documentElement.dataset.theme;
      delete document.documentElement.dataset.accent;
      delete document.documentElement.dataset.glow;
      return;
    }
    const stored = readStoredTheme();
    const current = resolveTheme(stored);
    setPreference(stored);
    setResolved(current);
    applyTheme(current);

    let storedAccent: AccentPreset = "violet";
    let storedHex = "#8B5CF6";
    let storedGlow: GlowIntensity = "medium";
    try {
      const a = window.localStorage.getItem(ACCENT_STORAGE_KEY);
      if (a && (a === "custom" || ACCENT_PRESETS.some((p) => p.id === a))) {
        storedAccent = a as AccentPreset;
      }
      const h = window.localStorage.getItem(CUSTOM_HEX_STORAGE_KEY);
      if (h && isValidHex(h)) storedHex = h;
      const g = window.localStorage.getItem(GLOW_STORAGE_KEY);
      if (g && (GLOW_OPTIONS as string[]).includes(g)) {
        storedGlow = g as GlowIntensity;
      }
    } catch {
      // ignore storage errors
    }
    setAccentState(storedAccent);
    setCustomHex(storedHex);
    setGlowState(storedGlow);
    applyAccentAndGlow(storedAccent, storedHex, storedGlow, current);
  }, [applies]);

  useEffect(() => {
    if (!applies || preference !== "system") return;
    const media = window.matchMedia(MEDIA_QUERY);
    const onChange = () => {
      const next = resolveTheme("system");
      setResolved(next);
      withTransition(() => {
        applyTheme(next);
        applyAccentAndGlow(accent, customHex, glow, next);
      });
    };
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, [applies, preference, accent, customHex, glow]);

  const setTheme = useCallback((next: ThemePreference) => {
    setPreference(next);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      // Fall through to cookie.
    }
    document.cookie = `renoai.theme=${next}; path=/; max-age=31536000; samesite=lax`;
    const current = resolveTheme(next);
    setResolved(current);
    withTransition(() => {
      applyTheme(current);
      applyAccentAndGlow(accent, customHex, glow, current);
    });
  }, [accent, customHex, glow]);

  const setAccent = useCallback((next: AccentPreset, hex?: string) => {
    const nextHex = hex && isValidHex(hex) ? hex : customHex;
    setAccentState(next);
    if (hex && isValidHex(hex)) setCustomHex(hex);
    try {
      window.localStorage.setItem(ACCENT_STORAGE_KEY, next);
      if (hex && isValidHex(hex)) {
        window.localStorage.setItem(CUSTOM_HEX_STORAGE_KEY, hex);
      }
    } catch {
      // ignore
    }
    applyAccentAndGlow(next, nextHex, glow, resolved);
  }, [customHex, glow, resolved]);

  const setGlow = useCallback((next: GlowIntensity) => {
    setGlowState(next);
    try {
      window.localStorage.setItem(GLOW_STORAGE_KEY, next);
    } catch {
      // ignore
    }
    applyAccentAndGlow(accent, customHex, next, resolved);
  }, [accent, customHex, resolved]);

  const resetAppearance = useCallback(() => {
    setPreference("dark");
    setResolved("dark");
    setAccentState("violet");
    setCustomHex("#8B5CF6");
    setGlowState("medium");
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, "dark");
      window.localStorage.removeItem(ACCENT_STORAGE_KEY);
      window.localStorage.removeItem(CUSTOM_HEX_STORAGE_KEY);
      window.localStorage.setItem(GLOW_STORAGE_KEY, "medium");
    } catch {
      // ignore
    }
    document.cookie = `openlivery.theme=dark; path=/; max-age=31536000; samesite=lax`;
    withTransition(() => {
      applyTheme("dark");
      applyAccentAndGlow("violet", "#8B5CF6", "medium", "dark");
    });
  }, []);

  const value = useMemo(
    () => ({ preference, resolved, accent, customHex, glow, setTheme, setAccent, setGlow, resetAppearance }),
    [preference, resolved, accent, customHex, glow, setTheme, setAccent, setGlow, resetAppearance],
  );
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used within ThemeProvider");
  return ctx;
}
