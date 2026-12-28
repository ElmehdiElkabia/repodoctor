// Resolve `require("vscode")` to the fake before the extension loads.
import Module = require("node:module");

const loader = Module as unknown as {
  _resolveFilename: (request: string, ...rest: unknown[]) => string;
};
const original = loader._resolveFilename;
loader._resolveFilename = function (request: string, ...rest: unknown[]): string {
  if (request === "vscode") return require.resolve("./vscode-fake");
  return original.call(this, request, ...rest);
};
