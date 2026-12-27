import { resolve } from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// One multi-page build: the hub at /demos/, one folder per demo site, and a service page inside the salon's.
const pages = ["malnad-table", "navilu-boutique", "little-banyan", "sampige-residency", "mallige-salon", "mallige-salon/bridal-makeup", "tulasi-clinic"];

export default defineConfig({
  base: "/demos/",
  plugins: [react()],
  build: {
    rollupOptions: {
      input: Object.fromEntries([
        ["hub", resolve(__dirname, "index.html")],
        ...pages.map((p) => [p.replace("/", "-"), resolve(__dirname, p, "index.html")]),
      ]),
    },
  },
});
