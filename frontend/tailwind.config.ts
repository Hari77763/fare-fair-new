import type { Config } from "tailwindcss";
export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0B1B33", navy: { DEFAULT: "#0F2A4D", 700: "#16396B" },
        brand: { DEFAULT: "#1D5FD1", 50: "#EEF4FF", 100: "#DCE8FF", 600: "#1750B0" },
        violet: { DEFAULT: "#7C5CFC", 50: "#F1EDFF" }, coral: { DEFAULT: "#FF6B57", 50: "#FFEFEC" }, amber: { DEFAULT: "#F5A524", 50: "#FFF5E0" }, teal: { DEFAULT: "#14B8A6", 50: "#E3F8F5" }, pink: { DEFAULT: "#EC4899", 50: "#FDEBF4" },
        ok: { DEFAULT: "#0E9F6E", 50: "#E8F7F1" }, warn: { DEFAULT: "#B7791F", 50: "#FDF3E0" }, bad: { DEFAULT: "#C0392B", 50: "#FBEAE8" },
        line: "#E3E8F0", mist: "#F5F7FB", mute: "#5B6B82",
      },
      fontFamily: { sans: ["Plus Jakarta Sans", "system-ui", "sans-serif"], display: ["Sora", "Plus Jakarta Sans", "sans-serif"] },
      boxShadow: { card: "0 1px 2px rgba(15,42,77,.06), 0 8px 24px rgba(15,42,77,.07)" },
    },
  },
  plugins: [],
} satisfies Config;
