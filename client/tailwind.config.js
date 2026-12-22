/** Night-observatory palette; see src/index.css for the matching CSS variables. */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      screens: {
        // Side by side only when there is room both ways: a phone on its side gets one view.
        split: { raw: "(min-width: 768px) and (min-height: 521px)" },
        short: { raw: "(max-height: 520px)" },
      },
      // `ink` is the foreground (starlight) and `paper`/`sheet` the night behind it.
      colors: {
        paper: "#090A1C",
        sheet: "#14163A",
        ink: "#EEEBFF",
        "ink-soft": "#ABA8D0",
        rule: "#34366B",
        gold: "#E9C97F",
        violet: "#9D8CFF",
        lagoon: { DEFAULT: "#5FD4D0", wash: "#123A4A", deep: "#9BEDE6" },
        madder: { DEFAULT: "#FF7FAE", wash: "#43193A", deep: "#FFB3CF" },
      },
      fontFamily: {
        sans: ['"Bricolage Grotesque Variable"', "system-ui", "sans-serif"],
        display: ['"Cormorant Garamond Variable"', "Georgia", "serif"],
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
