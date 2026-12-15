import type { Config } from "tailwindcss";

export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0b0b0a",
        panel: "#121211",
        raised: "#1a1a18",
        line: "#262624",
        fg: "#ededea",
        muted: "#8f8f8a",
        faint: "#5c5c58",
        // brand, from the Intrafleet logo. Gold for actions and the selected vehicle, cream for headline type.
        gold: { DEFAULT: "#d3af37", 300: "#e6c964", 600: "#a8892a" },
        cream: "#f3f0e7",
        // Operations app: colours come from CSS variables so light and dark mode swap as one set (globals.css).
        ops: {
          canvas: "rgb(var(--ops-canvas) / <alpha-value>)",
          panel: "rgb(var(--ops-panel) / <alpha-value>)",
          nav: "rgb(var(--ops-nav) / <alpha-value>)",
          ink: "rgb(var(--ops-ink) / <alpha-value>)",
          ink2: "rgb(var(--ops-ink2) / <alpha-value>)",
          muted: "rgb(var(--ops-muted) / <alpha-value>)",
          faint: "rgb(var(--ops-faint) / <alpha-value>)",
          line: "rgb(var(--ops-line) / <alpha-value>)",
          soft: "rgb(var(--ops-soft) / <alpha-value>)",
          strong: "rgb(var(--ops-strong) / <alpha-value>)",
          blue: "rgb(var(--ops-blue) / <alpha-value>)",
          blue2: "rgb(var(--ops-blue2) / <alpha-value>)",
          bluesoft: "rgb(var(--ops-bluesoft) / <alpha-value>)",
          green: "rgb(var(--ops-green) / <alpha-value>)",
          greensoft: "rgb(var(--ops-greensoft) / <alpha-value>)",
          amber: "rgb(var(--ops-amber) / <alpha-value>)",
          amberbar: "rgb(var(--ops-amberbar) / <alpha-value>)",
          ambersoft: "rgb(var(--ops-ambersoft) / <alpha-value>)",
          coral: "rgb(var(--ops-coral) / <alpha-value>)",
          coralsoft: "rgb(var(--ops-coralsoft) / <alpha-value>)",
          onblue: "rgb(var(--ops-onblue) / <alpha-value>)",
        },
        // vehicle status. Idling is orange so it never reads as the brand gold.
        st: {
          moving: "#3fb950",
          idling: "#f0883e",
          parked: "#6b8aa8",
          offline: "#e5484d",
          unknown: "#5c5c58",
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "ui-sans-serif", "system-ui"],
        brand: ["var(--font-brand)", "var(--font-sans)", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
        ops: ["var(--font-ops)", "Aptos", "Segoe UI", "sans-serif"],
      },
      borderRadius: { DEFAULT: "4px", md: "6px", lg: "8px" },
      boxShadow: {
        float: "0 6px 20px rgba(19,31,55,0.09), 0 1px 3px rgba(19,31,55,0.06)",
        overlay: "0 18px 48px rgba(19,31,55,0.14), 0 3px 10px rgba(19,31,55,0.07)",
        bar: "0 1px 0 rgba(18,31,53,0.035), 0 5px 16px rgba(18,31,53,0.024)",
      },
    },
  },
  plugins: [],
} satisfies Config;
