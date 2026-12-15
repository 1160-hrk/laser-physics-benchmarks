"""Offline exact-workload explorer for the unranked Advisor.

The HTML is a view over already validated comparison groups. It does not
create new measurement contracts or interpolate, and works without JS.
"""
from base64 import b64encode
from hashlib import sha256
from html import escape

from .comparison import positive

FAMILIES = {
    "NM01": "Dense complex matrix multiplication",
    "NM02": "Hermitian eigensystem",
    "NM03": "Sparse matrix-vector multiplication",
    "NM04": "FFT / spectral propagation kernel",
    "QD01": "TDSE time evolution",
    "QD03": "Density matrix / Lindblad evolution",
}
OBJECTIVES = {"latency": "Single-job latency (lower is better)",
              "throughput": "Independent-job throughput (higher is better)",
              "bandwidth": "Logical memory bandwidth (higher is better)"}
STATUS = {
    "within_95_across_observed_ranges": "Within 95% in observed ranges",
    "sensitive_to_observed_variation": "Sensitive to observed variation",
    "outside_95_across_observed_ranges": "Outside 95% in observed ranges",
    "only_setting": "Only one confirmed setting",
}


def describe(contract):
    w = contract["workload"]
    c = w.get("case", {})
    p = c.get("parameters", w.get("problem", {}))
    s = w.get("spec", {})
    kind = contract["kind"]
    if kind == "memory-working-set-map":
        n = s["array_bytes"]
        family, objective = "Memory working set", "bandwidth"
        size = f"{n/2**20:g} MiB" if n >= 2**20 else f"{n/2**10:g} KiB"
        variant = "Logical streaming bandwidth"
    elif kind == "fft-shape-diagnostic":
        shape = s["shape"]
        n = 1
        for dim in shape:
            n *= dim
        family, objective = FAMILIES["NM04"], "latency"
        size = " × ".join(str(v) for v in shape)
        variant = s["name"] + " / " + w["backend"] + " / round trip"
    else:
        family = FAMILIES.get(c.get("id"), "TDSE time evolution" if "problem" in w
                              else c.get("algorithm", kind))
        objective = "throughput" if kind == "hybrid-size-map" else "latency"
        n = p.get("n", 0)
        size = f"N = {n}" if n else "Exact recorded problem"
        if "side" in p:
            size += f", 2D side = {p['side']}"
        if "bandwidth" in p:
            size += f", bandwidth = {p['bandwidth']:g}, duration = {p['duration']:g}"
        if "half_width" in p:
            size += f", half-width = {p['half_width']}"
        variant = "Measured method alternatives" if "problem" in w else c.get("algorithm", kind)
        if "requested_threads" in w:
            variant += f" / fixed {w['requested_threads']} thread(s)"
        if kind == "hybrid-size-map":
            variant += " / warm independent jobs"
        if kind == "blas-environment-map":
            variant += " / " + contract["backend_family"]
    review = contract.get("reviewed_source_set")
    origin = "Reviewed Stage 87/88" if review else contract["provenance"]["commit"][:12]
    return family, objective, n, size, variant, origin


def metric(value, unit):
    if unit == "s" and value < 1e-3:
        return f"{value*1e6:.4g} µs"
    if unit == "s" and value < 1:
        return f"{value*1e3:.4g} ms"
    if unit == "bytes/s":
        return f"{value/1e9:.4g} GB/s"
    return f"{value:.4g} {unit}"


def setting(value):
    parts = []
    if "method" in value:
        parts.append(str(value["method"]))
    if "processes" in value:
        parts.append(f"{value['processes']} processes × {value['threads']} threads")
    elif "threads" in value:
        parts.append(f"{value['threads']} requested thread(s)")
    if "workers" in value:
        parts.append("API default (no explicit workers)" if value["workers"] is None
                     else f"{value['workers']} requested worker(s)")
    return " / ".join(parts) or "Recorded setting"


def fastest_summary(group, members):
    if not group.get("best_observed_alias"):
        return "Not assigned"
    higher = group["contract"]["higher_is_better"]
    values = [m["fastest"]["value"] for m in members]
    best = max(values) if higher else min(values)
    tied = sorted(m["alias"] for m in members if m["fastest"]["value"] == best)
    return tied[0] if len(tied)==1 else "Equal observed fastest values: "+", ".join(tied)


def ordered_members(group):
    """Compare practical values within this contract, never across groups."""
    higher = group["contract"]["higher_is_better"]
    members = group["members"]
    if not all(positive(m["preferred"]["value"]) for m in members):
        raise ValueError("invalid practical setting")
    return sorted(members, key=lambda m: (
        -m["preferred"]["value"] if higher else m["preferred"]["value"],
        m["alias"], m["source_id"]))


