// mold_v0-352: pages that need several flags are left out of the build's routes when any flag is off (so a lane never
// grades a page the build does not serve), and the staff Compute page's usage bars have an accessible name.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const gen = readFileSync(new URL("./gen-packs.mjs", import.meta.url), "utf8");
assert.match(gen, /\{ flags: \["nested_runs", "agent_harness"\], pages: \["\/admin\/programs"\] \}/, "Programs: off unless nested_runs and agent_harness");
assert.match(gen, /\{ flags: \["workspace_recipes", "agent_harness"\], pages: \["\/admin\/recipes", "\/admin\/recipes\/\[id\]"\] \}/, "Recipes: off unless workspace_recipes and agent_harness");
assert.match(gen, /FEATURE_PAGES_ALL\.filter\(\(x\) => x\.flags\.some\(\(f\) => !FEATURE_ON\[f\]\)\)\.flatMap\(\(x\) => x\.pages\)/, "off when any of its flags is off");
for (const [page, flags] of [["admin/programs/page.tsx", ["nested_runs", "agent_harness"]], ["admin/recipes/page.tsx", ["workspace_recipes", "agent_harness"]], ["admin/recipes/[id]/page.tsx", ["workspace_recipes", "agent_harness"]]] as const) {
  const src = readFileSync(new URL(`../web/src/app/${page}`, import.meta.url), "utf8");
  for (const f of flags) assert.match(src, new RegExp(`featureOn\\('${f}'\\)`), `${page} still checks ${f} (keep this list in step with the page)`);
}
console.log("✓ pages needing several flags are left out of the routes when any is off");

const compute = readFileSync(new URL("../web/src/features/admin/compute.tsx", import.meta.url), "utf8");
assert.match(compute, /role='meter' aria-label=\{label\}/, "the usage bar has an accessible name");
assert.equal((compute.match(/<Meter [^>]*label=\{`\$\{[rx]\.label\}: \$\{[rx]\.used\} of \$\{[rx]\.limit\}`\}/g) ?? []).length, 2, "both bars are named by their row");
console.log("✓ the Compute page's usage bars are named");
console.log("off pages and meter: ok");
