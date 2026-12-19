import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        parchment: {
          50: "#FDF9F1",
          100: "#F9F0DF",
          200: "#F1DEC0",
          300: "#E4C496",
        },
        halwa: {
          500: "#C84B24",
          600: "#AC3A17",
          700: "#8A2B10",
        },
        saffron: {
          400: "#EA9A28",
          500: "#D48115",
          600: "#B3660B",
        },
        cardamom: {
          500: "#3D6B4F",
          600: "#2D533C",
          700: "#203C2B",
        },
        espresso: {
          800: "#2B1D16",
          900: "#1C120D",
        },
      },
      fontFamily: {
        serif: ["Fraunces", "Georgia", "serif"],
        sans: ["Plus Jakarta Sans", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
