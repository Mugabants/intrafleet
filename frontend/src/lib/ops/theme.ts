"use client";
// Light/dark mode for the operations app. The choice lives on <html data-ops-theme> so the
// script in the root layout can set it before the first paint (no white flash in dark mode).
import { useSyncExternalStore } from "react";

export type OpsTheme = "light" | "dark";
const KEY = "if-ops-theme";
const EVENT = "if-ops-theme";

/** Runs inline in <head> before React loads: saved choice first, else the device setting. */
export const THEME_BOOT_SCRIPT = `try{var t=localStorage.getItem("${KEY}");if(t!=="dark"&&t!=="light")t=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";document.documentElement.dataset.opsTheme=t}catch(e){}`;

function read(): OpsTheme {
  return document.documentElement.dataset.opsTheme === "dark" ? "dark" : "light";
}

function subscribe(cb: () => void) {
  window.addEventListener(EVENT, cb);
  return () => window.removeEventListener(EVENT, cb);
}

export function useOpsTheme(): OpsTheme {
  return useSyncExternalStore(subscribe, read, () => "light");
}

export function setOpsTheme(t: OpsTheme) {
  const root = document.documentElement;
  // Brief colour transition only for a deliberate switch, never on load.
  root.querySelector(".ops-root")?.classList.add("ops-theme-anim");
  root.dataset.opsTheme = t;
  try {
    localStorage.setItem(KEY, t);
  } catch {
    /* private mode: the choice lasts for this visit only */
  }
  window.dispatchEvent(new Event(EVENT));
  window.setTimeout(() => root.querySelector(".ops-root")?.classList.remove("ops-theme-anim"), 250);
}
