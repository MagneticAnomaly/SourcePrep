import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const uiSrcPath = new URL('../../../packages/ui/src', import.meta.url).pathname
const repoRootPath = new URL('../../..', import.meta.url).pathname

export default defineConfig({
  // Relative asset URLs. The daemon serves this bundle under /ui and the
  // desktop app loads it from its webview root; the default `/` only works
  // for the second, and left /ui a blank page.
  base: './',
  plugins: [react()],
  resolve: {
    alias: [
      // Bare import '@prep/ui' -> index.ts
      { find: /^@prep\/ui$/, replacement: `${uiSrcPath}/index.ts` },
      // Sub-path imports '@prep/ui/foo' -> src/foo
      { find: /^@prep\/ui\/(.*)$/, replacement: `${uiSrcPath}/$1` },
    ],
    extensions: ['.ts', '.tsx', '.js', '.jsx', '.json'],
  },
  server: {
    // The proxy below rewrites Host to 127.0.0.1:8400 (changeOrigin), so the
    // daemon's Host allowlist cannot tell proxied requests from local ones.
    // Two settings keep the proxy from reopening what the daemon closes:
    //  - host: loopback only, which keeps other machines out. `||` rather
    //    than `??`, because an empty PREP_DASHBOARD_HOST would bind every
    //    interface. Setting it (e.g. 0.0.0.0) opts in to LAN access, but a
    //    page loaded from http://<lan-ip>:5274 is read-only: the daemon
    //    refuses its proxied writes unless that origin is in
    //    PREP_DEV_ORIGINS, and its direct /events and pipeline-queue calls go
    //    to <lan-ip>:8400, where the daemon does not listen.
    //  - cors: false, which keeps other browser origins from reading proxied
    //    daemon responses (saved API keys included). `true` sends
    //    `Access-Control-Allow-Origin: *`, and leaving it unset falls back to
    //    Vite's default, which admits every localhost port. Nothing needs
    //    CORS from this server: the dashboard, its HMR socket and the Tauri
    //    dev webview all load from this server's own origin.
    host: process.env.PREP_DASHBOARD_HOST || '127.0.0.1',
    cors: false,
    port: 5274,
    strictPort: false,
    fs: {
      allow: [repoRootPath],
    },
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
        configure: (proxy, _options) => {
          proxy.on('error', (err, _req, _res) => {
            console.log('[Vite Proxy] Error:', err);
          });
          proxy.on('proxyReq', (proxyReq, req, _res) => {
            console.log('[Vite Proxy] Request:', req.method, req.url);
          });
          proxy.on('proxyRes', (proxyRes, req, _res) => {
            console.log('[Vite Proxy] Response:', proxyRes.statusCode, req.url);
          });
        },
      },
      '/projects': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
        configure: (proxy, _options) => {
          proxy.on('error', (err, _req, _res) => {
            console.log('[Vite Proxy] Error:', err);
          });
          proxy.on('proxyReq', (proxyReq, req, _res) => {
            console.log('[Vite Proxy] Request:', req.method, req.url);
          });
          proxy.on('proxyRes', (proxyRes, req, _res) => {
            console.log('[Vite Proxy] Response:', proxyRes.statusCode, req.url);
          });
        },
      },
      '/health': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
        configure: (proxy, _options) => {
          proxy.on('error', (err, _req, _res) => {
            console.log('[Vite Proxy] Error:', err);
          });
          proxy.on('proxyReq', (proxyReq, req, _res) => {
            console.log('[Vite Proxy] Request:', req.method, req.url);
          });
          proxy.on('proxyRes', (proxyRes, req, _res) => {
            console.log('[Vite Proxy] Response:', proxyRes.statusCode, req.url);
          });
        },
      },
      '/llm': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
        configure: (proxy, _options) => {
          proxy.on('error', (err, _req, _res) => {
            console.log('[Vite Proxy] Error:', err);
          });
          proxy.on('proxyReq', (proxyReq, req, _res) => {
            console.log('[Vite Proxy] Request:', req.method, req.url);
          });
          proxy.on('proxyRes', (proxyRes, req, _res) => {
            console.log('[Vite Proxy] Response:', proxyRes.statusCode, req.url);
          });
        },
      },
      '/global': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
        configure: (proxy, _options) => {
          proxy.on('error', (err, _req, _res) => {
            console.log('[Vite Proxy] Error:', err);
          });
          proxy.on('proxyReq', (proxyReq, req, _res) => {
            console.log('[Vite Proxy] Request:', req.method, req.url);
          });
          proxy.on('proxyRes', (proxyRes, req, _res) => {
            console.log('[Vite Proxy] Response:', proxyRes.statusCode, req.url);
          });
        },
      },
      '/events': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
        // SSE: disable response buffering so events stream through immediately
        configure: (proxy, _options) => {
          proxy.on('proxyReq', (proxyReq, req, _res) => {
            console.log('[Vite Proxy] SSE Request:', req.method, req.url);
          });
          proxy.on('error', (err, _req, _res) => {
            console.log('[Vite Proxy] SSE Error:', err);
          });
        },
      },
      '/license': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
      '/embedding': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
      '/compression': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
      '/mcp': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
      '/settings': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
      '/compute': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
      '/pipeline': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
      '/admin': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
      '/folders': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
      '/roles': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
      '/paperclip': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
      '/system': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
      '/agents': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
      '/config-trust': {
        target: 'http://127.0.0.1:8400',
        changeOrigin: true,
        secure: false,
      },
    },
  },
})
