import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        obsidian: "#171717",
        graphite: "#292929",
        ivory: "#F5F1E8",
        paper: "#FAF8F4",
        champagne: "#B99A65",
        "champagne-ink": "#5E451E",
        stone: "#A7A196",
        crimson: "#8D3939",
        burgundy: "#672323",
        "burgundy-dark": "#531B1B",
      },
      fontFamily: {
        sans: [
          "Segoe UI Variable",
          "Segoe UI",
          "Inter",
          "system-ui",
          "-apple-system",
          "sans-serif",
        ],
        serif: [
          "Georgia",
          "Cambria",
          "Times New Roman",
          "Times",
          "serif",
        ],
        mono: [
          "Cascadia Mono",
          "JetBrains Mono",
          "Consolas",
          "ui-monospace",
          "monospace",
        ],
      },
      borderRadius: {
        none: "0px",
        sm: "2px",
        DEFAULT: "4px",
        md: "6px",
      },
      boxShadow: {
        panel: "0 1px 3px rgba(23, 23, 23, 0.06), 0 1px 0 rgba(167, 161, 150, 0.14)",
        card: "0 2px 10px rgba(23, 23, 23, 0.05)",
        elevated: "0 8px 24px rgba(0, 0, 0, 0.45)",
      },
    },
  },
  plugins: [],
};

export default config;
