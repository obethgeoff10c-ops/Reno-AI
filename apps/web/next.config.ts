import type { NextConfig } from "next";

const isNextCli = process.argv.some((arg) => /(?:^|[\\/])next(?:\.js)?$/.test(arg));

const nextConfig: NextConfig = {
  reactStrictMode: true,
  ...(isNextCli ? { output: "standalone" as const, outputFileTracingRoot: process.cwd() } : {}),
};

export default nextConfig;
