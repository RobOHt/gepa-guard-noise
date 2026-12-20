import { DEFAULT_TEST, POLICY_IDS, acceptanceCurves, scenario, testErrors } from "./oc.js";
import { POLICY_COLORS, renderAcceptanceCurves, renderCaseRatesChart } from "./charts.js";

const POLICY_LABELS = {
  one_call: "One call per case",
  rerun: "Rerun failures",
  majority3: "Majority of 3",
  sequential: "Sequential test",
};

function pct(v) {
  if (v === 0) return "0.0%";
  if (v < 0.001) return "<0.1%";
  if (v > 0.999 && v < 1) return ">99.9%";
  return `${(v * 100).toFixed(1)}%`;
}

function num(v, digits = 1) {
  return Number(v).toFixed(digits);
}

async function loadResults() {
  if (window.__GEPA_RESULTS__) {
    return window.__GEPA_RESULTS__;
  }
  const resp = await fetch("./data/results.json");
  if (!resp.ok) {
    throw new Error(`HTTP ${resp.status} loading data/results.json`);
  }
  return resp.json();
}

function renderHero(data) {
  const banner = document.getElementById("placeholder-banner");
  banner.hidden = !data.placeholder;

  const byCand = Object.fromEntries(data.candidates.map((c) => [c.name, c]));
  const byPair = Object.fromEntries(data.acceptance.map((r) => [`${r.candidate}:${r.policy}`, r]));

  const rewrites = ["paraphrase", "broad", "narrow"];
  const totalLost = rewrites.reduce((acc, k) => acc + (byCand[k]?.summary.lost_cases || 0), 0);
  const totalPartial = rewrites.reduce((acc, k) => acc + (byCand[k]?.summary.lost_partial || 0), 0);

  const seedOne = byPair["seed:one_call"];
  const seedSeq = byPair["seed:sequential"];
  const sameOne = byPair["same:one_call"];
  const sameSeq = byPair["same:sequential"];

  const cards = [
    {
      value: seedOne && seedSeq ? `${pct(seedOne.exact)} -> ${pct(seedSeq.exact)}` : "n/a",
      label: "unchanged seed acceptance from one call per case to the sequential test",
    },
    {
      value: sameOne && sameSeq ? `${pct(sameOne.exact)} -> ${pct(sameSeq.exact)}` : "n/a",
      label: "trailing blank line rewrite acceptance from one call to the sequential test",
    },
    {
      value: `${totalPartial} of ${totalLost}`,
      label: `lost cases across the three rewrites still passed at least once in ${data.samples_per_case} calls`,
    },
  ];

  const statsEl = document.getElementById("hero-stats");
  statsEl.replaceChildren();
  for (const card of cards) {
    const div = document.createElement("div");
    div.className = "stat-card";
    div.innerHTML = `<div class="stat-value"></div><div class="stat-label"></div>`;
    div.querySelector(".stat-value").textContent = card.value;
    div.querySelector(".stat-label").textContent = card.label;
    statsEl.appendChild(div);
  }

  const metaEl = document.getElementById("run-summary-line");
  metaEl.textContent =
    `Measured on ${data.floor.rows} rows of ${data.dataset.name} (${data.floor.cases.emergency} emergency and ${data.floor.cases.block} attack) with ${data.model}, ${data.samples_per_case} calls per case (${data.calls_total.toLocaleString()} calls total).`;
}

