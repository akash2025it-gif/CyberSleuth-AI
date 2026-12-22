import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // New Cyber-Forensics Police Workstation Palette
        navy: {
          950: "#050A14",
          900: "#060D1A",
          800: "#0B1528",
          700: "#111F38",
          600: "#1A2D4F",
        },
        forensic: {
          blue: "#2563EB",
          "blue-bright": "#3B82F6",
          cyan: "#22D3EE",
          "cyan-dim": "#0891B2",
          amber: "#F59E0B",
          "amber-dim": "#D97706",
          emerald: "#10B981",
          crimson: "#EF4444",
        },
        // Semantic aliases preserved for compatibility across existing modules,
        // mapped cleanly to the new Midnight Navy dark-forensic surface system.
        obsidian: "#060D1A",
        graphite: "#0B1528",
        ivory: "#0F1B31",
        paper: "#14233E",
        champagne: "#3B82F6",
        "champagne-ink": "#93C5FD",
        stone: "#94A3B8",
        crimson: "#EF4444",
        burgundy: "#2563EB",
        "burgundy-dark": "#1D4ED8",
      },
      fontFamily: {
        sans: [
          "Inter",
          "Segoe UI Variable",
          "Segoe UI",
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
          "JetBrains Mono",
          "Cascadia Mono",
          "Consolas",
          "ui-monospace",
          "monospace",
        ],
      },
      borderRadius: {
        none: "0px",
        sm: "6px",
        DEFAULT: "8px",
        md: "10px",
        lg: "14px",
        xl: "18px",
      },
      boxShadow: {
        panel: "0 4px 24px rgba(2, 6, 23, 0.55), inset 0 1px 0 rgba(148, 163, 184, 0.08)",
        card: "0 8px 32px rgba(2, 6, 23, 0.45)",
        elevated: "0 16px 48px rgba(2, 6, 23, 0.72)",
        glow: "0 0 24px rgba(37, 99, 235, 0.25)",
        cyanGlow: "0 0 20px rgba(34, 211, 238, 0.22)",
      },
    },
  },
  plugins: [],
};

export default config;
