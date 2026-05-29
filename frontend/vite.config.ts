import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@a2ui/web_core/v0_9/basic_catalog": fileURLToPath(
        new URL("../vendor/a2ui/renderers/web_core/dist/src/v0_9/basic_catalog/index.js", import.meta.url),
      ),
      "@a2ui/web_core/v0_9": fileURLToPath(
        new URL("../vendor/a2ui/renderers/web_core/dist/src/v0_9/index.js", import.meta.url),
      ),
      "@a2ui/web_core": fileURLToPath(new URL("../vendor/a2ui/renderers/web_core", import.meta.url)),
      "@preact/signals-core": fileURLToPath(new URL("./node_modules/@preact/signals-core", import.meta.url)),
      "date-fns": fileURLToPath(new URL("./node_modules/date-fns", import.meta.url)),
      "zod-to-json-schema": fileURLToPath(new URL("./node_modules/zod-to-json-schema", import.meta.url)),
      zod: fileURLToPath(new URL("./node_modules/zod", import.meta.url)),
    },
  },
  server: {
    port: 5173,
  },
});
