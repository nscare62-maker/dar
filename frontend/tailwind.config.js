/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "BlinkMacSystemFont", "Segoe UI", "sans-serif"],
      },
      colors: {
        pearl: "#FAFCFB",
        emeraldBrand: {
          DEFAULT: "#059669",
          dark: "#047857",
          light: "#ECFDF5",
        },
        charcoal: "#17221D",
        softBorder: "#E5EAE7",
      },
      boxShadow: {
        card: "0 1px 2px rgba(23, 34, 29, 0.04), 0 1px 3px rgba(23, 34, 29, 0.03)",
      },
    },
  },
  plugins: [],
};
