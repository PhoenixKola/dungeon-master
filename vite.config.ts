import { defineConfig } from 'vitest/config';

export default defineConfig({
  base: './',
  build: { target: 'es2022', chunkSizeWarningLimit: 1200, assetsInlineLimit: 0 },
  server: { port: 5317, strictPort: true },
  test: { include: ['tests/ts/**/*.test.ts'] },
});
