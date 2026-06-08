/**
 * config.js
 *
 * Single source of truth for the API base URL.
 *
 * In production: set window.API_BASE via a <script> tag injected by your
 * hosting platform, or use a build step to replace __API_BASE__.
 *
 * Vercel example — add to vercel.json:
 *   "env": { "NEXT_PUBLIC_API_BASE": "https://your-api.railway.app" }
 * Then inject via _document.js or a <script> in index.html:
 *   <script>window.API_BASE = "https://your-api.railway.app";</script>
 *
 * For local dev, this falls back to localhost:8000 automatically.
 */

const API_BASE = window.API_BASE || "http://localhost:8000";
