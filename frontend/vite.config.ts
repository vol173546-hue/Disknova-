import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'node:path';
export default defineConfig({ root: __dirname, plugins: [react()], base: './', build: { outDir: '../dist-ui', emptyOutDir: true }, resolve: { alias: {'@': path.resolve(__dirname, 'src')} }, server: { host: '127.0.0.1', port: 5173, strictPort: true } });
