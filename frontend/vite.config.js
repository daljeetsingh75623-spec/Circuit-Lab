import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
const server = {
  host: "127.0.0.1",
  port: Number(process.env.PORT || 5176),
  strictPort: true,
};
export default defineConfig({
  plugins: [react()],
  server: {
    ...server,
    fs: {
      allow: [
        ".",
        "../backend/app/data/reference_ic_kb.json",
        "../backend/app/data/sky130_rules.json",
      ],
    },
  },
  preview: server,
  build: {
    rollupOptions: { input: ["index.html", "chat.html", "requirements.html"] },
  },
});
