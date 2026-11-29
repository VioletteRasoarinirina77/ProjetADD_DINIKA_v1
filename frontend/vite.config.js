import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Serveur de développement sur le port 5173, autorisé par l'API (DINIKA_CORS_ORIGINES, main.py).
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true },
  test: { environment: "jsdom", globals: true },
});
