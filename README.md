# Michigan residential roads: OSM QA

Finds the longest `highway=residential` ways in Michigan that are **unnamed** and the longest that are **missing a `surface` tag**, and writes them to an HTML report with links to open each way in iD or JOSM. A third tab ranks the no-surface ways by how much they connect, for bicycle routing.

The motivation: a long residential way with no surface is ambiguous data for cycle routing, and a long unnamed one has probably gone untouched for years. Fixing the biggest ones first gives the most benefit for the least effort.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# one-time download (about 300 MB)
curl -L -o michigan.osm.pbf https://download.geofabrik.de/north-america/us/michigan-latest.osm.pbf

# update the extract (daily diffs only), then scan
pyosmium-up-to-date -v michigan.osm.pbf && python qa.py --top 50 --skip skip.txt
```

Open `report.html` in a browser. Its header shows when it was generated and the OSM data timestamp read from the PBF header, with its age. A real run is saved as [`docs/sample-report.html`](docs/sample-report.html); regenerate it with `python qa.py --out docs/sample-report.html`.

| Option | Meaning |
|---|---|
| `--pbf` | Path to the extract (default `michigan.osm.pbf`) |
| `--top N` | Rows per tab (default 25) |
| `--skip FILE` | Way IDs to ignore, one per line, `#` comments allowed |
| `--out FILE` | Output file (default `report.html`) |

JOSM links need remote control enabled (Preferences → Remote Control).

### What counts as a match

- **Unnamed:** no `name`, no `ref`, and not tagged `noname=yes`.
- **No surface:** no `surface`, `surface:left` or `surface:right`.

- **Connectors:** a third tab for bicycle routing. It takes the no-surface ways, drops any tagged `bicycle=no` or `access=private`/`no`, and keeps those that meet another road type at one or both ends. Each end gets a weight for the best match: 1 for a main road (`trunk` through `tertiary`, including links) or a `cycleway`, 0.75 for a `path` tagged `bicycle=designated` or `yes`, and 0.5 for `unclassified`. The score is √miles × (1 + the two end weights), so length is damped and a short link between main roads can outrank a long cul-de-sac. The weights are constants at the top of `qa.py`. Below it, the same tab shows a naive table (miles × (1 + connected ends), no damping, no unclassified roads), and each table has an "Other rank" column giving the way's position in the other one, so you can see what the weighting changes. The table shows what each end meets. This needs a second read of the file, which adds to the run time.

Ways that are fixed drop off the list on their own after the next update. Ways that are correct as they are (a road that really has no name) go in `skip.txt`.

## How this was built

This script was written in conversation with Claude (Anthropic). The messages below are the real ones, word for word, including the errors. Claude couldn't run the code, so every bug was found by running it on a real machine. The same log, with more detail on each step, is in [`docs/index.html`](docs/index.html).

**1.** I wrote:

> I want to make a small qa project for openstreetmap. Goal would be to search Michigan data and find the longest unnamed highway=residential and longest highway=residential missing the surface tag, so they could both be updated.

Claude compared Overpass with a Geofabrik extract, recommended Overpass first, and wrote a script that ranked ways by server-side length.

**2.** I wrote:

> I got a 406 error. Overpass wants a specific client name.

The default `python-requests` User-Agent was being rejected. Claude added a descriptive one.

**3.** I wrote:

> I didn't include a url, since I haven't hosted the project yet, and I got a 502 error.

A 502 is the server giving up on a heavy query, not a header problem. Claude moved the project to the Geofabrik extract and pyosmium, which has no timeouts.

**4.** I wrote:

> I'm not worried about the grouping. The unnamed way is likely to be untouched for a long time, and adding the surface to the long way with no surface improves cycle routing by eliminating "large" ambiguous data. Can the osmium version do incremental updates so it can be run from time to time? Also probably worth being able to ask for more than 1 of each.

Claude dropped the road-grouping idea, added `pyosmium-up-to-date` for incremental updates, and added `--top` and `--skip`.

**5.** I wrote:

> AttributeError: module 'osmium.geom' has no attribute 'haversine'

Claude had guessed the helper's name wrong and supplied a pure-Python distance function.

**6.** I wrote:

```
(.venv) max@max4> pip show osmium          ~/OSM Projects/Long and Unnamed Ways
Name: osmium
Version: 4.3.2
```

Claude confirmed the rest of the script matched the 4.x API and suggested a filter to reduce the work in the Python loop.

**7.** I wrote:

> will the built in run faster?

Per way, yes, but most of the runtime is reading the file and building the node index. Claude gave the likely built-in name, `haversine_distance`.

**8.** I wrote:

> haversine is in there, let's use it without all the ceremony.

The helper and fallback were removed, and the script calls `osmium.geom.haversine_distance` directly.

**9.** I wrote:

> a web page with 2 tabs and simple tables would work better for me.

The CSV output was replaced with the `report.html` this repo now produces.

## Status and caveats

- The script was never run by the assistant that wrote it. The `TagFilter` used to narrow the scan hasn't been confirmed on osmium 4.3.2. If it errors, delete the `.with_filter(...)` lines from `qa.py`, since the `highway` check inside the loop still works.
- Lengths are per way, not per road. A long road split into several ways ranks by its longest piece.
- Check imagery (Mapillary, KartaView, aerial) before adding a surface, and look at `access=private` ways before assuming they should be tagged like public streets.

## Data licence

`report.html` contains data derived from OpenStreetMap. © OpenStreetMap contributors, available under the [Open Database License](https://www.openstreetmap.org/copyright). Keep that credit if you publish a generated report.
