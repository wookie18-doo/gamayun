import { readFileSync, writeFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';

const SRC = 'Гамаюн — веб-панель.html';
const OUT = 'docs/design';
const NAMES = ['week', 'review', 'plan', 'books', 'family', 'progress'];

function block(html, name) {
  const re = new RegExp(`<script type="__bundler/${name}">([\\s\\S]*?)</script>`);
  const match = html.match(re);
  return match ? match[1] : '';
}

function clean(html) {
  return html
    .replace(/@font-face\s*\{[^}]*\}/g, '')
    .replace(/data:[a-z/+\-0-9]+;base64,[A-Za-z0-9+/=]+/g, 'DATA');
}

const outer = readFileSync(SRC, 'utf8');
const manifest = JSON.parse(block(outer, 'manifest'));
Object.values(manifest).forEach((entry, index) => {
  const raw = Buffer.from(entry.data, 'base64');
  const page = (entry.compressed ? gunzipSync(raw) : raw).toString('utf8');
  const inner = JSON.parse(block(page, 'template'));
  writeFileSync(`${OUT}/page-${index}-${NAMES[index]}.html`, clean(inner));
});