def practical_summary(members):
    if not members:
        return "No eligible measurement."
    aliases = [m["alias"] for m in members]
    if len(set(aliases)) != len(aliases):
        return "Duplicate alias: no machine choice assigned."
    if len(aliases) == 1:
        return "One eligible machine only; no cross-machine choice assigned."
    best = members[0]["preferred"]["value"]
    tied = [m["alias"] for m in members if m["preferred"]["value"] == best]
    if len(tied) > 1:
        return "Equal observed practical values: " + ", ".join(tied)
    return "Highest observed practical performance: " + tied[0]


EXPLORER_SCRIPT = """(() => {
  const root = document.getElementById('workload-explorer');
  if (!root) return;
  const controls = root.querySelector('#explorer-controls');
  const family = root.querySelector('#explorer-family');
  const objective = root.querySelector('#explorer-objective');
  const exact = root.querySelector('#explorer-exact');
  const status = root.querySelector('#explorer-status');
  const cards = Array.from(root.querySelectorAll('[data-explorer-group]'));
  const options = Array.from(exact.options).map(o => o.cloneNode(true));
  function show() {
    let visible = 0;
    cards.forEach(card => {
      card.hidden = card.dataset.explorerGroup !== exact.value;
      if (!card.hidden) visible++;
    });
    status.textContent = visible ? 'Showing one exact measured comparison contract.'
                                 : 'No measured contract for this selection. No extrapolation.';
  }
  function filter() {
    const previous = exact.value;
    const matching = options.filter(o =>
      (family.value === 'all' || o.dataset.family === family.value) &&
      (objective.value === 'all' || o.dataset.objective === objective.value));
    exact.replaceChildren(...matching.map(o => o.cloneNode(true)));
    if (matching.some(o => o.value === previous)) exact.value = previous;
    exact.disabled = !matching.length;
    show();
  }
  family.addEventListener('change', filter);
  objective.addEventListener('change', filter);
  exact.addEventListener('change', show);
  root.querySelector('#explorer-reset').addEventListener('click', () => {
    family.value = 'all'; objective.value = 'all'; filter();
  });
  filter();
  controls.hidden = false;
})();"""
EXPLORER_CSP = "'sha256-" + b64encode(sha256(EXPLORER_SCRIPT.encode("utf-8")).digest()).decode("ascii") + "'"
EXPLORER_CSS = """
#workload-explorer{margin:1.5rem 0 3rem;padding:1.25rem;border:1px solid #b9c4cf;border-radius:14px;background:#f7f9fc;color:#182433}
#workload-explorer h2{margin-top:0}
#explorer-controls{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.75rem 1rem}
#explorer-controls[hidden],#workload-explorer [hidden]{display:none!important}
#explorer-controls label{display:block;font-weight:600}
#explorer-controls select{display:block;width:100%;box-sizing:border-box;margin-top:.3rem;padding:.55rem;font:inherit;background:white;color:#182433;border:1px solid #8798a8;border-radius:6px}
#explorer-controls .wide{grid-column:1/-1}
#explorer-controls button{font:inherit;width:max-content;padding:.35rem .65rem;background:white;border:1px solid #8798a8;border-radius:6px;color:#182433}
#workload-explorer article{margin:1rem 0;background:white;border:1px solid #cbd5e1;border-radius:10px;padding:1rem}
#workload-explorer article h3{margin:.1rem 0 .6rem}
#workload-explorer .explorer-scroll{overflow-x:auto}
#workload-explorer .explorer-scroll table{min-width:620px}
#workload-explorer .relative-track{display:block;background:#e4eaf0;border-radius:4px;height:7px;margin-top:.25rem;width:90px}
#workload-explorer .relative-fill{display:block;background:#487da1;height:7px;border-radius:4px}
#workload-explorer .minor{font-size:.9rem;color:#46586c}
#workload-explorer a{color:#145a8d}
@media(max-width:600px){#explorer-controls{grid-template-columns:1fr}#workload-explorer{padding:.8rem}}
"""


