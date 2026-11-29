import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
const root = new URL("../", import.meta.url);
const read = (path) => readFileSync(new URL(path, root), "utf8");

test("default deployment retains exact observed hosts and required bindings", () => {
  const config = read("wrangler.toml").split("[env.staging]")[0];
  assert.match(config, /\[vars\]\s*ALLOWED_LOGIN_HOSTS = "idpcvs.peugeot.com,id-dcr.peugeot.com"/);
  assert.match(config, /\[browser\]\s*binding = "BROWSER"/);
  assert.match(config, /\[\[ratelimits\]\]\s*name = "LOGIN_RATE_LIMITER"/);
  assert.match(config, /limit = 3\s*period = 60/);
  assert.doesNotMatch(config, /^API_KEY\s*=/m);
});

test("template declares only an empty secret and excludes local secrets in cloned repo", () => {
  const entries = read(".dev.vars.example").split("\n").filter(line => line && !line.startsWith("#"));
  assert.deepEqual(entries, ["API_KEY="]);
  const ignore = read(".gitignore").split("\n");
  assert.ok(ignore.includes(".dev.vars"));
  assert.ok(ignore.includes(".dev.vars.*"));
  assert.ok(ignore.includes("!.dev.vars.example"));
  assert.ok(ignore.includes(".env"));
  assert.ok(ignore.includes(".env.*"));
});

test("self-contained deployment includes package metadata and notices", () => {
  const pkg = JSON.parse(read("package.json"));
  assert.equal(pkg.scripts.deploy, "wrangler deploy");
  assert.ok(pkg.cloudflare.bindings.API_KEY.description);
  assert.equal(read(".node-version").trim(), "24");
  for (const file of ["LICENSE", "LICENSE-UPSTREAM-MIT", "package-lock.json", "src/index.ts"]) {
    assert.ok(existsSync(new URL(file, root)));
  }
});
