import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const root = process.cwd();
const money = readFileSync(join(root, "app/money/page.tsx"), "utf8");
const plan = readFileSync(join(root, "app/plan/page.tsx"), "utf8");
const family = readFileSync(join(root, "app/family/page.tsx"), "utf8");
const styles = readFileSync(join(root, "app/globals.css"), "utf8");

for (const [name, source] of [["Money", money], ["Plan", plan], ["Family", family]]) {
  assert.doesNotMatch(source, /Open workspace/i, `${name} overview should not render a redundant workspace CTA`);
  assert.match(source, /<Link[\s\S]*?href=/, `${name} overview cards must retain semantic Next.js links`);
}

assert.match(money, /areas\.map\(\(area\) => <Link key=\{area\.href\} href=\{area\.href\}/);
assert.match(plan, /areas\.map\(\(area\) => <Link key=\{area\.href\} href=\{area\.href\}/);
assert.match(family, /<Link key=\{area\.href\} href=\{area\.href\} className="ipile-workspace-card"/);
assert.match(styles, /\.ipile-workspace-card:focus-visible/);
assert.match(styles, /prefers-reduced-motion:reduce/);

console.log("Overview navigation-card regression checks passed");
