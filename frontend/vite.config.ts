import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv, type ProxyOptions } from 'vite'

// The operator token stays on the dev server. It is read from the process environment or the
// repo-root .env (no VITE_ prefix, so it never reaches the browser bundle) and added to proxied
// requests here. Browser code never sees it.
export default defineConfig(({ mode }) => {
  const rootEnv = loadEnv(mode, path.resolve(import.meta.dirname, '..'), '')
  const token = process.env.WARDEN_OPERATOR_TOKEN || rootEnv.WARDEN_OPERATOR_TOKEN || ''
  const target = process.env.WARDEN_API_URL || rootEnv.WARDEN_API_URL || 'http://localhost:8000'

  const backend: ProxyOptions = {
    target,
    changeOrigin: true,
    configure(proxy) {
      proxy.on('proxyReq', (proxyReq) => {
        // Whatever the browser sent, only the server-side token goes upstream.
        proxyReq.removeHeader('authorization')
        if (token) proxyReq.setHeader('Authorization', `Bearer ${token}`)
      })
      proxy.on('proxyRes', (proxyRes) => {
        // Keep the agent event stream unbuffered and uncompressed on its way to the browser.
        if (String(proxyRes.headers['content-type'] ?? '').startsWith('text/event-stream')) {
          proxyRes.headers['cache-control'] = 'no-cache, no-transform'
          proxyRes.headers['x-accel-buffering'] = 'no'
          delete proxyRes.headers['content-length']
        }
      })
    },
  }
  const proxy = { '/api': backend, '/health': backend }

  return {
    plugins: [react(), tailwindcss()],
    server: { proxy },
    preview: { proxy },
  }
})
