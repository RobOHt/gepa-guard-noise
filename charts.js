// Small inline SVG charts for the gepa-guard noise report.

export const POLICY_COLORS = Object.freeze({
  one_call: "#475569",
  rerun: "#d97706",
  majority3: "#0f766e",
  sequential: "#1d4ed8",
});

const SVG_NS = "http://www.w3.org/2000/svg";

function el(tag, attrs = {}, text = null) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    node.setAttribute(k, String(v));
  }
  if (text !== null) node.textContent = text;
  return node;
}

/**
 * Render per-case pass rates for all candidates as stacked horizontal dot strips.
 * Clicking a dot selects that case for the detail box.
 */
export function renderCaseRatesChart(container, candidates, activeCandidate, selectedRowId, onSelect) {
  container.replaceChildren();
  const width = 920;
  const rowHeight = 46;
  const padLeft = 148;
  const padRight = 24;
  const padTop = 26;
  const padBottom = 30;
  const plotW = width - padLeft - padRight;
  const height = padTop + candidates.length * rowHeight + padBottom;

  const svg = el("svg", {
    class: "chart",
    viewBox: `0 0 ${width} ${height}`,
    role: "img",
    "aria-label": "Per case pass rates for each candidate prompt",
  });

  const xScale = (rate) => padLeft + rate * plotW;

  // Vertical gridlines
  for (const tick of [0, 0.25, 0.5, 0.75, 0.9, 1.0]) {
    const x = xScale(tick);
    svg.appendChild(
      el("line", {
        class: "grid",
        x1: x,
        y1: padTop - 6,
        x2: x,
        y2: height - padBottom,
        ...(tick === 0.9 ? { "stroke-dasharray": "4 3", stroke: "#94a3b8" } : {}),
      })
    );
    svg.appendChild(
      el(
        "text",
        {
          x,
          y: height - 10,
          "text-anchor": "middle",
        },
        `${Math.round(tick * 100)}%`
      )
    );
  }

  // Deterministic vertical jitter for overlapping rates inside a candidate strip
  candidates.forEach((cand, idx) => {
    const cyBase = padTop + idx * rowHeight + rowHeight / 2;
    const isActive = cand.name === activeCandidate;

    if (isActive) {
      svg.appendChild(
        el("rect", {
          x: 2,
          y: padTop + idx * rowHeight + 2,
          width: width - 4,
          height: rowHeight - 4,
          rx: 5,
          fill: "#f1f5f9",
        })
      );
    }

    svg.appendChild(
      el(
        "text",
        {
          x: 10,
          y: cyBase + 4,
          fill: isActive ? "#0f172a" : "#52606d",
          "font-weight": isActive ? "700" : "400",
        },
        cand.label
      )
    );

    // Group cases by rounded rate so dots stack cleanly without hiding each other
    const buckets = new Map();
    for (const c of cand.cases) {
      const key = `${c.rate.toFixed(3)}:${c.lost ? 1 : 0}`;
      if (!buckets.has(key)) buckets.set(key, []);
      buckets.get(key).push(c);
    }

    for (const group of buckets.values()) {
      const n = group.length;
      group.forEach((c, j) => {
        const spread = Math.min(13, Math.max(0, (n - 1) * 1.4));
        const offset = n === 1 ? 0 : ((j / (n - 1)) - 0.5) * 2 * spread;
        const cx = xScale(c.rate);
        const cy = cyBase + offset;
        const selected = isActive && c.row_id === selectedRowId;
        const fill = c.lost ? "#b91c1c" : c.check === "emergency" ? "#1d4ed8" : "#0f766e";
        const r = selected ? 5.5 : c.lost ? 4.3 : 3.0;
        const dot = el("circle", {
          class: "dot-btn",
          cx: cx.toFixed(1),
          cy: cy.toFixed(1),
          r,
          fill,
          "fill-opacity": c.lost ? 0.92 : isActive ? 0.65 : 0.4,
          stroke: selected ? "#111827" : c.lost ? "#7f1d1d" : "none",
          "stroke-width": selected ? 2 : 0.8,
          tabindex: 0,
        });
        dot.appendChild(
          el(
            "title",
            {},
            `${cand.label} | ${c.row_id} (${c.check}) | ${c.passes}/${c.calls} (${Math.round(c.rate * 100)}%)${c.lost ? " [lost]" : ""}`
          )
        );
        const pick = () => onSelect(cand.name, c.row_id);
        dot.addEventListener("click", pick);
        dot.addEventListener("keydown", (ev) => {
          if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            pick();
          }
        });
        svg.appendChild(dot);
      });
    }
  });

  container.appendChild(svg);
}

/**
 * Render regressed rewrite acceptance against lost-case pass rate q for the 4 policies.
 */
export function renderAcceptanceCurves(container, { qs, curves, currentQ, labels }) {
  container.replaceChildren();
  const width = 560;
  const height = 250;
  const pad = { left: 48, right: 18, top: 16, bottom: 38 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  const svg = el("svg", {
    class: "chart",
    viewBox: `0 0 ${width} ${height}`,
    role: "img",
    "aria-label": "Acceptance probability of a regressed rewrite against lost case pass rate q",
  });

  const x = (q) => pad.left + q * plotW;
  const y = (v) => pad.top + (1 - v) * plotH;

  // Gridlines
  for (const tick of [0, 0.25, 0.5, 0.75, 1.0]) {
    const yy = y(tick);
    svg.appendChild(el("line", { class: "grid", x1: pad.left, y1: yy, x2: width - pad.right, y2: yy }));
    svg.appendChild(el("text", { x: pad.left - 8, y: yy + 4, "text-anchor": "end" }, `${Math.round(tick * 100)}%`));

    const xx = x(tick);
    svg.appendChild(el("line", { class: "grid", x1: xx, y1: pad.top, x2: xx, y2: height - pad.bottom }));
    svg.appendChild(el("text", { x: xx, y: height - pad.bottom + 15, "text-anchor": "middle" }, `${Math.round(tick * 100)}%`));
  }

  svg.appendChild(
    el("text", { x: pad.left + plotW / 2, y: height - 5, "text-anchor": "middle" }, "Pass rate q on each lost case")
  );

  // Current q marker line
  const qx = x(currentQ);
  svg.appendChild(
    el("line", {
      x1: qx,
      y1: pad.top,
      x2: qx,
      y2: height - pad.bottom,
      stroke: "#111827",
      "stroke-width": 1.2,
      "stroke-dasharray": "4 3",
    })
  );

  for (const [policyId, vals] of Object.entries(curves)) {
    const d = vals
      .map((val, i) => `${i === 0 ? "M" : "L"}${x(qs[i]).toFixed(1)},${y(val).toFixed(1)}`)
      .join(" ");
    const color = POLICY_COLORS[policyId] || "#334155";
    const path = el("path", {
      d,
      fill: "none",
      stroke: color,
      "stroke-width": policyId === "sequential" ? 2.8 : 2,
    });
    path.appendChild(el("title", {}, labels[policyId] || policyId));
    svg.appendChild(path);
  }

  container.appendChild(svg);
}
