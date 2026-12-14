import fs from "node:fs";
import path from "node:path";

const desktopDir = path.resolve(import.meta.dirname, "..");
const repoRoot = path.resolve(desktopDir, "..");
const electronDistDir = path.join(desktopDir, "node_modules", "electron", "dist");
const frontendDistDir = path.join(repoRoot, "frontend", "dist");
const desktopDistDir = path.join(desktopDir, "dist");
const outRoot = path.join(desktopDir, "release", "CyberSleuthAI-win32-unpacked");
const appDir = path.join(outRoot, "resources", "app");

if (!fs.existsSync(electronDistDir)) {
  throw new Error(`Electron runtime directory missing: ${electronDistDir}`);
}
if (!fs.existsSync(path.join(frontendDistDir, "index.html"))) {
  throw new Error(`Frontend production build missing: ${frontendDistDir}`);
}
if (!fs.existsSync(path.join(desktopDistDir, "main.js"))) {
  throw new Error(`Desktop compiled dist missing: ${desktopDistDir}`);
}

fs.rmSync(outRoot, { recursive: true, force: true });
fs.mkdirSync(outRoot, { recursive: true });
fs.cpSync(electronDistDir, outRoot, { recursive: true });

// Remove default Electron placeholder app.asar so Electron boots resources/app directly.
const defaultAsar = path.join(outRoot, "resources", "default_app.asar");
if (fs.existsSync(defaultAsar)) {
  fs.rmSync(defaultAsar, { force: true });
}

fs.mkdirSync(appDir, { recursive: true });
const pkg = JSON.parse(fs.readFileSync(path.join(desktopDir, "package.json"), "utf8"));
const prodPkg = {
  name: "cybersleuth-ai",
  productName: "CyberSleuth AI",
  version: pkg.version,
  main: "dist/main.js",
};
fs.writeFileSync(path.join(appDir, "package.json"), JSON.stringify(prodPkg, null, 2), "utf8");
fs.cpSync(desktopDistDir, path.join(appDir, "dist"), { recursive: true });
fs.cpSync(frontendDistDir, path.join(appDir, "frontend", "dist"), { recursive: true });

console.log(`UNPACKED_BUNDLE_READY: ${outRoot}`);
