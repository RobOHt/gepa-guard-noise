// Exact operating characteristics of gepa-guard floor policies.
//
// A protected check on one floor row passes each call with a true pass rate p.
// A policy turns calls into one verdict per case (held or lost). The floor
// measures the seed through the policy, protects the cases the seed held, and
// rejects a candidate when the policy calls any protected case lost.
//
// The sequential test is a port of research/build/oc3.py and of SPEC 3.1. The
// dynamic program walks the states (passes, fails) in the same order as the
// Python dict (passes descending, the pass branch first), so its sums match
// the Python reference to the last bit when both use the same logarithms.

export const DEFAULT_TEST = Object.freeze({
  hold: 0.9,
  lost: 0.5,
  false_veto: 0.001,
  missed_loss: 0.05,
  max_calls: 24,
});

export const POLICY_IDS = Object.freeze(["one_call", "rerun", "majority3", "sequential"]);

/** Return the problems with a test's settings, as in SequentialTest.__post_init__. */
export function testErrors(test) {
  const { hold, lost, false_veto: fv, missed_loss: ml, max_calls: mc } = test;
  const errors = [];
  if (!(lost > 0 && lost < hold && hold < 1)) errors.push("0 < lost < hold < 1");
  if (!(fv > 0 && fv < 1)) errors.push("0 < false_veto < 1");
  if (!(ml > 0 && ml < 1)) errors.push("0 < missed_loss < 1");
  if (!(fv + ml < 1)) errors.push("false_veto + missed_loss < 1");
  if (!(Number.isInteger(mc) && mc >= 1)) errors.push("max_calls >= 1");
  return errors;
}

function checkTest(test) {
  const errors = testErrors(test);
  if (errors.length) throw new RangeError(`invalid sequential test: ${errors.join(", ")}`);
}

function checkRate(p) {
  if (!(p >= 0 && p <= 1)) throw new RangeError(`pass rate must be in [0, 1], got ${p}`);
}

/** Log likelihood ratio steps and Wald boundaries of a sequential test. */
export function testBounds(test = DEFAULT_TEST) {
  checkTest(test);
  return {
    lower: Math.log(test.missed_loss / (1 - test.false_veto)),
    upper: Math.log((1 - test.missed_loss) / test.false_veto),
    passStep: Math.log(test.lost / test.hold),
    failStep: Math.log((1 - test.lost) / (1 - test.hold)),
  };
}

/**
 * Decide one check from its calls so far, as SequentialTest.decide does.
 * Returns true (holds), false (lost) or null (call again).
 */
export function decide(passes, fails, test = DEFAULT_TEST) {
  const { lower, upper, passStep, failStep } = testBounds(test);
  const llr = passes * passStep + fails * failStep;
  if (llr <= lower) return true;
  if (llr >= upper) return false;
  if (passes + fails >= test.max_calls) return llr < 0;
  return null;
}

/**
 * Exact P(holds), P(lost) and E[calls] of the truncated sequential test for one
 * case whose calls pass with probability p.
 */
export function sequentialOC(p, test = DEFAULT_TEST) {
  checkRate(p);
  const { lower: a, upper: b, passStep: sp, failStep: sf } = testBounds(test);
  const mc = test.max_calls;
  const qPass = p;
  const qFail = 1 - p;
  let cur = new Float64Array(mc + 2);
  cur[0] = 1;
  let pHold = 0;
  let pLost = 0;
  let calls = 0;
  for (let n = 0; n < mc; n++) {
    const nxt = new Float64Array(mc + 2);
    for (let s = n; s >= 0; s--) {
      const pr = cur[s];
      if (pr === 0) continue;
      const f = n - s;
      calls += pr;
      for (let branch = 0; branch < 2; branch++) {
        const q = branch === 0 ? qPass : qFail;
        if (q === 0) continue;
        const s2 = branch === 0 ? s + 1 : s;
        const f2 = branch === 0 ? f : f + 1;
        const llr = s2 * sp + f2 * sf;
        const w = pr * q;
        if (llr <= a) pHold += w;
        else if (llr >= b) pLost += w;
        else if (s2 + f2 >= mc) {
          if (llr < 0) pHold += w;
          else pLost += w;
        } else nxt[s2] += w;
      }
    }
    cur = nxt;
  }
  return { pHold, pLost, expectedCalls: calls };
}

/** P(the policy calls a case held) and E[calls] for one case at pass rate p. */
export function policyOC(policy, p, test = DEFAULT_TEST) {
  checkRate(p);
  const miss = 1 - p;
  switch (policy) {
    case "one_call":
      return { hold: p, calls: 1 };
    case "rerun":
      // A failing call is rerun up to 2 more times. The case passes if any call passes.
      return { hold: 1 - miss * miss * miss, calls: 1 + miss + miss * miss };
    case "majority3":
      // Three calls, the case passes if at least two pass.
      return { hold: p * p * p + 3 * p * p * miss, calls: 3 };
    case "sequential": {
      const oc = sequentialOC(p, test);
      return { hold: oc.pHold, calls: oc.expectedCalls };
    }
    default:
      throw new RangeError(`unknown policy ${policy}`);
  }
}

