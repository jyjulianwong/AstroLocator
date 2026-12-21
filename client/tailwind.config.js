/** Chart-paper palette; see src/index.css for the matching CSS variables. */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#E8EDEF",
        sheet: "#F6F9F9",
        ink: "#16253B",
        "ink-soft": "#4B5B70",
        rule: "#C3CED5",
        lagoon: { DEFAULT: "#0B8793", wash: "#D5ECEE", deep: "#06626B" },
        madder: { DEFAULT: "#A8325E", wash: "#F2DCE5", deep: "#7F2146" },
      },
      fontFamily: {
        sans: ['"Bricolage Grotesque Variable"', "system-ui", "sans-serif"],
        serif: ['"Source Serif 4 Variable"', "Georgia", "serif"],
      },
      fontSize: {
        // A modest scale: 13 / 15 / 17 / 21 / 28 / 40.
        xs: ["0.8125rem", { lineHeight: "1.25rem" }],
        sm: ["0.9375rem", { lineHeight: "1.4rem" }],
        base: ["1.0625rem", { lineHeight: "1.65rem" }],
        lg: ["1.3125rem", { lineHeight: "1.75rem" }],
        xl: ["1.75rem", { lineHeight: "2.1rem" }],
        "2xl": ["2.5rem", { lineHeight: "2.6rem" }],
      },
    },
  },
  plugins: [],
};
