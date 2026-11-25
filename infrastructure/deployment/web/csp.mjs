// Emit nginx security headers for the built SPA shell.
// TanStack Start inlines small bootstrap scripts into the shell; they are fixed at build time,
// so the CSP allows exactly those script bodies by hash instead of 'unsafe-inline'.
// Usage: node csp.mjs <path/to/_shell.html> [extra connect-src origins...]
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

const [shellPath, ...extraConnect] = process.argv.slice(2);
if (!shellPath) {
  console.error("usage: node csp.mjs <_shell.html> [connect-src origins...]");
  process.exit(2);
}
const html = readFileSync(shellPath, "utf8");
const hashes = new Set();
for (const match of html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g)) {
  const body = match[1] ?? "";
  if (body.length) hashes.add(`'sha256-${createHash("sha256").update(body, "utf8").digest("base64")}'`);
}

const policy = [
  "default-src 'self'",
  `script-src 'self' ${[...hashes].join(" ")}`.trim(),
  "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
  "font-src 'self' https://fonts.gstatic.com",
  "img-src 'self' data: blob:",
  `connect-src 'self' ${extraConnect.join(" ")}`.trim(),
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

process.stdout.write(
  [
    `add_header Content-Security-Policy "${policy}" always;`,
    `add_header X-Content-Type-Options "nosniff" always;`,
    `add_header Referrer-Policy "strict-origin-when-cross-origin" always;`,
    `add_header X-Frame-Options "DENY" always;`,
    `add_header Permissions-Policy "camera=(), microphone=(), geolocation=(), payment=()" always;`,
    `add_header Cross-Origin-Opener-Policy "same-origin" always;`,
    "",
  ].join("\n"),
);
