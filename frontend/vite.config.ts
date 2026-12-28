import { defineConfig } from "vite";
import { readFileSync } from "node:fs";

// The bundle is committed inside the integration so a HACS install (which
// downloads the repository at the release tag) serves it without a build.
export default defineConfig({
  build: {
    lib: {
      entry: "src/index.ts",
      formats: ["es"],
      fileName: () => "trek-cards.js",
    },
    outDir: "../custom_components/trek/www",
    emptyOutDir: true,
    target: "es2022",
    rollupOptions: {
      output: {
        banner: `/*!\n${readFileSync("node_modules/lit/LICENSE", "utf8")}\n*/`,
      },
    },
  },
  server: {
    fs: { strict: true, allow: [".", "../custom_components/trek/www"] },
  },
});
