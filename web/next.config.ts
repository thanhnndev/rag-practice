import { existsSync } from "node:fs";
import path from "node:path";
import type { NextConfig } from "next";

// The whole project shares one env file at the repository root (../.env).
// Variables already set in the shell win; restart the server after editing it.
// Do not list secrets under `env` below: that inlines them into build output.
const rootEnv = path.resolve(__dirname, "../.env");
if (existsSync(rootEnv)) process.loadEnvFile(rootEnv);

const nextConfig: NextConfig = {};

export default nextConfig;
