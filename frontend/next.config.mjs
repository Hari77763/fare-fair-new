/** @type {import('next').NextConfig} */
const api = process.env.API_INTERNAL_URL || "http://localhost:8000";
export default {
  reactStrictMode: true,
  compress: false, // gzip would buffer server-sent events; let the reverse proxy compress instead
  async rewrites() { return [{ source: "/api/:path*", destination: `${api}/api/:path*` }]; },
};
