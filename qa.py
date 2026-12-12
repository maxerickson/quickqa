import argparse
import os
from collections import defaultdict
from datetime import datetime, timezone
from math import sqrt

import osmium

# How much a residential way gains when one of its ends meets each highway type.
# Tune these after looking at real results. Each end counts its best match only.
WEIGHTS = {
    "trunk": 1.0, "primary": 1.0, "secondary": 1.0, "tertiary": 1.0,
    "trunk_link": 1.0, "primary_link": 1.0, "secondary_link": 1.0, "tertiary_link": 1.0,
    "cycleway": 1.0,
    "path": 0.75,          # only counted when tagged bicycle=designated or yes
    "unclassified": 0.5,   # common in rural areas, so weighted lower
}


def is_unnamed(t):
    return "name" not in t and t.get("noname") != "yes" and "ref" not in t


def is_no_surface(t):
    return "surface" not in t and "surface:left" not in t and "surface:right" not in t


def rideable(t):
    """Skip ways where a surface tag wouldn't change bicycle routing."""
    return t.get("bicycle") != "no" and t.get("access") not in ("private", "no")


def connector_label(t):
    hw = t.get("highway")
    if hw == "path":
        return "path" if t.get("bicycle") in ("designated", "yes") else None
    return hw if hw in WEIGHTS else None


# The original, unweighted class set (everything except unclassified), kept for comparison.
NAIVE = {k for k in WEIGHTS if k != "unclassified"}


def end_weight(labels):
    return max(WEIGHTS[l] for l in labels) if labels else 0.0


def pbf_data_time(path):
    """OSM data timestamp from the PBF header (Geofabrik sets it, and
    pyosmium-up-to-date advances it). Returns an aware datetime or None."""
    try:
        reader = osmium.io.Reader(path, osmium.osm.NOTHING)
        try:
            ts = reader.header().get("osmosis_replication_timestamp")
        finally:
            reader.close()
        return datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None
    except Exception:
        return None


def data_stamp(path):
    when = pbf_data_time(path)
    if when:
        days = (datetime.now(timezone.utc) - when).days
        age = "less than a day old" if days < 1 else f"{days} day{'s' if days != 1 else ''} old"
        return f"OSM data as of {when:%Y-%m-%d %H:%M} UTC ({age})"
    mtime = datetime.fromtimestamp(os.path.getmtime(path))
    return (f"No OSM data timestamp in the file header; file last modified "
            f"{mtime:%Y-%m-%d %H:%M}")


def load_skip(path):
    if not path:
        return set()
    with open(path) as f:
        return {int(line.split("#")[0]) for line in f if line.split("#")[0].strip()}


def edit_links(wid):
    return (f'<a href="https://www.openstreetmap.org/edit?editor=id&amp;way={wid}">iD</a> '
            f'<a href="http://localhost:8111/load_object?objects=w{wid}" '
            f'onclick="fetch(this.href,{{mode:\'no-cors\'}});return false">JOSM</a>')


def way_link(wid):
    return f'<a href="https://www.openstreetmap.org/way/{wid}">w{wid}</a>'


def table(rows):
    out = ['<table><thead><tr><th>#</th><th>Miles</th><th>Way</th>'
           '<th>Edit</th></tr></thead><tbody>']
    for i, (meters, wid) in enumerate(rows, 1):
        out.append(f'<tr><td>{i}</td><td>{meters / 1609.344:.2f}</td>'
                   f'<td>{way_link(wid)}</td><td>{edit_links(wid)}</td></tr>')
    out.append("</tbody></table>")
    return "\n".join(out)


