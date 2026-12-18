import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { createHash } from "node:crypto";
import { readDocument } from "./current-layers.mjs";
import { launch } from "../tools/browser.mjs";
const BASE = "https://pad-input.localhost/index.html";
const hash = (raw) => createHash("sha256").update(raw).digest("hex");
const fileHash = (file) => hash(readFileSync(file));
const read = (out, file) =>
  JSON.parse(readFileSync(join(out, file + ".json"), "utf8"));
const save = (out, file, d) =>
  writeFileSync(join(out, file + ".json"), JSON.stringify(d, null, 2) + "\n");
const primary = { width: 768, height: 1150 };
const keyOf = (a) => JSON.stringify([a.selector, a.kind, a.value ?? null]);
const by = (items, fn) => [...new Map(items.map((x) => [fn(x), x])).values()];
function safeTitle(s) {
  return (
    String(s)
      .replace(/[^\p{L}\p{N}_-]/gu, "-")
      .slice(0, 28) || "screen"
  );
}
function validateSteps(steps) {
  if (!Array.isArray(steps)) throw Error("steps must be an array");
  for (const a of steps) {
    if (
      !a ||
      typeof a.selector !== "string" ||
      !a.selector.trim() ||
      ![
        "click",
        "check",
        "uncheck",
        "select",
        "fill",
        "press",
        "waitFor",
        "assertText",
        "hover",
      ].includes(a.kind)
    )
      throw Error("unsupported journey step");
    if (
      ["select", "fill", "press", "assertText"].includes(a.kind) &&
      typeof a.value !== "string"
    )
      throw Error("step needs value");
  }
  return steps;
}
export function casesOf(config) {
  const cases = config?.journeys ?? [];
  if (!Array.isArray(cases)) throw Error("journeys must be an array");
  return cases.map((j, i) => ({
    name: String(j.name || "case-" + i),
    steps: validateSteps(j.steps),
  }));
}
export function limitsOf(config = {}) {
  const limits = {
    states: 40,
    actions: 180,
    depth: 7,
    settleMs: 80,
    ...config.limits,
  };
  for (const [key, n] of Object.entries(limits))
    if (!Number.isSafeInteger(n) || n < (key === "settleMs" ? 0 : 1))
      throw Error("invalid limit: " + key);
  return limits;
}

