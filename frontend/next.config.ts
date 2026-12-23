import type { NextConfig } from "next";
const config: NextConfig = {
  devIndicators: false,
  distDir: process.env.TWIGGY_BUILD_DIST || ".next",
  turbopack: { root: process.cwd() },
};
export default config;
