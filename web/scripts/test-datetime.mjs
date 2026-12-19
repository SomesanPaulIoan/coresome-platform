import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const sourcePath = fileURLToPath(new URL("../src/datetime.ts", import.meta.url));
const source = readFileSync(sourcePath, "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.CommonJS,
    target: ts.ScriptTarget.ES2021,
  },
}).outputText;
const module = { exports: {} };
new Function("exports", "module", compiled)(module.exports, module);
const { formatUtcDateTime, parseTimestamp } = module.exports;

const seconds = 1_700_000_000;
const milliseconds = seconds * 1000;
assert.equal(parseTimestamp(seconds)?.getTime(), milliseconds);
assert.equal(parseTimestamp(milliseconds)?.getTime(), milliseconds);
assert.equal(parseTimestamp(String(seconds))?.getTime(), milliseconds);
assert.equal(
  parseTimestamp("2026-12-19T09:00:00+01:00")?.toISOString(),
  "2026-12-19T08:00:00.000Z",
);

const formattedSeconds = formatUtcDateTime(seconds);
const formattedMilliseconds = formatUtcDateTime(milliseconds);
assert.equal(formattedSeconds, formattedMilliseconds);
assert.match(formattedSeconds, /2023/);
assert.match(formattedSeconds, /22:13/);
assert.match(formattedSeconds, /UTC/);
assert.doesNotMatch(formattedSeconds, /1970/);
assert.equal(formatUtcDateTime(null), "—");
assert.equal(formatUtcDateTime(""), "—");
assert.equal(formatUtcDateTime("not-a-date"), "—");
assert.equal(formatUtcDateTime(Number.NaN), "—");
assert.match(
  formatUtcDateTime("2026-12-19T09:00:00+01:00"),
  /08:00 UTC/,
);

console.log("Timestamp parsing and UTC formatting passed");
