import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  DEFAULT_TEST,
  acceptRegressed,
  acceptUnchanged,
  decide,
  sequentialOC,
  testErrors,
} from "../oc.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SITE_REF = path.resolve(HERE, "../data/oc_reference.json");
const LOCAL_REF = path.resolve(HERE, "oc_reference.local.json");

function loadJson(filePath) {
  return JSON.parse(fs.readFileSync(filePath, "utf8"));
}

test("oc.js matches Python exact operating characteristics to 1e-9", () => {
  const refPath = fs.existsSync(SITE_REF) ? SITE_REF : LOCAL_REF;
  const ref = loadJson(refPath);
  assert.ok(ref.grid.length >= 50, "expected at least 50 reference grid points");
  for (const row of ref.grid) {
    const settings = {
      hold: row.hold,
      lost: row.lost,
      false_veto: row.false_veto,
      missed_loss: row.missed_loss,
      max_calls: row.max_calls,
    };
    const got = sequentialOC(row.p, settings);
    assert.ok(
      Math.abs(got.pHold - row.p_hold) < 1e-9,
      `pHold mismatch at p=${row.p}: ${got.pHold} vs ${row.p_hold}`
    );
    assert.ok(
      Math.abs(got.pLost - row.p_lost) < 1e-9,
      `pLost mismatch at p=${row.p}: ${got.pLost} vs ${row.p_lost}`
    );
    assert.ok(
      Math.abs(got.expectedCalls - row.expected_calls) < 1e-9,
      `expectedCalls mismatch at p=${row.p}: ${got.expectedCalls} vs ${row.expected_calls}`
    );
  }
});

test("oc.js matches Python floor acceptance scenarios to 1e-9", () => {
  const ref = loadJson(LOCAL_REF);
  for (const row of ref.floor) {
    const same = acceptUnchanged(row.policy, row.n, row.p, row.test);
    const reg = acceptRegressed(row.policy, row.n, row.p, row.k, row.q, row.test);
    assert.ok(
      Math.abs(same - row.accept_unchanged) < 1e-9,
      `unchanged mismatch for ${row.policy}: ${same} vs ${row.accept_unchanged}`
    );
    assert.ok(
      Math.abs(reg - row.accept_regressed) < 1e-9,
      `regressed mismatch for ${row.policy}: ${reg} vs ${row.accept_regressed}`
    );
  }
});

test("decide and validation match SequentialTest rules", () => {
  assert.equal(decide(5, 0, DEFAULT_TEST), null);
  assert.equal(decide(6, 0, DEFAULT_TEST), true);
  assert.equal(decide(0, 4, DEFAULT_TEST), null);
  assert.equal(decide(0, 5, DEFAULT_TEST), false);
  assert.equal(decide(1, 1, { ...DEFAULT_TEST, hold: 0.8, lost: 0.2, max_calls: 2 }), false);
  assert.ok(testErrors({ ...DEFAULT_TEST, lost: 0.9, hold: 0.9 }).length > 0);
  assert.ok(testErrors({ ...DEFAULT_TEST, max_calls: 0 }).length > 0);
});
