/** @type {import('next').NextConfig} */
const nextConfig = {
  typescript: {
    ignoreBuildErrors: true,
  },
  images: {
    unoptimized: true,
  },
  
  // Proxy API requests to the FastAPI backend
  async rewrites() {
    return [
      {
        // Proxy /api/py/* to the FastAPI backend at localhost:8000
        source: '/api/py/:path*',
        destination: 'http://localhost:8000/:path*',
      },
    ];
  },
}

export default nextConfig
