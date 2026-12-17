import { readFileSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { scan, replay } from "../core/prototype.mjs";
const [input, folder, phase = "scan", settings] = process.argv.slice(2);
if (!input || !folder || !["scan", "replay"].includes(phase))
  throw Error(
    "usage: node tools/prototype.mjs input.html directory [scan|replay] [cases.json]",
  );
const config = settings ? JSON.parse(readFileSync(settings, "utf8")) : {};
mkdirSync(folder, { recursive: true });
const report = await (phase === "scan" ? scan : replay)(
  resolve(input),
  resolve(folder),
  config,
);
if (!report.pass) process.exitCode = 1;
