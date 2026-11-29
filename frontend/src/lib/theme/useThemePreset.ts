"use client";

import { useSyncExternalStore } from "react";

import { DEFAULT_THEME_PRESET, THEME_PRESET_ATTRIBUTE, THEME_PRESET_STORAGE_KEY, isThemePreset, type ThemePreset } from "./themePresets";

function getPreset(): ThemePreset {
  const value = document.documentElement.getAttribute(THEME_PRESET_ATTRIBUTE);
  return isThemePreset(value) ? value : DEFAULT_THEME_PRESET;
}

function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributeFilter: [THEME_PRESET_ATTRIBUTE] });
  return () => observer.disconnect();
}

export function useThemePreset() {
  // The initial script picks the CSS palette before React hydrates the settings controls.
  return useSyncExternalStore(subscribe, getPreset, () => DEFAULT_THEME_PRESET);
}

export function setThemePreset(preset: ThemePreset) {
  document.documentElement.setAttribute(THEME_PRESET_ATTRIBUTE, preset);
  try {
    localStorage.setItem(THEME_PRESET_STORAGE_KEY, preset);
  } catch {
    // The theme still applies to this page if storage is unavailable.
  }
}
