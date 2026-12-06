import { copyFile, mkdir, writeFile } from 'node:fs/promises';

const backend = new URL(process.env.RENDER_URL);
if (backend.protocol !== 'https:') throw new Error('RENDER_URL must use HTTPS');
await mkdir('dist', { recursive: true });
await copyFile('index.html', 'dist/index.html');
await writeFile('dist/config.js', 'const chatURL = ' + JSON.stringify(new URL('/chat', backend).href) + ';');
