"""
Step 5: Build a prototype map of where the collection's wild species come from.

Reads:   greenhouse.sqlite (after step 3; step 4 adds the threatened-species view)
         data/external/wgsrpd/level3.geojson
           (TDWG WGSRPD level-3 botanical countries, from https://github.com/tdwg/wgsrpd)
Writes:  output/origins_map.html   open it in a browser; needs internet for the map tiles

Each botanical country is shaded by how many of the collection's species are native
there (WCVP native ranges). Hybrids and plants with no species name have no wild
range, so they are counted in the header but not on the map.

This is an internal prototype. Don't publish it until greenhouse staff approve:
it lists the collection's holdings, including threatened species.
With GREENHOUSE_PUBLIC_DEMO=1 (set by run_sample.sh) the page is labeled as a
demo built from synthetic sample data, which is safe to publish.
"""
import json
import os
import sqlite3

from paths import DB, EXTERNAL, OUTPUT

GEO = EXTERNAL / "wgsrpd" / "level3.geojson"
OUT = OUTPUT / "origins_map.html"

# Single-hue sequential blue ramp, light -> dark (validated reference palette)
RAMP = ["#b6d5f8", "#84b9f3", "#519ced", "#257de0", "#1b64be", "#0f4a96"]


def bins_for(max_n):
    """Six classes with readable edges, scaled to the layer's maximum."""
    for edges in ([1, 2, 3, 5, 8, 12], [1, 3, 6, 10, 20, 35], [1, 5, 15, 30, 60, 100],
                  [1, 10, 25, 50, 100, 150]):
        if max_n < edges[-1] * 1.6:
            return edges
    return [1, 10, 25, 50, 100, 200]


