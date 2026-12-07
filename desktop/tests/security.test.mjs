import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

test("Electron main process preserves strict security configuration", () => {
  const mainDist = fs.readFileSync(
    path.resolve("dist/main.js"),
    "utf8",
  );
  assert.match(mainDist, /contextIsolation:\s*true/);
  assert.match(mainDist, /nodeIntegration:\s*false/);
  assert.match(mainDist, /sandbox:\s*true/);
  assert.match(mainDist, /webSecurity:\s*true/);
  assert.match(mainDist, /setWindowOpenHandler/);
  assert.match(mainDist, /will-navigate/);
});

test("Electron binary and preload script are present", () => {
  assert.equal(fs.existsSync(path.resolve("dist/preload.js")), true);
  assert.equal(
    fs.existsSync(path.resolve("node_modules/electron/dist/electron.exe")),
    true,
  );
});
