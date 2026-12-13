import { defineConfig, type ServerOptions } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

/**
 * `npm run dev-https`, the mode `https`: the dev server over HTTPS on the local network, under a
 * hostname, so that a phone gets the secure context that passkeys and dictation need. The
 * hostname is `DEV_HTTPS_HOST`, or else the Mac's `.local` name, in lower case, as a browser writes
 * it in an origin, which the backend compares as it is. The certificate is mkcert's, in `.cert/`,
 * which git ignores, and Vite's banner prints its hostname.
 */
function httpsServer(): ServerOptions {
  const host = (
    process.env.DEV_HTTPS_HOST ||
    `${execFileSync('scutil', ['--get', 'LocalHostName'], { encoding: 'utf8' }).trim()}.local`
  ).toLowerCase();
  const cert = path.resolve(__dirname, '.cert', `${host}.pem`);
  const key = path.resolve(__dirname, '.cert', `${host}-key.pem`);
  if (!fs.existsSync(cert) || !fs.existsSync(key)) {
    throw new Error(`No certificate for ${host}. Make one in frontend/.cert with: mkcert ${host}`);
  }
  return {
    host: true,
    // Beside the names that Vite answers by default
    allowedHosts: [host],
    // The backend's passkey origin names the port.
    strictPort: true,
    https: { cert: fs.readFileSync(cert), key: fs.readFileSync(key) },
  };
}

// https://vite.dev/config/
export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    // Vite answers localhost, the names under .localhost and IP addresses, which a page that
    // rebinds its DNS to this machine cannot send as its Host, and `npm run dev-https` adds its
    // own name. The proxy's requests reach the backend under 127.0.0.1.
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
    ...(mode === 'https' && httpsServer()),
  },
}));
