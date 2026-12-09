/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // `@/x` is `src/x` (mirrored in tsconfig.json "paths"); Vite resolves "/src/…" from the project root.
  resolve: { alias: [{ find: /^@\//, replacement: "/src/" }] },
  server: { port: 5173 },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    restoreMocks: true,
    unstubGlobals: true,
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      // Bootstrap, the contract types, test helpers and the verbatim design sprite have no logic to test.
      exclude: ["src/main.tsx", "src/types.ts", "src/vite-env.d.ts", "src/test/**", "src/components/ui/Sprite.tsx"],
      reporter: ["text", "html"],
      reportsDirectory: "coverage",
      thresholds: { statements: 95, branches: 90, functions: 95, lines: 95 },
    },
  },
});
