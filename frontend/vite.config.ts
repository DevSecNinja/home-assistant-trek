import { defineConfig } from "vite";
import { readFileSync } from "node:fs";

const manifest = JSON.parse(
  readFileSync("../custom_components/trek/manifest.json", "utf8"),
);

// The bundle is committed inside the integration so a HACS install (which
// downloads the repository at the release tag) serves it without a build.
export default defineConfig({
  // The cards carry the integration version, which also cache-busts their URL.
  define: { __TREK_CARDS_VERSION__: JSON.stringify(manifest.version) },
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
