/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
      },
      colors: {
        // Restrained institutional cooperative-banking palette (light & calm)
        bank: {
          canvas: "#F6F7F9",
          surface: "#FFFFFF",
          subtle: "#F1F3F6",
          border: "#E1E4E8",
          accent: "#1E3A5F",      // Deep slate-blue (primary)
          accentHover: "#162C49",
          accentTint: "#EEF2F7",
          ink: "#1B2430",
          muted: "#5B6472",
        },
        navy: {
          900: "#1B2430",
          800: "#1E3A5F",
          700: "#2C4C75",
        },
      },
    },
  },
  plugins: [],
};
