import { readFileSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { compileRequest } from "../core/compile.mjs";
import { compileHTML } from "../core/html-renderer.mjs";

const [request, catalog, approvals, mappings, output, db] =
  process.argv.slice(2);
if (!output)
  throw Error(
    "Usage: node tools/compile.mjs request.json catalog.json approvals.json mappings.json new-output.json [knowledge.sqlite]",
  );
const read = (p) => JSON.parse(readFileSync(p, "utf8").replace(/^\uFEFF/, ""));
const evidence = fileURLToPath(new URL("./evidence.py", import.meta.url));

function compile() {
  // Parse once. The verification process sees exactly the objects used here.
  const bundle = {
    request: read(request),
    catalog: read(catalog),
    approvals: read(approvals),
    mappings: read(mappings),
  };
  const checked = spawnSync(
    process.env.PYTHON || (process.platform === "win32" ? "python" : "python3"),
    [evidence, ...(db ? ["--db", db] : []), "bundle"],
    {
      env: { ...process.env, PYTHONUTF8: "1" },
      input: JSON.stringify(bundle),
      encoding: "utf8",
      maxBuffer: 32 * 1024 * 1024,
    },
  );
  if (checked.error) throw checked.error;
  if (!checked.stdout)
    throw Error(checked.stderr || "Evidence verifier did not return a result");
  const result = JSON.parse(checked.stdout);
  if (
    checked.status !== 0 ||
    result.pass !== true ||
    !Array.isArray(result.sources)
  ) {
    return {
      ready: false,
      blockers: [
        {
          reason: "source-evidence-verification-failed",
          detail: result.errors,
        },
      ],
      outputs: null,
    };
  }
  const renderer = bundle.request.outputs?.includes("html")
    ? compileHTML
    : compileRequest;
  return renderer(
    bundle.request,
    bundle.catalog,
    bundle.approvals,
    bundle.mappings,
    result.sources,
  );
}
let result;
try {
  result = compile();
} catch (e) {
  result = {
    ready: false,
    blockers: [{ reason: "invalid-review-package", detail: e.message }],
    outputs: null,
  };
}
writeFileSync(output, JSON.stringify(result, null, 2) + "\n", { flag: "wx" });
console.log(
  JSON.stringify({ ready: result.ready, blockers: result.blockers }, null, 2),
);
process.exitCode = result.ready ? 0 : 1;