async function start(browser, raw, viewport, settle) {
  const context = await browser.newContext({
    offline: true,
    serviceWorkers: "block",
    acceptDownloads: false,
    locale: "zh-CN",
    timezoneId: "Asia/Shanghai",
    viewport,
    reducedMotion: "reduce",
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();
  const effects = {
    downloads: [],
    popups: [],
    dialogs: [],
    blocked: [],
    errors: [],
  };
  const clean = (url) => {
    try {
      const u = new URL(url);
      return u.protocol + "//" + u.host + u.pathname;
    } catch {
      return "unknown";
    }
  };
  await context.route("**/*", async (route) => {
    const req = route.request(),
      url = new URL(req.url());
    if (
      url.origin === new URL(BASE).origin &&
      url.pathname === "/index.html" &&
      req.method() === "GET" &&
      req.isNavigationRequest() &&
      req.frame() === page.mainFrame()
    )
      return route.fulfill({
        status: 200,
        contentType: "text/html; charset=utf-8",
        body: raw,
      });
    effects.blocked.push({ url: clean(url), kind: req.resourceType() });
    return route.abort();
  });
  if (context.routeWebSocket)
    await context.routeWebSocket("**/*", (socket) => {
      effects.blocked.push({ url: clean(socket.url()), kind: "websocket" });
      socket.close();
    });
  page.on("popup", async (p) => {
    effects.popups.push(clean(p.url()));
    await p.close().catch(() => {});
  });
  page.on("dialog", async (d) => {
    effects.dialogs.push({ type: d.type(), message: d.message() });
    await d.dismiss().catch(() => {});
  });
  page.on("download", async (d) => {
    effects.downloads.push(d.suggestedFilename());
    await d.cancel().catch(() => {});
  });
  page.on("pageerror", (e) => effects.errors.push(e.message.slice(0, 500)));
  page.on("console", (m) => {
    if (m.type() === "error") effects.errors.push(m.text().slice(0, 500));
  });
  page.setDefaultTimeout(2600);
  // Test-only clock and random sequence. Nothing is appended to the delivered scripts.
  await page.clock.setFixedTime(new Date("2026-01-15T02:00:00.000Z"));
  await context.addInitScript(() => {
    let seed = 49;
    Math.random = () => (seed = Math.imul(seed, 16807) >>> 0) / 4294967296;
  });
  async function ready() {
    await page.evaluate(async () => {
      await Promise.race([
        document.fonts.ready,
        new Promise((r) => setTimeout(r, 1200)),
      ]);
      await new Promise((r) =>
        requestAnimationFrame(() => requestAnimationFrame(r)),
      );
    });
    if (settle) await page.waitForTimeout(settle);
  }
  async function act(a) {
    const loc = page.locator(a.selector);
    if ((await loc.count()) !== 1)
      throw Error("selector must match exactly once: " + a.selector);
    if (a.kind === "select") await loc.selectOption({ value: a.value });
    else if (a.kind === "assertText") {
      if (!(await loc.innerText()).includes(a.value))
        throw Error("expected text missing: " + a.selector);
    } else if (a.kind === "fill" || a.kind === "press")
      await loc[a.kind](a.value);
    else if (a.kind === "waitFor") await loc.waitFor({ state: "visible" });
    else await loc[a.kind]();
    await ready();
  }
  try {
    await page.goto(BASE, { waitUntil: "domcontentloaded", timeout: 12000 });
    await ready();
  } catch (error) {
    await context.close();
    throw error;
  }
  return { page, effects, act, close: () => context.close() };
}
async function inspect(session) {
  const state = await session.page.evaluate(readDocument);
  const fingerprint = hash(JSON.stringify(state.business));
  const button = state.data.find(
    (n) => n.role === "button" || n.role === "navitem" || n.role === "title",
  );
  return {
    ...state,
    fingerprint,
    exampleStyle: button?.style,
    designActive: await session.page.evaluate(() => {
      const s = document.getElementById("pad-skill-design");
      return Boolean(
        s?.sheet?.cssRules.length > 0 &&
        getComputedStyle(document.documentElement)
          .getPropertyValue("--pad-primary")
          .trim(),
      );
    }),
  };
}
function issuesOf(state, fx) {
  const issues = [];
  if (fx.errors.length) issues.push("runtime-error");
  if (fx.blocked.length) issues.push("external-or-missing-resource");
  if (fx.popups.length) issues.push("popup-needs-local-adaptation");
  if (state.media.some((i) => !i.loaded)) issues.push("missing-image");
  if (state.uninspected.length) issues.push("frame-or-shadow-tree");
  if (!state.business.text.length && !state.business.controls.length)
    issues.push("empty-or-unsupported");
  return issues;
}
async function shot(session, out, dir, name) {
  const rel = dir + "/" + name + ".png";
  const file = join(out, rel);
  await session.page.screenshot({
    path: file,
    fullPage: true,
    animations: "disabled",
    caret: "hide",
    timeout: 12000,
  });
  return { file: rel, sha256: fileHash(file) };
}
function traceRow(state) {
  return {
    route: state.route,
    title: state.title,
    dialog: state.dialog,
    fingerprint: state.fingerprint,
  };
}
async function walk(browser, raw, view, steps, settle) {
  const session = await start(browser, raw, view, settle);
  const trace = [];
  try {
    let state = await inspect(session);
    trace.push(traceRow(state));
    for (const a of steps) {
      await session.act(a);
      state = await inspect(session);
      trace.push(traceRow(state));
    }
    return { session, state, trace };
  } catch (e) {
    await session.close();
    throw e;
  }
}

export async function scan(input, out, config = {}) {
  const raw = readFileSync(input),
    sourceHash = hash(raw);
  const browser = await launch();
  const limits = limitsOf(config),
    cases = casesOf(config);
  const states = new Map(),
    scenarios = [],
    failure = [],
    screens = [],
    steps = [],
    inactive = [],
    pending = [];
  const queue = [
    { name: "initial", steps: [] },
    ...cases.flatMap((j) =>
      j.steps.map((s, i) => ({
        name: j.name + "-" + (i + 1),
        steps: j.steps.slice(0, i + 1),
        explicit: true,
      })),
    ),
  ];
  const filled = new Set(),
    tried = new Set(),
    deferred = [];
  let started = 0;
  const dir = "source-journeys";
  mkdirSync(join(out, dir), { recursive: true });
  save(out, "manifest", {
    sha256: sourceHash,
    encoding: "UTF-8",
    bytes: raw.length,
    viewport: primary,
    limits,
    scripts: (raw.toString().match(/<script(?:\s|>)/gi) || []).length,
    styleBlocks: (raw.toString().match(/<style(?:\s|>)/gi) || []).length,
    network: "offline; local HTML and embedded media",
    browser: browser.version(),
  });
  try {
    while (queue.length) {
      const job = queue.shift();
      const jobKey = JSON.stringify(job.steps.map(keyOf));
      if (tried.has(jobKey)) continue;
      tried.add(jobKey);
      if (
        !job.explicit &&
        (job.steps.length > limits.depth || started >= limits.actions + 1)
      ) {
        deferred.push({
          source: job.origin,
          action: job.steps.at(-1),
          reason: "journey-limit",
        });
        continue;
      }
      started++;
      let result;
      try {
        result = await walk(browser, raw, primary, job.steps, limits.settleMs);
        const { state, session, trace } = result;
        const fx = session.effects;
        const key = "s" + String(scenarios.length).padStart(3, "0");
        const issues = issuesOf(state, fx);
        if (job.origin && trace.at(-2)?.fingerprint !== job.origin)
          issues.push("non-repeatable-precondition");
        const scenario = {
          key,
          name: job.name,
          steps: job.steps,
          trace,
          effects: fx,
          issues,
        };
        scenarios.push(scenario);
        if (issues.length) failure.push({ key, issues });
        steps.push({ key, ...traceRow(state) });
        const last = job.steps.at(-1);
        if (last?.kind === "fill")
          filled.add((trace.at(-2)?.fingerprint || "") + ":" + last.selector);
        if (!states.has(state.fingerprint)) {
          const id = "state-" + String(states.size).padStart(3, "0");
          const image = await shot(
            session,
            out,
            dir,
            id + "-" + safeTitle(state.title),
          );
          const entry = {
            id,
            ...traceRow(state),
            key,
            steps: job.steps,
            image,
          };
          save(out, "source-" + id, state);
          if (!states.size) save(out, "source-ast", state);
          states.set(state.fingerprint, entry);
          screens.push(entry);
          inactive.push(...state.disabled.map((x) => ({ id, ...x })));
          pending.push(
            ...state.pending.map((a) => ({
              ...a,
              origin: state.fingerprint,
              state: id,
            })),
          );
          if (states.size > limits.states)
            failure.push({ key, issues: ["state-limit"] });
          else
            for (const action of state.actions) {
              if (!job.explicit || job.steps.length <= limits.depth)
                queue.push({
                  origin: state.fingerprint,
                  name: id + "-action",
                  steps: [...job.steps, action],
                });
              else
                deferred.push({
                  source: state.fingerprint,
                  action,
                  reason: "journey-limit",
                });
            }
        }
      } catch (e) {
        failure.push({
          name: job.name,
          steps: job.steps,
          error: e.message.slice(0, 1000),
        });
      } finally {
        if (result) await result.session.close();
      }
    }
  } finally {
    await browser.close();
  }
  const unvisited = pending.filter(
    (a) =>
      a.reason !== "needs-input-case" ||
      !filled.has(a.origin + ":" + a.selector),
  );
  const unchanged = scenarios
    .filter(
      (s) =>
        s.trace.length > 1 &&
        s.trace.at(-2).fingerprint === s.trace.at(-1).fingerprint &&
        !s.effects.downloads.length &&
        !s.effects.dialogs.length,
    )
    .map((s) => s.key);
  const unsupported = unvisited;
  const pass =
    !!screens.length &&
    !failure.length &&
    !deferred.length &&
    !unsupported.length &&
    sourceHash === fileHash(input);
  const report = {
    sha256: sourceHash,
    pass,
    limits,
    scenarios,
    screens,
    steps,
    inactive,
    failure,
    coverage: { deferred, unvisited, unchanged },
    downloads: scenarios.flatMap((x) => x.effects.downloads),
    popups: scenarios.flatMap((x) => x.effects.popups),
  };
  save(out, "source-journeys", report);
  save(out, "scope", {
    supported: pass,
    states: screens.length,
    uniqueActions: scenarios.length - 1,
    unsupported,
    deferred,
    failure,
  });
  save(out, "states", screens);
  console.log(
    JSON.stringify({
      scan: pass,
      states: screens.length,
      paths: scenarios.length,
      errors: failure.length,
      unvisited: unvisited.length,
      deferred: deferred.length,
    }),
  );
  return report;
}

function quality(before, after) {
  const prior = new Map(before.overflow.map((o) => [o.selector, o.amount]));
  const extra = after.overflow.filter(
    (o) => o.amount > (prior.get(o.selector) || 0) + 2,
  );
  const collisions = [];
  // Native modal dialogs render over an inert page. Compare controls within
  // the active layer, retaining the full underlying page in the business trace.
  const active = new Set(
    [...after.actions, ...after.pending].map((x) => x.selector),
  );
  const controls = after.business.controls.filter(
    (c) => !c.disabled && (!after.dialog || active.has(c.selector)),
  );
  const positions = (s) => new Map(s.data.map((d) => [d.selector, d.rect]));
  const a = positions(before),
    b = positions(after);
  function overlap(p, q) {
    if (!p || !q) return 0;
    const w = Math.max(
      0,
      Math.min(p.x + p.width, q.x + q.width) - Math.max(p.x, q.x),
    );
    const h = Math.max(
      0,
      Math.min(p.y + p.height, q.y + q.height) - Math.max(p.y, q.y),
    );
    return (
      (w * h) / Math.max(1, Math.min(p.width * p.height, q.width * q.height))
    );
  }
  for (let i = 0; i < controls.length; i++)
    for (let j = i + 1; j < controls.length; j++) {
      const x = controls[i].selector,
        y = controls[j].selector;
      if (
        overlap(b.get(x), b.get(y)) > 0.3 &&
        overlap(a.get(x), a.get(y)) < 0.1
      )
        collisions.push([x, y]);
    }
  const clipped = after.data.filter(
    (n) =>
      n.role &&
      n.rect.x > after.width + 2 &&
      a.get(n.selector)?.x < before.width,
  );
  const pass =
    after.designActive &&
    !extra.length &&
    !collisions.length &&
    !clipped.length &&
    after.scrollWidth <= after.width + 2;
  return {
    pass,
    designActive: after.designActive,
    horizontalOverflow: Math.max(0, after.scrollWidth - after.width),
    newOverflow: extra,
    collisions,
    clipped: clipped.map((n) => n.selector),
  };
}

export async function replay(input, out, config = {}) {
  const source = read(out, "source-journeys");
  if (!source.pass) throw Error("source journeys failed");
  const original = readFileSync(input),
    sample = readFileSync(join(out, "design.html")),
    sha256 = hash(sample);
  if (source.sha256 !== hash(original))
    throw Error("input changed after scanning");
  const browser = await launch(),
    scenarios = [],
    screens = [],
    steps = [],
    errors = [],
    layouts = [],
    qa = [],
    seen = new Set();
  const same = (x, y) => JSON.stringify(x) === JSON.stringify(y);
  const settle = source.limits.settleMs;
  const widths = config.viewports || [
    { width: 600, height: 960 },
    { width: 1150, height: 768 },
  ];
  if (
    !Array.isArray(widths) ||
    !widths.length ||
    widths.some(
      (v) =>
        !Number.isInteger(v.width) ||
        !Number.isInteger(v.height) ||
        v.width < 1 ||
        v.height < 1,
    )
  )
    throw Error("invalid secondary viewports");
  mkdirSync(join(out, "design-journeys"), { recursive: true });
  mkdirSync(join(out, "viewports"), { recursive: true });
  try {
    for (const base of source.scenarios) {
      let result;
      try {
        result = await walk(browser, sample, primary, base.steps, settle);
        const { session, state, trace } = result;
        const failures = issuesOf(state, session.effects);
        if (!same(trace, base.trace))
          failures.push("business-or-route-changed");
        if (!same(session.effects, base.effects))
          failures.push("effects-changed");
        if (!state.designActive) failures.push("style-not-applied");
        const key = base.key;
        steps.push({ key, ...traceRow(state) });
        scenarios.push({
          key,
          trace,
          effects: session.effects,
          issues: failures,
        });
        if (failures.length) errors.push({ key, failures });
        const src = source.screens.find((s) => s.key === key);
        if (src) {
          const before = read(out, "source-" + src.id);
          const check = quality(before, state);
          const image = await shot(
            session,
            out,
            "design-journeys",
            src.id + "-" + safeTitle(state.title),
          );
          screens.push({ id: src.id, key, ...traceRow(state), image });
          save(out, "design-" + src.id, state);
          qa.push({
            id: src.id,
            key,
            ...check,
            changedPixels: src.image.sha256 !== image.sha256,
          });
          seen.add(src.id);
        }
      } catch (e) {
        errors.push({ key: base.key, error: e.message.slice(0, 1000) });
      } finally {
        if (result) await result.session.close();
      }
    }
    for (const view of widths)
      for (const target of source.screens) {
        let run;
        const item = { id: target.id, viewport: view, pass: false };
        try {
          const scan = await walk(
            browser,
            original,
            view,
            target.steps,
            settle,
          );
          const sourceView = scan.state,
            trace = scan.trace,
            fx = scan.session.effects;
          await scan.session.close();
          run = await walk(browser, sample, view, target.steps, settle);
          const { state, session } = run,
            summary = quality(sourceView, state),
            issues = issuesOf(state, session.effects);
          const image = await shot(
            session,
            out,
            "viewports",
            view.width + "x" + view.height + "-" + target.id,
          );
          const matched = same(trace, run.trace) && same(fx, session.effects);
          Object.assign(item, {
            ...summary,
            matched,
            issues,
            image,
            fingerprint: state.fingerprint,
            pass: matched && summary.pass && !issues.length,
          });
        } catch (e) {
          item.error = e.message.slice(0, 1000);
        } finally {
          if (run) await run.session.close();
        }
        layouts.push(item);
      }
  } finally {
    await browser.close();
  }
  const pass =
    !errors.length &&
    source.scenarios.length === scenarios.length &&
    seen.size === source.screens.length &&
    same(source.steps, steps);
  const report = {
    sha256,
    pass,
    steps,
    screens,
    errors,
    scenarios,
    downloads: scenarios.flatMap((x) => x.effects.downloads),
    popups: scenarios.flatMap((x) => x.effects.popups),
  };
  save(out, "design-journeys", report);
  const qaPass =
    pass && qa.every((q) => q.pass) && qa.some((q) => q.changedPixels);
  const layoutPass =
    pass &&
    layouts.length === widths.length * source.screens.length &&
    layouts.every((x) => x.pass);
  save(out, "design-qa", {
    sha256,
    pass: qaPass,
    interactions: steps,
    checks: qa,
  });
  save(out, "viewports", { sha256, pass: layoutPass, screens: layouts });
  console.log(
    JSON.stringify({
      replay: pass,
      qa: qaPass,
      viewports: layoutPass,
      states: screens.length,
      layouts: layouts.length,
    }),
  );
  return { ...report, pass: pass && qaPass && layoutPass };
}
