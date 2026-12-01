// frontend/tests/frontend.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { formatMac, formatBytes, formatSpeed, formatDuration, getSignalStrength } from '../src/utils/formatters.js';

test('formatMac normalizes uppercase and handles missing values', () => {
  assert.equal(formatMac('aa:bb:cc:dd:ee:ff'), 'AA:BB:CC:DD:EE:FF');
  assert.equal(formatMac(''), '--:--:--:--:--:--');
});

test('formatBytes and formatSpeed format metrics accurately', () => {
  assert.equal(formatBytes(0), '0 B');
  assert.equal(formatBytes(1024), '1 KB');
  assert.equal(formatSpeed(25.46), '25.5 Mbps');
  assert.equal(formatSpeed(null), '0 Mbps');
});

test('formatDuration and getSignalStrength handle edge values', () => {
  assert.equal(formatDuration(45), '45 Menit');
  assert.equal(formatDuration(120), '2 Jam');
  assert.equal(getSignalStrength(-45).bars, 4);
  assert.equal(getSignalStrength(-85).bars, 1);
});

test('no sso_token stored in localStorage by AuthGate', () => {
  const authGate = fs.readFileSync(path.resolve('src/components/auth/AuthGate.jsx'), 'utf8');
  assert.equal(authGate.includes("localStorage.setItem('sso_token'"), false);
});

test('every frontend API route is registered in backend Python routers', () => {
  const apiDir = path.resolve('src/api');
  const backendDir = path.resolve('../vps-server/app');
  const collectPy = (dir) => fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === '__pycache__' ? [] : collectPy(full);
    return entry.name.endsWith('.py') ? [fs.readFileSync(full, 'utf8')] : [];
  });
  const backendCode = collectPy(backendDir).join('\n');

  const routeRegex = /apiClient\(\s*['"`](\/api\/[^'"`?$]+)/g;
  for (const file of fs.readdirSync(apiDir)) {
    if (!file.endsWith('.js')) continue;
    const content = fs.readFileSync(path.join(apiDir, file), 'utf8');
    let match;
    while ((match = routeRegex.exec(content)) !== null) {
      const normalized = match[1].replace(/\$\{[^}]+\}/g, '{');
      const prefix = normalized.split('{')[0];
      assert.ok(backendCode.includes(prefix), `Missing backend route for ${match[1]} in ${file}`);
    }
  }
});
