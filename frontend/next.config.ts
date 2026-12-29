
import type { NextConfig } from "next";

const apiOrigin = (
  process.env.FLOTIQ_API_ORIGIN ||
  "http://127.0.0.1:8000"
).replace(/\/+$/, "");

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,

  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },

  async redirects() {
    return [
      { source: "/flota", destination: "/dashboard?seccion=vehiculos", permanent: false },
      { source: "/recargas", destination: "/dashboard?seccion=vehiculos", permanent: false },
      { source: "/cargadores", destination: "/dashboard?seccion=cargadores", permanent: false },
      { source: "/resultados", destination: "/dashboard?seccion=energia", permanent: false },
      { source: "/escenarios", destination: "/dashboard?seccion=escenarios", permanent: false },
      { source: "/planificacion", destination: "/dashboard?seccion=resumen", permanent: false },
    ];
  },

  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${apiOrigin}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