def main():
    if not DB.exists():
        raise SystemExit("Run steps 1–3 first.")
    con = sqlite3.connect(DB)
    rows = con.execute("""
        SELECT DISTINCT n.area_code_l3, t.accepted_species, t.genus,
               CASE WHEN t.family_listed = 'Orchidaceae' THEN 1 ELSE 0 END AS orchid,
               r.category
        FROM taxon_native_areas n
        JOIN taxa t USING (taxon_id)
        LEFT JOIN redlist r ON r.species_name = t.accepted_species
        WHERE t.accepted_species IS NOT NULL""").fetchall()
    has_redlist = con.execute("SELECT COUNT(*) FROM redlist").fetchone()[0] > 0
    names = dict(con.execute("SELECT area_code_l3, area FROM wgsrpd_regions"))

    plants_total = con.execute("SELECT COUNT(*) FROM accessions").fetchone()[0]
    mapped_plants = con.execute("""
        SELECT COUNT(*) FROM accessions a JOIN taxa t USING (taxon_id)
        WHERE t.taxon_id IN (SELECT taxon_id FROM taxon_native_areas)""").fetchone()[0]
    n_species = len({r[1] for r in rows})
    n_areas = len({r[0] for r in rows})

    layers = {"all": lambda r: True, "orchid": lambda r: r[3] == 1, "other": lambda r: r[3] == 0}
    if has_redlist:
        layers["threatened"] = lambda r: r[4] in ("CR", "EN", "VU")

    data, legend = {}, {}
    for key, keep in layers.items():
        per_area = {}
        for r in rows:
            if keep(r):
                per_area.setdefault(r[0], {})[r[1]] = r[4]
        for code, spp in per_area.items():
            data.setdefault(code, {"name": names.get(code, code)})[key] = sorted(
                [[s, c] for s, c in spp.items()], key=lambda x: x[0])
        mx = max((len(v) for v in per_area.values()), default=1)
        legend[key] = bins_for(mx)

    geo = json.loads(GEO.read_text())
    for f in geo["features"]:
        f["properties"] = {"code": f["properties"]["LEVEL3_COD"],
                           "name": f["properties"]["LEVEL3_NAM"]}

    payload = {"geo": geo, "data": data, "bins": legend, "ramp": RAMP, "hasRedlist": has_redlist}
    demo = os.environ.get("GREENHOUSE_PUBLIC_DEMO") == "1"
    html = TEMPLATE
    for k, v in {
        "__TITLE__": "Where a greenhouse collection comes from" + (" (demo)" if demo else ""),
        "__NOTE__": ("Demo built from synthetic sample data, not a real collection."
                     if demo else "Internal prototype, not for publication."),
        "__BANNER__": ('<div class="banner">Synthetic sample data: 100 invented plant records '
                       'run through the real pipeline.</div>' if demo else ""),
        "__PAYLOAD__": json.dumps(payload, separators=(",", ":")).replace("</", "<\\/"),
        "__N_SPECIES__": f"{n_species:,}", "__N_AREAS__": str(n_areas),
        "__MAPPED__": f"{mapped_plants:,}", "__TOTAL__": f"{plants_total:,}",
        "__UNMAPPED__": f"{plants_total - mapped_plants:,}",
    }.items():
        html = html.replace(k, v)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT}")
    print(f"  {n_species} species mapped across {n_areas} botanical countries "
          f"({mapped_plants} of {plants_total} plants)")
    if not has_redlist:
        print("  Threatened-species view is off until step 4 (Red List) has been run.")


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Collection Origins Map</title>
<meta name="description" content="Interactive map of where a living plant collection's wild species come from.">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
  :root { --ink:#1f2328; --muted:#5b6470; --line:#d8dde3; --surface:#ffffff; --bg:#f6f7f8; }
  * { box-sizing: border-box; }
  html, body { margin:0; height:100%; font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;
               color:var(--ink); background:var(--bg); }
  header { padding:14px 18px 10px; background:var(--surface); border-bottom:1px solid var(--line); }
  h1 { margin:0 0 2px; font-size:18px; font-weight:650; }
  .sub { color:var(--muted); font-size:13px; }
  .controls { display:flex; gap:6px; flex-wrap:wrap; margin-top:10px; }
  .controls label { border:1px solid var(--line); border-radius:999px; padding:4px 12px; cursor:pointer;
                    font-size:13px; user-select:none; background:var(--surface); }
  .controls input[type=radio] { display:none; }
  .controls input:checked + span { font-weight:650; }
  .controls label:has(input:checked) { border-color:#257de0; background:#eef5fe; }
  .controls label.disabled { opacity:.45; cursor:not-allowed; }
  #map { background:#eef1f4; position:absolute; top:var(--hdr,112px); bottom:0; left:0; right:0; }
  .legend { background:var(--surface); padding:8px 10px; border-radius:6px; border:1px solid var(--line);
            font-size:12px; color:var(--ink); }
  .legend .t { font-weight:650; margin-bottom:4px; }
  .legend .row { display:flex; align-items:center; gap:6px; margin:2px 0; }
  .legend .sw { width:16px; height:12px; border-radius:2px; }
  .leaflet-tooltip.tip { font-size:12px; width:240px; white-space:normal; }
  .tip b { font-size:13px; }
  .pop h3 { margin:0 0 4px; font-size:14px; }
  .pop ul { margin:4px 0 0; padding-left:16px; max-height:220px; overflow:auto; }
  .pop li { font-style:italic; }
  .cat { font-style:normal; font-size:11px; font-weight:650; border:1px solid var(--line);
         border-radius:3px; padding:0 3px; margin-left:4px; }
  .banner { display:inline-block; font-size:12px; color:#7a4a00; background:#fff4dc; border:1px solid #f2d08a;
            border-radius:4px; padding:1px 8px; margin-bottom:6px; }
  .search { display:flex; align-items:center; gap:8px; margin-left:auto; }
  .search input { border:1px solid var(--line); border-radius:999px; padding:4px 12px; font:inherit;
                  font-size:13px; width:220px; max-width:60vw; }
  #qinfo { color:var(--muted); font-size:12px; }
  @media (max-width: 640px) { .search { margin-left:0; width:100%; } .search input { width:100%; max-width:none; }
    h1 { font-size:16px; } .sub { font-size:12px; } footer { font-size:9px; right:8px; } }
  footer { position:absolute; bottom:6px; left:8px; z-index:500; font-size:11px; color:var(--muted);
           background:rgba(255,255,255,.85); padding:2px 6px; border-radius:4px; }
</style>
</head>
<body>
<header id="hdr">
  __BANNER__
  <h1>__TITLE__</h1>
  <div class="sub">__N_SPECIES__ wild species across __N_AREAS__ botanical countries, covering
    __MAPPED__ of __TOTAL__ plants. The other __UNMAPPED__ are hybrids, cultivars or unidentified
    plants with no wild range.</div>
  <div class="controls" id="controls">
    <label><input type="radio" name="layer" value="all" checked><span>All species</span></label>
    <label><input type="radio" name="layer" value="orchid"><span>Orchids</span></label>
    <label><input type="radio" name="layer" value="other"><span>Other plants</span></label>
    <label id="thr"><input type="radio" name="layer" value="threatened"><span>Threatened (IUCN CR/EN/VU)</span></label>
    <span class="search"><input id="q" list="spp" placeholder="Find a species…" aria-label="Find a species">
      <datalist id="spp"></datalist><span id="qinfo"></span></span>
  </div>
</header>
<div id="map"></div>
<footer>Native ranges: WCVP (Royal Botanic Gardens, Kew). Regions: TDWG WGSRPD level 3. Status: IUCN Red List.
  __NOTE__</footer>
<script>
const P = __PAYLOAD__;
const LABEL = {all:"species", orchid:"orchid species", other:"non-orchid species", threatened:"threatened species"};
const fitHeader = () => document.documentElement.style.setProperty("--hdr", document.getElementById("hdr").offsetHeight + "px");
fitHeader();
if (!P.hasRedlist) {
  const t = document.getElementById("thr");
  t.classList.add("disabled"); t.title = "Run pipeline/04_redlist.py first";
  t.querySelector("input").disabled = true;
}

// No basemap tiles: the botanical-country polygons cover all land, so the map
// works without a tile service (only Leaflet itself loads from the internet).
const map = L.map("map", {minZoom:2, maxZoom:7, attributionControl:false}).setView([12, 10], 2);

let current = "all";
const count = code => ((P.data[code] || {})[current] || []).length;
function color(n) {
  if (!n) return null;
  const b = P.bins[current];
  let i = 0; while (i < b.length - 1 && n >= b[i + 1]) i++;
  return P.ramp[i];
}
let style = function (f) {
  const c = color(count(f.properties.code));
  return c ? {fillColor:c, fillOpacity:.85, color:"#ffffff", weight:1}
           : {fillColor:"#ffffff", fillOpacity:1, color:"#d8dde3", weight:.6};
}
function listHtml(spp, limit) {
  const items = spp.slice(0, limit).map(([s, c]) =>
    `<li>${s}${["CR","EN","VU"].includes(c) ? `<span class="cat">${c}</span>` : ""}</li>`);
  const more = spp.length > limit ? `<div>…and ${spp.length - limit} more (click)</div>` : "";
  return `<ul>${items.join("")}</ul>${more}`;
}
const layer = L.geoJSON(P.geo, {
  style: f => style(f),
  onEachFeature: (f, l) => {
    l.bindTooltip(() => {
      const spp = (P.data[f.properties.code] || {})[current] || [];
      if (!spp.length) return `<b>${f.properties.name}</b><br>No ${LABEL[current]} in the collection`;
      return `<b>${f.properties.name}</b><br>${spp.length} ${LABEL[current]}` +
             `<div class="pop">${listHtml(spp, 6)}</div>`;
    }, {sticky:true, className:"tip"});
    l.on("click", () => {
      const spp = (P.data[f.properties.code] || {})[current] || [];
      if (!spp.length) return;
      l.bindPopup(`<div class="pop"><h3>${f.properties.name}</h3>${spp.length} ${LABEL[current]}` +
                  `${listHtml(spp, 1000)}</div>`, {maxWidth:320}).openPopup();
    });
    l.on("mouseover", () => l.setStyle({weight:2, color:"#1f2328"}));
    l.on("mouseout", () => layer.resetStyle(l));
  }
}).addTo(map);

window.addEventListener("resize", () => { fitHeader(); map.invalidateSize(); });
const legend = L.control({position:"bottomright"});
legend.onAdd = () => { const d = L.DomUtil.create("div", "legend"); d.id = "legend"; return d; };
legend.addTo(map);
function drawLegend() {
  const b = P.bins[current];
  const rows = b.map((lo, i) => {
    const hi = i < b.length - 1 ? b[i + 1] - 1 : null;
    const lab = hi === null ? `${lo}+` : (hi === lo ? `${lo}` : `${lo}–${hi}`);
    return `<div class="row"><span class="sw" style="background:${P.ramp[i]}"></span>${lab}</div>`;
  });
  document.getElementById("legend").innerHTML = `<div class="t">Number of ${LABEL[current]}</div>${rows.join("")}`;
}
drawLegend();
document.querySelectorAll('input[name="layer"]').forEach(r => r.addEventListener("change", e => {
  current = e.target.value; picked = null; document.getElementById("q").value = ""; qinfo.textContent = "";
  layer.setStyle(style); drawLegend(); map.closePopup();
}));

// Species search: outline every botanical country where the species is native
const nativeTo = {};
for (const [code, d] of Object.entries(P.data))
  for (const [s] of (d.all || [])) (nativeTo[s] = nativeTo[s] || []).push(code);
const dl = document.getElementById("spp");
Object.keys(nativeTo).sort().forEach(s => { const o = document.createElement("option"); o.value = s; dl.appendChild(o); });
const qinfo = document.getElementById("qinfo");
let picked = null;
const baseStyle = style;
style = f => picked && picked.has(f.properties.code)
  ? {...baseStyle(f), color:"#191919", weight:2.5, fillOpacity:1}
  : picked ? {...baseStyle(f), fillOpacity:.25} : baseStyle(f);
document.getElementById("q").addEventListener("input", e => {
  const s = e.target.value.trim();
  if (nativeTo[s]) {
    picked = new Set(nativeTo[s]);
    qinfo.textContent = `native to ${picked.size} region${picked.size > 1 ? "s" : ""}`;
    const b = L.featureGroup(layer.getLayers().filter(l => picked.has(l.feature.properties.code))).getBounds();
    if (b.isValid()) map.fitBounds(b, {maxZoom:5, padding:[20, 20]});
  } else { picked = null; qinfo.textContent = s ? "no match yet" : ""; }
  layer.setStyle(style);
});
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
