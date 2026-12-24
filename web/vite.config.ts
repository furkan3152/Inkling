import { defineConfig } from 'vite';

// browsers from early 2022 on
export default defineConfig({ build: { target: ['chrome104', 'edge104', 'firefox100', 'safari15.4'] } });