def table_connectors(rows, other_rank):
    def fmt(labels):
        return ", ".join(sorted(labels)) if labels else "&ndash;"

    out = ['<table><thead><tr><th>#</th><th>Miles</th><th>Way</th>'
           '<th>Start meets</th><th>End meets</th><th>Score</th><th>Other rank</th>'
           '<th>Edit</th></tr></thead><tbody>']
    for i, (score, meters, wid, start, end) in enumerate(rows, 1):
        other = other_rank.get(wid)
        out.append(f'<tr><td>{i}</td><td>{meters / 1609.344:.2f}</td>'
                   f'<td>{way_link(wid)}</td><td>{fmt(start)}</td><td>{fmt(end)}</td>'
                   f'<td>{score:.2f}</td><td>{other if other else "&ndash;"}</td>'
                   f'<td>{edit_links(wid)}</td></tr>')
    out.append("</tbody></table>")
    return "\n".join(out)


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Michigan residential roads: QA</title>
<style>
:root { --bg:#fff; --fg:#1c1c1c; --muted:#666; --line:#ddd; --accent:#1a5fb4; --hover:#f3f6fb; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#16181b; --fg:#e6e6e6; --muted:#999; --line:#33373d; --accent:#7ab0ff; --hover:#1e2227; }
}
body { font:16px/1.5 system-ui, sans-serif; background:var(--bg); color:var(--fg);
       max-width:58rem; margin:2rem auto; padding:0 1rem; }
h1 { font-size:1.3rem; margin:0 0 .25rem; }
h2 { font-size:1.05rem; margin:1.5rem 0 0; }
p.meta { color:var(--muted); margin:.75rem 0 0; font-size:.9rem; }
.tabs { display:flex; gap:.25rem; border-bottom:1px solid var(--line); flex-wrap:wrap; margin-top:1.25rem; }
.tabs button { font:inherit; background:none; color:var(--muted); border:0;
               border-bottom:2px solid transparent; padding:.5rem .9rem; cursor:pointer; }
.tabs button[aria-selected="true"] { color:var(--fg); border-bottom-color:var(--accent); }
.tabs button:focus-visible { outline:2px solid var(--accent); outline-offset:-2px; }
section[hidden] { display:none; }
.scroll { overflow-x:auto; }
table { border-collapse:collapse; width:100%; margin-top:.75rem; }
th, td { text-align:left; padding:.4rem .5rem; border-bottom:1px solid var(--line); }
td:nth-child(-n+3), td:nth-child(n+6) { white-space:nowrap; }
td:nth-child(1), td:nth-child(2), th:nth-child(1), th:nth-child(2) { text-align:right; }
td:nth-child(6), td:nth-child(7), th:nth-child(6), th:nth-child(7) { text-align:right; }
tbody tr:hover { background:var(--hover); }
a { color:var(--accent); }
footer { margin-top:2rem; color:var(--muted); font-size:.85rem; }
</style>
</head>
<body>
<h1>Michigan residential roads: QA</h1>
<p class="meta">Generated __WHEN__ from __PBF__. __STAMP__. JOSM links need remote control enabled.</p>

<div class="tabs" role="tablist">
  <button role="tab" id="t-unnamed" aria-selected="true" aria-controls="p-unnamed">Unnamed (__N_UNNAMED__)</button>
  <button role="tab" id="t-nosurface" aria-selected="false" aria-controls="p-nosurface">No surface (__N_NOSURF__)</button>
  <button role="tab" id="t-connectors" aria-selected="false" aria-controls="p-connectors">Connectors (__N_CONN__)</button>
</div>

<section id="p-unnamed" role="tabpanel" aria-labelledby="t-unnamed">
<p class="meta">Longest first.</p>
<div class="scroll">__TABLE_UNNAMED__</div>
</section>
<section id="p-nosurface" role="tabpanel" aria-labelledby="t-nosurface" hidden>
<p class="meta">Longest first.</p>
<div class="scroll">__TABLE_NOSURF__</div>
</section>
<section id="p-connectors" role="tabpanel" aria-labelledby="t-connectors" hidden>
<h2>Weighted score (__N_CONN__)</h2>
<p class="meta">Residential ways with no surface that meet another road type at one or both ends. Score is
&radic;miles &times; (1 + weight of each end), where an end meeting a main road (trunk through tertiary) or
cycleway counts 1, a designated path 0.75, and an unclassified road 0.5. Ways tagged bicycle=no or
access=private/no are left out.</p>
<div class="scroll">__TABLE_CONN__</div>
<h2>Naive score (__N_NAIVE__)</h2>
<p class="meta">The same ways ranked by miles &times; (1 + number of connected ends), with no damping and no
unclassified roads. "Other rank" in each table is the way&rsquo;s position in the other one.</p>
<div class="scroll">__TABLE_NAIVE__</div>
</section>