def render_explorer(report):
    e = lambda v: escape(str(v), quote=True)
    sources = {s["id"]:s for s in report["sources"]}
    groups = [(i, g, describe(g["contract"])) for i,g in enumerate(report["comparisons"],1)]
    groups.sort(key=lambda item:(item[2][0],item[2][1],item[2][2],item[2][4],item[0]))
    families = sorted({d[0] for _,_,d in groups})
    opts = []
    cards = []
    for i,g,(family,objective,_,size,variant,origin) in groups:
        label = f"{size} — {variant} — {origin} [#{i}]"
        opts.append(f'<option value="{i}" data-family="{e(family)}" data-objective="{objective}">{e(label)}</option>')
        c = g["contract"]
        members = ordered_members(g)
        rows = []
        duplicate = len({m["alias"] for m in members}) != len(members)
        best = members[0]["preferred"]["value"] if members else None
        for m in members:
            src = sources[m["source_id"]]
            machine = src["machine"]
            ram = machine.get("ram_bytes")
            ram_label = f"{ram/2**30:g} GiB reported RAM" if positive(ram) else "RAM not reported"
            practical = m["preferred"]
            fastest = m["fastest"]
            value = practical["value"]
            relative = None if duplicate or best is None else (value/best if c["higher_is_better"] else best/value)
            bar = ("—" if relative is None else
                   f'{100*relative:.1f}%<span class="relative-track" aria-hidden="true"><span class="relative-fill" style="width:{100*relative:.4f}%"></span></span>')
            r = m.get("repeatability") or {}
            obs = r.get("preferred_range")
            repeats = (f'{metric(obs[0],c["unit"])} – {metric(obs[1],c["unit"])}; '
                       f'spread {100*r["preferred_relative_spread"]:.1f}%; '
                       + STATUS.get(r["preferred_status"],r["preferred_status"])) if obs else "Not available"
            rows.append("<tr><td><strong>"+e(m["alias"])+"</strong><br>"+e(machine.get("cpu_model",""))+
                        '<br><span class="minor">'+e(ram_label)+"</span></td><td>"+
                        e(metric(value,c["unit"]))+"<br>"+e(setting(practical))+"</td><td>"+
                        e(metric(fastest["value"],c["unit"]))+"<br>"+e(setting(fastest))+
                        "</td><td>"+bar+"</td><td>"+e(repeats)+
                        '<br><span class="minor">Source '+e(m["source_id"])+" · "+e(m["provenance"]["commit"][:12])+"</span></td></tr>")
        sep = g.get("repeatability_separation","unavailable").replace("_"," ")
        cards.append(f'<article data-explorer-group="{i}"><h3>{e(family)} · {e(size)}</h3>'+
                     f'<p class="minor">{e(variant)} · {e(origin)} · {e(c["metric"])}</p>'+
                     "<p><strong>"+e(practical_summary(members))+"</strong></p>"+
                     "<p>Fastest confirmed setting across machines: "+e(fastest_summary(g,members))+
                     " · "+e(sep)+" (fastest settings only).</p>"+
                     '<div class="explorer-scroll"><table><thead><tr><th>Machine</th><th>Practical setting</th>'+
                     "<th>Fastest confirmed</th><th>Relative practical rate</th><th>Practical repeat evidence</th></tr></thead><tbody>"+
                     "".join(rows)+"</tbody></table></div>"+
                     f'<p><a href="#evidence-{i}">Full measured contract and all candidate evidence →</a></p></article>')
    family_options = '<option value="all">All workloads</option>'+"".join(f'<option value="{e(f)}">{e(f)}</option>' for f in families)
    objective_options = '<option value="all">All objectives</option>'+"".join(f'<option value="{k}">{e(v)}</option>' for k,v in OBJECTIVES.items())
    return ('<section id="workload-explorer"><h2>Find a compute configuration</h2>'+
            f'<p>{len(groups)} measured contracts. Choose an exact measured workload, not a predicted performance for an unmeasured size.</p>'+
            '<div id="explorer-controls" hidden><label>1. Workload<select id="explorer-family">'+family_options+
            '</select></label><label>2. Objective<select id="explorer-objective">'+objective_options+
            '</select></label><label class="wide">3. Exact tested size and method<select id="explorer-exact">'+
            "".join(opts)+'</select></label><button type="button" id="explorer-reset">Reset filters</button></div>'+
            '<p id="explorer-status" role="status" aria-live="polite"></p>'+
            '<p class="minor">Rows are ordered by observed practical performance within one contract. Installed RAM is not a memory-admission estimate. Repeat ranges are descriptive, not confidence intervals. FFT kernels are not full OPO or soliton simulations. Availability and current load are not measured.</p>'+
            '<noscript><p>JavaScript is disabled; all measured comparisons are shown below.</p></noscript>'+
            ("".join(cards) or "<p>No eligible measured workload.</p>")+
            '</section><script>'+EXPLORER_SCRIPT+'</script>')
