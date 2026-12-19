// Build the public deploy bundle: only the app shell ships, never context/tests/reference.
import { cpSync, mkdirSync, rmSync, statSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const dist = join(root, 'dist');
const FILES = ['index.html', 'manifest.webmanifest', 'sw.js', 'icon-192.png', 'icon-512.png'];

rmSync(dist, { recursive: true, force: true });
mkdirSync(dist, { recursive: true });
for (const file of FILES) {
  cpSync(join(root, file), join(dist, file));
  console.log(file, statSync(join(dist, file)).size, 'bytes');
}
console.log('dist ready:', dist);
