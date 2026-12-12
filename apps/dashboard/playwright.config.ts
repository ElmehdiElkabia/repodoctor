import { defineConfig, devices } from "@playwright/test";

const port = 18765;
const python = process.env.REPODOCTOR_PYTHON ?? "python";

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  use: { baseURL: `http://127.0.0.1:${port}`, ...devices["Desktop Chrome"] },
  webServer: {
    command: `"${python}" -m repodoctor dashboard ../../examples/dependency-map --assets out --port ${port}`,
    url: `http://127.0.0.1:${port}/dashboard/`,
    reuseExistingServer: false,
  },
});
