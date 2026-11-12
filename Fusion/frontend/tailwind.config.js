/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--font-display)", "Rajdhani", "Segoe UI", "sans-serif"],
        mono: ["var(--font-mono)", "JetBrains Mono", "monospace"],
      },
      colors: {
        fusion: {
          bg: "#05060b",
          surface: "#090d1a",
          elevated: "rgba(13, 18, 36, 0.86)",
          red: "#ff1e42",
          crimson: "#ff1e42",
          cyan: "#00d4ff",
          "cyan-bright": "#38e8ff",
          "ice-blue": "#7dd3fc",
          "electric-blue": "#2563eb",
          text: "#f4f7ff",
          "text-muted": "#93a3c7",
          border: "rgba(0, 212, 255, 0.22)",
          "border-red": "rgba(255, 30, 66, 0.32)",
          success: "#10b981",
          warning: "#f59e0b",
          danger: "#ff1e42",
        },
        "bg-surface": "rgba(7, 18, 36, 0.94)",
        "bg-card": "rgba(11, 23, 44, 0.75)",
        "border-subtle": "rgba(0, 240, 255, 0.18)",
        "border-hover": "rgba(0, 240, 255, 0.45)",
        "text-primary": "#f0f6fc",
        "text-secondary": "#8ba2c4",
        "text-muted": "#64748b",
        "accent-cyan": "#00f0ff",
        "accent-amber": "#f59e0b",
        "accent-emerald": "#10b981",
        "accent-rose": "#f43f5e",
        "accent-blue": "#0284c7",
      },
      animation: {
        "shimmer-sweep": "shimmer 2.5s infinite linear",
        "border-beam": "border-beam calc(var(--duration)*1s) infinite linear",
        "aurora": "aurora 60s linear infinite",
        "pulse-glow": "pulse-glow 2.5s cubic-bezier(0.4, 0, 0.6, 1) infinite",
        "fade-in-up": "fadeInUp 0.35s cubic-bezier(0.16, 1, 0.3, 1) forwards",
        "fade-in": "fadeIn 0.25s ease-out forwards",
      },
      keyframes: {
        shimmer: {
          "0%": { transform: "translateX(-100%)" },
          "100%": { transform: "translateX(100%)" },
        },
        "border-beam": {
          "100%": {
            "offset-distance": "100%",
          },
        },
        aurora: {
          from: {
            backgroundPosition: "50% 50%, 50% 50%",
          },
          to: {
            backgroundPosition: "350% 50%, 350% 50%",
          },
        },
        "pulse-glow": {
          "0%, 100%": { opacity: 0.4, transform: "scale(1)" },
          "50%": { opacity: 0.9, transform: "scale(1.02)" },
        },
        fadeInUp: {
          "0%": { opacity: 0, transform: "translateY(8px)" },
          "100%": { opacity: 1, transform: "translateY(0)" },
        },
        fadeIn: {
          "0%": { opacity: 0 },
          "100%": { opacity: 1 },
        },
      },
    },
  },
  plugins: [],
};