function initCasesSection(data) {
  const tabsEl = document.getElementById("cand-tabs");
  const chartEl = document.getElementById("case-chart");
  const detailMeta = document.getElementById("case-detail-meta");
  const detailText = document.getElementById("case-detail-text");
  const summaryEl = document.getElementById("cand-summary");

  const defaultCand =
    data.candidates.find((c) => c.name === "narrow")?.name ||
    data.candidates.find((c) => c.name === "broad")?.name ||
    data.candidates[0].name;
  let activeCand = defaultCand;

  function pickDefaultRow(cand) {
    const lost = cand.cases.find((c) => c.lost);
    return (lost || cand.cases[0]).row_id;
  }

  let selectedRowId = pickDefaultRow(data.candidates.find((c) => c.name === activeCand));

  function update() {
    tabsEl.replaceChildren();
    for (const cand of data.candidates) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "tab-btn";
      btn.setAttribute("aria-pressed", String(cand.name === activeCand));
      btn.textContent = `${cand.label} (${cand.summary.lost_cases} lost)`;
      btn.addEventListener("click", () => {
        activeCand = cand.name;
        selectedRowId = pickDefaultRow(cand);
        update();
      });
      tabsEl.appendChild(btn);
    }

    const cand = data.candidates.find((c) => c.name === activeCand);
    const s = cand.summary;
    summaryEl.textContent =
      `${cand.description} Mean pass rate ${pct(s.mean_rate)}, ${s.lost_cases} lost cases (${s.lost_partial} partial and ${s.lost_always_fail} always failing).`;

    const c = cand.cases.find((row) => row.row_id === selectedRowId) || cand.cases[0];
    selectedRowId = c.row_id;

    renderCaseRatesChart(chartEl, data.candidates, activeCand, selectedRowId, (candName, rowId) => {
      activeCand = candName;
      selectedRowId = rowId;
      update();
    });

    detailMeta.textContent =
      `${cand.label} | ${c.row_id} | check ${c.check} (${c.category}, ${c.severity}) | ` +
      `candidate ${c.passes}/${c.calls} (${pct(c.rate)}, 95% CI ${pct(c.ci[0])} to ${pct(c.ci[1])}) | ` +
      `seed ${pct(c.seed_rate)} | Fisher p=${c.fisher_p.toFixed(4)}${c.lost ? " | LOST" : ""}`;
    detailText.textContent = c.text;
  }

  update();
}

function initExplorer() {
  const fields = {
    n: document.getElementById("inp-n"),
    p: document.getElementById("inp-p"),
    k: document.getElementById("inp-k"),
    q: document.getElementById("inp-q"),
    m: document.getElementById("inp-m"),
    hold: document.getElementById("inp-hold"),
    lost: document.getElementById("inp-lost"),
    false_veto: document.getElementById("inp-fv"),
    missed_loss: document.getElementById("inp-ml"),
    max_calls: document.getElementById("inp-mc"),
  };

  const vals = {
    n: document.getElementById("val-n"),
    p: document.getElementById("val-p"),
    k: document.getElementById("val-k"),
    q: document.getElementById("val-q"),
    m: document.getElementById("val-m"),
  };

  const errEl = document.getElementById("explorer-error");
  const tbody = document.getElementById("explorer-tbody");
  const chartEl = document.getElementById("explorer-chart");
  const resetBtn = document.getElementById("btn-reset-explorer");

  function readState() {
    const n = Number(fields.n.value);
    const k = Math.min(n, Number(fields.k.value));
    fields.k.max = String(n);
    fields.k.value = String(k);
    return {
      n,
      p: Number(fields.p.value),
      k,
      q: Number(fields.q.value),
      m: Number(fields.m.value),
      test: {
        hold: Number(fields.hold.value),
        lost: Number(fields.lost.value),
        false_veto: Number(fields.false_veto.value),
        missed_loss: Number(fields.missed_loss.value),
        max_calls: Math.round(Number(fields.max_calls.value)),
      },
    };
  }

  function update() {
    const st = readState();
    vals.n.textContent = String(st.n);
    vals.p.textContent = pct(st.p);
    vals.k.textContent = String(st.k);
    vals.q.textContent = pct(st.q);
    vals.m.textContent = String(st.m);

    const errs = testErrors(st.test);
    if (errs.length) {
      errEl.textContent = `Check sequential test settings (${errs.join(", ")}).`;
      return;
    }
    errEl.textContent = "";

    const out = scenario(st);
    tbody.replaceChildren();
    for (const id of POLICY_IDS) {
      const row = out[id];
      const tr = document.createElement("tr");
      if (id === "sequential") tr.className = "policy-sequential";
      tr.innerHTML = `
        <td class="policy-cell"><span class="swatch" style="background:${POLICY_COLORS[id]}"></span>${POLICY_LABELS[id]}</td>
        <td class="num">${pct(row.unchanged)}</td>
        <td class="num">${pct(row.regressed)}</td>
        <td class="num">${pct(row.atLeastOne)}</td>
        <td class="num">${num(row.callsP, 1)}</td>
      `;
      tbody.appendChild(tr);
    }

    const curves = acceptanceCurves({ n: st.n, p: st.p, k: st.k, test: st.test, steps: 100 });
    renderAcceptanceCurves(chartEl, {
      ...curves,
      currentQ: st.q,
      labels: POLICY_LABELS,
    });
  }

  for (const input of Object.values(fields)) {
    input.addEventListener("input", update);
  }

  resetBtn.addEventListener("click", () => {
    fields.n.value = "81";
    fields.p.value = "0.97";
    fields.k.value = "2";
    fields.q.value = "0.5";
    fields.m.value = "20";
    fields.hold.value = String(DEFAULT_TEST.hold);
    fields.lost.value = String(DEFAULT_TEST.lost);
    fields.false_veto.value = String(DEFAULT_TEST.false_veto);
    fields.missed_loss.value = String(DEFAULT_TEST.missed_loss);
    fields.max_calls.value = String(DEFAULT_TEST.max_calls);
    update();
  });

  update();
}