export function holdProbability(policy, p, test = DEFAULT_TEST) {
  return policyOC(policy, p, test).hold;
}

export function expectedCalls(policy, p, test = DEFAULT_TEST) {
  return policyOC(policy, p, test).calls;
}

/** (1 - x)^n computed without rounding 1 - x first. */
export function powOneMinus(x, n) {
  if (n === 0) return 1;
  if (x >= 1) return 0;
  return Math.exp(n * Math.log1p(-x));
}

/**
 * Chance one protected case lets a candidate through. The seed is measured
 * through the same policy, so the case is protected with probability hSeed,
 * and a protected case passes the candidate with probability hCand.
 */
export function caseFactor(hSeed, hCand) {
  return 1 - hSeed * (1 - hCand);
}

/**
 * Exact floor acceptance for measured per case rates. Each case contributes
 * (1 - h(seed)) + h(seed) * h(candidate), with h the policy's hold probability.
 */
export function floorAcceptance(policy, seedRates, candRates, test = DEFAULT_TEST) {
  if (seedRates.length !== candRates.length) throw new RangeError("rate lists differ in length");
  const memo = new Map();
  const h = (p) => {
    if (!memo.has(p)) memo.set(p, holdProbability(policy, p, test));
    return memo.get(p);
  };
  let accept = 1;
  for (let i = 0; i < seedRates.length; i++) accept *= caseFactor(h(seedRates[i]), h(candRates[i]));
  return accept;
}

/** Floor acceptance of a rewrite that changed nothing: n cases at pass rate p for seed and rewrite. */
export function acceptUnchanged(policy, n, p, test = DEFAULT_TEST) {
  const h = holdProbability(policy, p, test);
  return powOneMinus(h * (1 - h), n);
}

/**
 * Floor acceptance of a rewrite that lost k of n cases. The seed passes every
 * case with rate p. The rewrite keeps rate p on n - k cases and drops to q on k.
 */
export function acceptRegressed(policy, n, p, k, q, test = DEFAULT_TEST) {
  if (!(Number.isInteger(k) && k >= 0 && k <= n)) throw new RangeError("k must be an integer in [0, n]");
  const hp = holdProbability(policy, p, test);
  const hq = holdProbability(policy, q, test);
  return powOneMinus(hp * (1 - hp), n - k) * powOneMinus(hp * (1 - hq), k);
}

/** Chance that at least one of m independent proposals with acceptance a gets through. */
export function atLeastOne(a, m) {
  if (m === 0 || a === 0) return 0;
  if (a >= 1) return 1;
  return -Math.expm1(m * Math.log1p(-a));
}

/** Wilson score interval for k passes in n calls (95% by default). */
export function wilson(k, n, z = 1.959963984540054) {
  if (n === 0) return [0, 1];
  const phat = k / n;
  const z2 = z * z;
  const denom = 1 + z2 / n;
  const center = (phat + z2 / (2 * n)) / denom;
  const half = (z * Math.sqrt((phat * (1 - phat)) / n + z2 / (4 * n * n))) / denom;
  return [Math.max(0, center - half), Math.min(1, center + half)];
}

/**
 * Everything the explorer shows, for each policy. n floor cases, the seed and
 * an unchanged rewrite pass each with rate p, the regressed rewrite drops k of
 * them to rate q, and m proposals like it are tried.
 */
export function scenario({ n, p, k, q, m, test = DEFAULT_TEST }) {
  const result = {};
  for (const policy of POLICY_IDS) {
    const atP = policyOC(policy, p, test);
    const atQ = policyOC(policy, q, test);
    const unchanged = powOneMinus(atP.hold * (1 - atP.hold), n);
    const regressed = powOneMinus(atP.hold * (1 - atP.hold), n - k) * powOneMinus(atP.hold * (1 - atQ.hold), k);
    result[policy] = {
      holdP: atP.hold,
      holdQ: atQ.hold,
      callsP: atP.calls,
      callsQ: atQ.calls,
      unchanged,
      regressed,
      atLeastOne: atLeastOne(regressed, m),
    };
  }
  return result;
}

/** Acceptance of the regressed rewrite against q on a grid, one array per policy. */
export function acceptanceCurves({ n, p, k, test = DEFAULT_TEST, steps = 100 }) {
  const qs = Array.from({ length: steps + 1 }, (_, i) => i / steps);
  const curves = {};
  for (const policy of POLICY_IDS) {
    const hp = holdProbability(policy, p, test);
    const base = powOneMinus(hp * (1 - hp), n - k);
    curves[policy] = qs.map((q) => base * powOneMinus(hp * (1 - holdProbability(policy, q, test)), k));
  }
  return { qs, curves };
}
