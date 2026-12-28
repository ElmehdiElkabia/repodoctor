import type { NextConfig } from "next";

// Set REPODOCTOR_BASE_PATH (for example "/repodoctor") to host the static
// site under a subpath, such as a GitHub Pages project site. The local
// dashboard served by `repodoctor dashboard` always uses the root.
const basePath = process.env.REPODOCTOR_BASE_PATH ?? "";
if (basePath && !/^(\/[A-Za-z0-9._-]+)+$/.test(basePath)) {
  throw new Error("REPODOCTOR_BASE_PATH must look like /name, without a trailing slash.");
}

const config: NextConfig = {
  output: "export",
  trailingSlash: true,
  devIndicators: false,
  ...(basePath ? { basePath } : {}),
};

export default config;