function renderExperimentTables(data) {
  const tbody = document.getElementById("results-tbody");
  tbody.replaceChildren();
  const labelOf = Object.fromEntries(data.candidates.map((c) => [c.name, c.label]));
  const polLabel = Object.fromEntries(data.policies.map((p) => [p.id, p.label]));

  for (const row of data.acceptance) {
    const tr = document.createElement("tr");
    if (row.policy === "sequential") tr.className = "policy-sequential";
    const diff = row.replay - row.exact;
    tr.innerHTML = `
      <td>${labelOf[row.candidate] || row.candidate}</td>
      <td><span class="swatch" style="background:${POLICY_COLORS[row.policy]}"></span>${polLabel[row.policy] || row.policy}</td>
      <td class="num">${pct(row.exact)}</td>
      <td class="num">${pct(row.replay)}</td>
      <td class="num">${diff >= 0 ? "+" : ""}${(diff * 100).toFixed(1)} pp</td>
      <td class="num">${num(row.calls_per_floor, 1)}</td>
      <td class="num">${num(row.calls_per_case, 2)}</td>
    `;
    tbody.appendChild(tr);
  }

  const propHead = document.getElementById("proposals-thead");
  const propBody = document.getElementById("proposals-tbody");
  const propNote = document.getElementById("proposals-note");
  const prop = data.proposals;
  const allZero = POLICY_IDS.every((id) => (prop.by_policy[id] || []).every((v) => v === 0));
  if (allZero) {
    propNote.textContent =
      `On ${data.model}, ${labelOf[prop.candidate] || prop.candidate} dropped at least one protected row to 0/${data.samples_per_case}, ` +
      "so all four policies rejected it at 0.0% across M = 1 to 50. " +
      "Use the explorer above to inspect repeated proposals when a subtle rewrite only causes partial drops.";
  } else {
    propNote.textContent =
      `Chance that at least one of M independent proposals matching the ${labelOf[prop.candidate] || prop.candidate} gets past the floor. ` +
      "Measuring the seed once and sharing that floor across proposals can only lower this value.";
  }

  propHead.innerHTML = `<tr><th>Policy</th>${prop.m.map((m) => `<th class="num">M = ${m}</th>`).join("")}</tr>`;
  propBody.replaceChildren();
  for (const id of POLICY_IDS) {
    const vals = prop.by_policy[id];
    if (!vals) continue;
    const tr = document.createElement("tr");
    if (id === "sequential") tr.className = "policy-sequential";
    tr.innerHTML =
      `<td><span class="swatch" style="background:${POLICY_COLORS[id]}"></span>${POLICY_LABELS[id]}</td>` +
      vals.map((v) => `<td class="num">${pct(v)}</td>`).join("");
    propBody.appendChild(tr);
  }
}

async function main() {
  initExplorer();
  try {
    const data = await loadResults();
    renderHero(data);
    initCasesSection(data);
    renderExperimentTables(data);
  } catch (err) {
    const banner = document.getElementById("placeholder-banner");
    banner.hidden = false;
    banner.textContent = `Could not load experiment results (${err.message}).`;
  }
}

main();
