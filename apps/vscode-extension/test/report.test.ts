import * as assert from "node:assert/strict";
import * as path from "node:path";
import { test } from "node:test";

import {
  MAX_FINDINGS,
  ReportError,
  parseReport,
  plural,
  resolveInside,
  summarize,
} from "../src/report";

const finding = {
  severity: "error",
  code: "missing-env",
  message: "Required variable is not set",
  path: ".env.example",
  line: 2,
  recommendation: "Set it.",
};

test("parses findings from scan JSON and ignores other sections", () => {
  const report = parseReport(
    JSON.stringify({
      root: "/project",
      findings: [finding, { ...finding, severity: "warning", line: null, recommendation: "" }],
      checks: [],
      dependency_map: {},
    }),
  );
  assert.deepEqual(report.findings[0], finding);
  assert.equal(report.findings[1]?.line, null);
  assert.deepEqual(summarize(report.findings), { errors: 1, warnings: 1 });
  assert.equal(parseReport('{"findings": [{"severity": "error", "code": "c", "message": "m", "path": "."}]}').findings[0]?.recommendation, "");
});

test("rejects malformed reports", () => {
  for (const output of [
    "not json",
    "[]",
    '{"findings": {}}',
    '{"findings": [1]}',
    JSON.stringify({ findings: [{ ...finding, severity: "info" }] }),
    JSON.stringify({ findings: [{ ...finding, code: 3 }] }),
    JSON.stringify({ findings: [{ ...finding, line: 0 }] }),
    JSON.stringify({ findings: [{ ...finding, line: 1.5 }] }),
    JSON.stringify({ findings: [{ ...finding, message: "x".repeat(5000) }] }),
    JSON.stringify({ findings: Array(MAX_FINDINGS + 1).fill(finding) }),
  ]) {
    assert.throws(() => parseReport(output), ReportError, output.slice(0, 40));
  }
});

test("keeps finding paths inside the scanned folder", () => {
  const root = path.resolve("/work/project");
  assert.equal(resolveInside(root, "."), root);
  assert.equal(resolveInside(root, "src/app.py"), path.join(root, "src", "app.py"));
  for (const unsafe of ["", "../secret", "a/../../b", "/etc/passwd", "C:/x", "c:x", "a\0b"]) {
    assert.equal(resolveInside(root, unsafe), undefined, unsafe);
  }
});

test("pluralizes counts", () => {
  assert.equal(plural(1, "error"), "1 error");
  assert.equal(plural(0, "warning"), "0 warnings");
});
