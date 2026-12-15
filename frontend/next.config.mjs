/** @type {import('next').NextConfig} */

// The browser calls /api/v1/... on the same address it loaded the site from, and the
// Next.js server forwards those calls to FastAPI. Only port 3000 has to be reachable,
// which is what makes VS Code port forwarding (and later a single public domain) work.
const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig = {
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${BACKEND_URL}/api/v1/:path*` }];
  },
};

export default nextConfig;
