/** @type {import('next').NextConfig} */

// The browser calls /api/v1/... on the same address it loaded the site from, and the
// Next.js server forwards those calls to FastAPI. Only port 3000 has to be reachable,
// which is what makes VS Code port forwarding (and later a single public domain) work.
const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

const dev = process.env.NODE_ENV === "development";
const originOf = (url) => (url && /^https?:/.test(url) ? [new URL(url).origin] : []);

// Where the pages may load things from. Everything else is refused by the browser, so injected code could not fetch
// its own scripts or send data away. Next.js and the theme script are inline, hence 'unsafe-inline' for scripts.
const policy = {
  "default-src": ["'self'"],
  "script-src": ["'self'", "'unsafe-inline'", ...(dev ? ["'unsafe-eval'"] : [])],
  "style-src": ["'self'", "'unsafe-inline'"],
  "img-src": ["'self'", "data:", "blob:"],
  "font-src": ["'self'"],
  // the map's style, tiles and place names, plus any map or API address set in .env
  "connect-src": ["'self'", "https://*.cartocdn.com", ...originOf(process.env.NEXT_PUBLIC_MAP_STYLE),
    ...originOf(process.env.NEXT_PUBLIC_MAP_STYLE_LIGHT), ...originOf(process.env.NEXT_PUBLIC_API_URL),
    ...(dev ? ["ws:"] : [])],
  "worker-src": ["'self'", "blob:"], // the map draws in a background worker
  "child-src": ["blob:"],
  "object-src": ["'none'"],
  "base-uri": ["'self'"],
  "form-action": ["'self'"],
  "frame-ancestors": ["'none'"],
};

const securityHeaders = [
  { key: "Content-Security-Policy", value: Object.entries(policy).map(([k, v]) => `${k} ${v.join(" ")}`).join("; ") },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
];

const nextConfig = {
  poweredByHeader: false,
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${BACKEND_URL}/api/v1/:path*` }];
  },
};

export default nextConfig;
