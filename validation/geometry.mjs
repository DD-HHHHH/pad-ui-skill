/** Compare a nonempty, uniquely identified set of measured layers in design pixels. */
export function compareGeometry(reference, candidate, tolerance = 1) {
  if (!Number.isFinite(tolerance) || tolerance < 0)
    throw Error("invalid tolerance");
  if (!Array.isArray(reference) || !Array.isArray(candidate))
    throw Error("expected arrays of measured layers");
  const failures = [];
  function indexed(rows, side) {
    const result = new Map();
    for (const row of rows) {
      if (!row || typeof row.id !== "string" || !row.id.trim()) {
        failures.push({ side, reason: "invalid-id" });
        continue;
      }
      if (result.has(row.id))
        failures.push({ id: row.id, side, reason: "duplicate" });
      result.set(row.id, row);
    }
    return result;
  }
  const expected = indexed(reference, "reference"),
    actual = indexed(candidate, "candidate");
  if (!expected.size) failures.push({ reason: "empty-reference" });
  for (const id of actual.keys())
    if (!expected.has(id)) failures.push({ id, reason: "unexpected" });
  for (const [id, r] of expected) {
    const a = actual.get(id);
    if (!a) {
      failures.push({ id, reason: "missing" });
      continue;
    }
    for (const k of ["x", "y", "width", "height"]) {
      const size = k === "width" || k === "height";
      // A line may legitimately have a zero extent on one axis.
      if (
        !Number.isFinite(r[k]) ||
        !Number.isFinite(a[k]) ||
        (size && (r[k] < 0 || a[k] < 0)) ||
        Math.abs(r[k] - a[k]) > tolerance
      )
        failures.push({ id, property: k, expected: r[k], actual: a[k] });
    }
  }
  return { pass: failures.length === 0, failures };
}