<footer>Contains data &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> (ODbL).</footer>

<script>
const tabs = document.querySelectorAll('[role=tab]');
function show(id) {
  tabs.forEach(t => {
    const on = t.id === id;
    t.setAttribute('aria-selected', on);
    document.getElementById(t.getAttribute('aria-controls')).hidden = !on;
  });
  history.replaceState(null, '', '#' + id.slice(2));
}
tabs.forEach(t => t.addEventListener('click', () => show(t.id)));
const start = location.hash.slice(1);
if (start && document.getElementById('t-' + start)) show('t-' + start);
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pbf", default="michigan.osm.pbf")
    ap.add_argument("--top", type=int, default=25, help="results per tab")
    ap.add_argument("--skip", help="file of way IDs to ignore, one per line, # comments allowed")
    ap.add_argument("--out", default="report.html")
    args = ap.parse_args()

    skip = load_skip(args.skip)
    unnamed, nosurf = [], []
    cands = {}  # way id -> (meters, first node id, last node id)

    # Pass 1: residential ways that are unnamed or missing a surface.
    fp = (osmium.FileProcessor(args.pbf)
          .with_locations()
          .with_filter(osmium.filter.TagFilter(("highway", "residential"))))
    for obj in fp:
        if not obj.is_way() or obj.id in skip:
            continue
        t = obj.tags
        if t.get("highway") != "residential":
            continue
        a, b = is_unnamed(t), is_no_surface(t)
        if not (a or b):
            continue
        try:
            meters = osmium.geom.haversine_distance(obj.nodes)
        except RuntimeError:
            continue
        if a:
            unnamed.append((meters, obj.id))
        if b:
            nosurf.append((meters, obj.id))
            if rideable(t):
                cands[obj.id] = (meters, obj.nodes[0].ref, obj.nodes[-1].ref)

    # Pass 2: which main roads and cycleways touch the end nodes of those candidates.
    wanted = {n for _, s, e in cands.values() for n in (s, e)}
    touches = defaultdict(set)
    for obj in osmium.FileProcessor(args.pbf, osmium.osm.WAY):
        if not obj.is_way():
            continue
        label = connector_label(obj.tags)
        if label is None:
            continue
        for n in obj.nodes:
            if n.ref in wanted:
                touches[n.ref].add(label)

    connectors, naive = [], []
    for wid, (meters, s, e) in cands.items():
        start = touches.get(s)
        end = touches.get(e) if e != s else None
        w = end_weight(start) + end_weight(end)
        if w:
            score = sqrt(meters / 1609.344) * (1 + w)
            connectors.append((score, meters, wid, start, end))
        n_start = start & NAIVE if start else None
        n_end = end & NAIVE if end else None
        hit = bool(n_start) + bool(n_end)
        if hit:
            naive.append((meters / 1609.344 * (1 + hit), meters, wid, n_start, n_end))

    unnamed.sort(reverse=True)
    nosurf.sort(reverse=True)
    connectors.sort(reverse=True)
    naive.sort(reverse=True)
    weighted_rank = {row[2]: i for i, row in enumerate(connectors, 1)}
    naive_rank = {row[2]: i for i, row in enumerate(naive, 1)}

    html = (PAGE
            .replace("__WHEN__", datetime.now().strftime("%Y-%m-%d %H:%M"))
            .replace("__PBF__", args.pbf)
            .replace("__STAMP__", data_stamp(args.pbf))
            .replace("__N_UNNAMED__", f"{len(unnamed):,}")
            .replace("__N_NOSURF__", f"{len(nosurf):,}")
            .replace("__N_CONN__", f"{len(connectors):,}")
            .replace("__TABLE_UNNAMED__", table(unnamed[:args.top]))
            .replace("__TABLE_NOSURF__", table(nosurf[:args.top]))
            .replace("__N_NAIVE__", f"{len(naive):,}")
            .replace("__TABLE_CONN__", table_connectors(connectors[:args.top], naive_rank))
            .replace("__TABLE_NAIVE__", table_connectors(naive[:args.top], weighted_rank)))
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Wrote {args.out}: {len(unnamed):,} unnamed, {len(nosurf):,} without surface, "
          f"{len(connectors):,} connectors")


if __name__ == "__main__":
    main()
