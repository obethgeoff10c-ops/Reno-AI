"use client";

import { useEffect, useState } from "react";
import { Monitor, Moon, RotateCcw, Sparkles, Sun, X } from "lucide-react";
import { useLanguage, type I18nKey } from "@/lib/i18n";
import {
  ACCENT_PRESETS,
  GLOW_OPTIONS,
  useTheme,
  type GlowIntensity,
  type ThemePreference,
} from "@/lib/theme";

const THEME_MODES: { value: ThemePreference; labelKey: I18nKey; icon: typeof Sun }[] = [
  { value: "dark", labelKey: "shell.themeDark", icon: Moon },
  { value: "light", labelKey: "shell.themeLight", icon: Sun },
  { value: "system", labelKey: "shell.themeSystem", icon: Monitor },
];

const GLOW_LABELS: Record<GlowIntensity, I18nKey> = {
  off: "shell.glowOff",
  subtle: "shell.glowSubtle",
  medium: "shell.glowMedium",
  strong: "shell.glowStrong",
};

type Props = {
  open: boolean;
  onClose: () => void;
};

/** Slide-out appearance customizer for theme mode, accent palette, custom HEX, and glow intensity. */
export function ThemeCustomizer({ open, onClose }: Props) {
  const { t } = useLanguage();
  const { preference, accent, customHex, glow, setTheme, setAccent, setGlow, resetAppearance } = useTheme();
  const [hexInput, setHexInput] = useState(customHex);

  useEffect(() => {
    setHexInput(customHex);
  }, [customHex]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  function handleHexText(val: string) {
    setHexInput(val);
    if (/^#[0-9a-fA-F]{6}$/.test(val.trim())) {
      setAccent("custom", val.trim());
    }
  }

  return (
    <>
      <div
        className={`accent-panel-backdrop${open ? " open" : ""}`}
        onClick={onClose}
        aria-hidden={!open}
      />
      <aside
        className={`accent-panel${open ? " open" : ""}`}
        role="dialog"
        aria-modal={open}
        aria-label={t("shell.appearanceTitle")}
      >
        <div className="accent-panel-head">
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Sparkles size={16} style={{ color: "var(--accent-text)" }} />
            <h3>{t("shell.appearanceTitle")}</h3>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={onClose}
            aria-label={t("shell.closeMenu")}
          >
            <X size={16} strokeWidth={1.5} />
          </button>
        </div>

        <div>
          <div className="accent-section-label">{t("shell.appearanceTheme")}</div>
          <div className="glow-options">
            {THEME_MODES.map(({ value, labelKey, icon: Icon }) => (
              <button
                key={value}
                type="button"
                className={`glow-btn${preference === value ? " active" : ""}`}
                onClick={() => setTheme(value)}
                style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", gap: 6 }}
              >
                <Icon size={14} strokeWidth={1.5} />
                <span>{t(labelKey)}</span>
              </button>
            ))}
          </div>
        </div>

        <div>
          <div className="accent-section-label">{t("shell.appearanceAccent")}</div>
          <div className="accent-presets">
            {ACCENT_PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                className={`accent-preset-btn${accent === preset.id ? " active" : ""}`}
                onClick={() => setAccent(preset.id)}
              >
                <span
                  className="accent-preset-swatch"
                  style={{ background: preset.hex }}
                />
                <span>{preset.label}</span>
              </button>
            ))}
          </div>
        </div>

        <div>
          <div className="accent-section-label">{t("shell.appearanceCustomHex")}</div>
          <div className="accent-hex-row">
            <input
              type="color"
              value={accent === "custom" ? customHex : (ACCENT_PRESETS.find((p) => p.id === accent)?.hex ?? "#8B5CF6")}
              onChange={(e) => {
                setHexInput(e.target.value);
                setAccent("custom", e.target.value);
              }}
              aria-label={t("shell.appearanceCustomHex")}
            />
            <input
              type="text"
              value={hexInput}
              onChange={(e) => handleHexText(e.target.value)}
              placeholder="#8B5CF6"
              maxLength={7}
              aria-label="HEX"
            />
          </div>
        </div>

        <div>
          <div className="accent-section-label">{t("shell.appearanceGlow")}</div>
          <div className="glow-options">
            {GLOW_OPTIONS.map((option) => (
              <button
                key={option}
                type="button"
                className={`glow-btn${glow === option ? " active" : ""}`}
                onClick={() => setGlow(option)}
              >
                {t(GLOW_LABELS[option])}
              </button>
            ))}
          </div>
        </div>

        <button
          type="button"
          className="accent-reset-btn"
          onClick={resetAppearance}
        >
          <RotateCcw size={14} strokeWidth={1.5} />
          <span>{t("shell.appearanceReset")}</span>
        </button>
      </aside>
    </>
  );
}
