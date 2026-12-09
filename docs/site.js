// Mapping the Living Collection: the two interactive globes and page motion.
// Data comes from docs/data/, built by site/build_data.py from the synthetic sample
// and the public-data Dracula analysis.
(function () {
  "use strict";

  const RAMP = ["#DCE9CF", "#BCD7A3", "#93BD72", "#6A9F4B", "#467F34", "#2A5E26"];
  const OCEAN = "#E8EDF0", LAND = "#FBFCFC", INK = "#111417";
  const FIELD = { all: "n_all", orchid: "n_orchid", other: "n_other" };
  const NOUN = { all: "species", orchid: "orchid species", other: "other species" };
  const HOME = { center: [-62, 8] };
  const motionOK = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // Firm, mechanical easing: quick start and stop, like a vent opening
  const snap = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
  const dur = (ms) => (motionOK ? ms : 0);
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function binsFor(max) {
    for (const e of [[1, 2, 3, 5, 8, 12], [1, 3, 6, 10, 20, 35], [1, 5, 15, 30, 60, 100]]) if (max < e[5] * 1.6) return e;
    return [1, 10, 25, 50, 100, 200];
  }

  function graticule() {
    const lines = [];
    for (let lon = -180; lon < 180; lon += 15) {
      const c = []; for (let lat = -80; lat <= 80; lat += 4) c.push([lon, lat]); lines.push(c);
    }
    for (let lat = -75; lat <= 75; lat += 15) {
      const c = []; for (let lon = -180; lon <= 180; lon += 4) c.push([lon, lat]); lines.push(c);
    }
    return { type: "Feature", geometry: { type: "MultiLineString", coordinates: lines }, properties: {} };
  }

  function bbox(geom) {
    let w = 180, s = 90, e = -180, n = -90;
    const walk = (c) => {
      if (typeof c[0] === "number") { w = Math.min(w, c[0]); e = Math.max(e, c[0]); s = Math.min(s, c[1]); n = Math.max(n, c[1]); }
      else c.forEach(walk);
    };
    walk(geom.coordinates);
    return [w, s, e, n];
  }

  function fitZoom(el, share) {
    // Zoom at which the globe's diameter is `share` of the container's shorter side
    const px = Math.min(el.clientWidth, el.clientHeight) * share;
    return Math.log2((px * Math.PI) / 512);
  }

  // ---------------------------------------------------------------- origin map
  function originMap(regions, bySpeciesRegion) {
    const el = $("#map");
    const aside = $("#aside");
    const features = new Map(regions.features.map((f) => [f.properties.code, f]));
    const speciesRegions = {};  // species -> [codes]
    const speciesInfo = {};     // species -> {fam, orchid}
    for (const [code, list] of Object.entries(bySpeciesRegion)) {
      for (const [sp, fam, orchid] of list) {
        (speciesRegions[sp] = speciesRegions[sp] || []).push(code);
        speciesInfo[sp] = { fam, orchid };
      }
    }
    const allSpecies = Object.keys(speciesRegions).sort();
    $("#species-list").innerHTML = allSpecies.map((s) => `<option value="${esc(s)}"></option>`).join("");
    const withSpecies = regions.features.filter((f) => f.properties.n_all > 0).length;
    $("#map-meta").textContent = `Synthetic sample data · ${allSpecies.length} species · ${withSpecies} regions`;

    let layer = "all", selected = null, searched = null;
    const homeZoom = () => fitZoom(el, 0.86);

    const map = new maplibregl.Map({
      container: el,
      style: {
        version: 8,
        projection: { type: "globe" },
        sources: {
          regions: { type: "geojson", data: regions },
          graticule: { type: "geojson", data: graticule() },
        },
        layers: [
          { id: "ocean", type: "background", paint: { "background-color": OCEAN } },
          { id: "graticule", type: "line", source: "graticule", paint: { "line-color": "#D3DAE0", "line-width": 0.6 } },
          { id: "fill", type: "fill", source: "regions", paint: { "fill-color": LAND, "fill-opacity": 1 } },
          { id: "borders", type: "line", source: "regions", paint: { "line-color": "#FFFFFF", "line-width": 0.7 } },
          { id: "hover", type: "line", source: "regions", filter: ["==", ["get", "code"], ""], paint: { "line-color": INK, "line-width": 1.2 } },
          { id: "picked", type: "line", source: "regions", filter: ["==", ["get", "code"], ""], paint: { "line-color": INK, "line-width": 2.4 } },
        ],
      },
      center: HOME.center,
      zoom: homeZoom(),
      minZoom: 0.4,
      maxZoom: 6,
      dragRotate: false,
      pitchWithRotate: false,
      attributionControl: false,
    });
    map.touchZoomRotate.disableRotation();
    map.keyboard.disableRotation();
    map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: "Regions: TDWG WGSRPD · Native ranges: Kew WCVP" }));

    function paint() {
      const f = FIELD[layer];
      const max = Math.max(...regions.features.map((x) => x.properties[f]));
      const b = binsFor(max);
      const expr = ["step", ["get", f], LAND];
      b.forEach((lo, i) => expr.push(lo, RAMP[i]));
      map.setPaintProperty("fill", "fill-color", expr);
      const codes = searched ? speciesRegions[searched] : null;
      map.setPaintProperty("fill", "fill-opacity", codes ? ["case", ["in", ["get", "code"], ["literal", codes]], 1, 0.3] : 1);
      const outlined = codes || (selected ? [selected] : []);
      map.setFilter("picked", ["in", ["get", "code"], ["literal", outlined]]);
      $("#legend-ramp").innerHTML = RAMP.map((c) => `<span style="background:${c}"></span>`).join("");
      $("#legend-lo").textContent = String(b[0]);
      $("#legend-hi").textContent = b[5] + "+";
      $("#legend-title").textContent = `${NOUN[layer][0].toUpperCase()}${NOUN[layer].slice(1)} native to the region`;
    }

    function goTo(codes) {
      const boxes = codes.map((c) => features.get(c)).filter(Boolean).map((f) => bbox(f.geometry));
      if (!boxes.length) return;
      let [w, s, e, n] = boxes.reduce((a, b) => [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])]);
      if (e - w > 180) { [w, s, e, n] = boxes[0]; }           // crosses the date line: use the first region
      const span = Math.max(e - w, (n - s) * 1.4, 8);
      const zoom = Math.min(3.6, Math.max(homeZoom(), Math.log2(360 / span) - 0.4));
      map.easeTo({ center: [(w + e) / 2, (s + n) / 2], zoom, duration: dur(750), easing: snap });
    }

    function rowsFor(code) {
      const list = bySpeciesRegion[code] || [];
      return layer === "all" ? list : list.filter(([, , o]) => (layer === "orchid" ? o : !o));
    }

    function renderHome() {
      const f = FIELD[layer];
      const top = regions.features.filter((x) => x.properties[f] > 0)
        .sort((a, b) => b.properties[f] - a.properties[f]).slice(0, 8);
      aside.innerHTML = `
        <span class="label">Where to start</span>
        <h3>Richest regions</h3>
        <p class="note">Regions that are home to the most ${NOUN[layer]} in the collection. Click one, click the globe, or search for a plant.</p>
        <ul class="linklist">${top.map((x) => `<li><button type="button" data-code="${esc(x.properties.code)}"><span>${esc(x.properties.name)}</span><span class="num">${x.properties[f]}</span></button></li>`).join("")}</ul>`;
    }

    function renderRegion(code) {
      const p = features.get(code).properties;
      const rows = rowsFor(code);
      aside.innerHTML = `
        <button type="button" class="back">← Richest regions</button>
        <span class="label">Selected region</span>
        <h3>${esc(p.name)}</h3>
        <div class="counts"><div><b class="num">${p.n_all}</b><span>species</span></div><div><b class="num">${p.n_orchid}</b><span>orchids</span></div></div>
        ${rows.length ? `<ul class="plist">${rows.map(([sp, fam]) => `<li><i>${esc(sp)}</i><span class="fam">${esc(fam || "")}</span></li>`).join("")}</ul>`
          : `<p class="note">No ${NOUN[layer]} from the collection grow wild here.</p>`}`;
    }

    function renderSpecies(sp) {
      const codes = speciesRegions[sp];
      const info = speciesInfo[sp];
      const names = codes.map((c) => features.get(c)).filter(Boolean).sort((a, b) => a.properties.name.localeCompare(b.properties.name));
      aside.innerHTML = `
        <button type="button" class="back">← Richest regions</button>
        <span class="label">Species</span>
        <h3 class="species">${esc(sp)}</h3>
        <p class="note">${esc(info.fam || "")}${info.orchid ? " · orchid" : ""} · native to ${codes.length} region${codes.length > 1 ? "s" : ""}</p>
        <ul class="linklist">${names.map((x) => `<li><button type="button" data-code="${esc(x.properties.code)}"><span>${esc(x.properties.name)}</span><span>${x.properties.n_all} species</span></button></li>`).join("")}</ul>`;
    }

    function selectRegion(code, fly) {
      if (!features.has(code)) return;
      selected = code; searched = null;
      $("#q").value = ""; $("#search").classList.remove("has-value");
      paint(); renderRegion(code);
      if (fly) goTo([code]);
    }
    function showSpecies(sp) {
      searched = sp; selected = null;
      $("#search").classList.add("has-value");
      paint(); renderSpecies(sp); goTo(speciesRegions[sp]);
    }
    function home() {
      selected = null; searched = null;
      $("#q").value = ""; $("#search").classList.remove("has-value");
      paint(); renderHome();
      map.easeTo({ center: HOME.center, zoom: homeZoom(), duration: dur(750), easing: snap });
    }

    aside.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.classList.contains("back")) home();
      else if (b.dataset.code) selectRegion(b.dataset.code, true);
    });

    document.querySelectorAll(".chip[data-layer]").forEach((chip) => chip.addEventListener("click", () => {
      layer = chip.dataset.layer;
      document.querySelectorAll(".chip[data-layer]").forEach((c) => c.setAttribute("aria-pressed", String(c === chip)));
      paint();
      if (searched) renderSpecies(searched); else if (selected) renderRegion(selected); else renderHome();
    }));

    const q = $("#q");
    function trySearch(commit) {
      const v = q.value.trim().toLowerCase();
      $("#search").classList.toggle("has-value", !!v);
      if (!v) { if (searched) home(); return; }
      let hit = allSpecies.find((s) => s.toLowerCase() === v);
      if (!hit && commit) hit = allSpecies.find((s) => s.toLowerCase().startsWith(v)) || allSpecies.find((s) => s.toLowerCase().includes(v));
      if (hit) { q.value = hit; showSpecies(hit); }
    }
    q.addEventListener("input", () => trySearch(false));
    q.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); trySearch(true); } });
    $("#q-clear").addEventListener("click", () => { q.value = ""; home(); q.focus(); });

    $("#zoom-in").addEventListener("click", () => map.zoomIn({ duration: dur(280), easing: snap }));
    $("#zoom-out").addEventListener("click", () => map.zoomOut({ duration: dur(280), easing: snap }));
    $("#zoom-reset").addEventListener("click", home);

    map.on("load", () => {
      paint(); renderHome();
      map.on("mousemove", "fill", (e) => {
        map.getCanvas().style.cursor = "pointer";
        map.setFilter("hover", ["==", ["get", "code"], e.features[0].properties.code]);
      });
      map.on("mouseleave", "fill", () => {
        map.getCanvas().style.cursor = "";
        map.setFilter("hover", ["==", ["get", "code"], ""]);
      });
      map.on("click", "fill", (e) => selectRegion(e.features[0].properties.code, false));
    });
    window.addEventListener("resize", () => map.resize());
  }

  // ------------------------------------------------------------ Dracula map
  function draculaMap(regions, d) {
    const [w, s, e, n] = d.bounds;
    const corners = [[w, n], [e, n], [e, s], [w, s]];
    let scen = "ssp585";
    const order = Object.keys(d.species).sort((a, b) => d.species[b].n - d.species[a].n || a.localeCompare(b));
    let sel = d.species["Dracula sodiroi"] ? "Dracula sodiroi" : order[0];
    const points = {
      type: "FeatureCollection",
      features: d.points.map(([sp, lon, lat]) => ({ type: "Feature", properties: { sp }, geometry: { type: "Point", coordinates: [lon, lat] } })),
    };

    $("#d-species").innerHTML = order.map((sp) => `<option value="${esc(sp)}">${esc(sp)} (${d.species[sp].n})</option>`).join("");

    const el = $("#dmap");
    const map = new maplibregl.Map({
      container: el,
      style: {
        version: 8,
        projection: { type: "globe" },
        sources: {
          regions: { type: "geojson", data: regions },
          graticule: { type: "geojson", data: graticule() },
          w126: { type: "image", url: "data/warming_ssp126.png", coordinates: corners },
          w585: { type: "image", url: "data/warming_ssp585.png", coordinates: corners },
          pts: { type: "geojson", data: points },
        },
        layers: [
          { id: "ocean", type: "background", paint: { "background-color": OCEAN } },
          { id: "graticule", type: "line", source: "graticule", paint: { "line-color": "#D3DAE0", "line-width": 0.6 } },
          { id: "land", type: "fill", source: "regions", paint: { "fill-color": LAND } },
          { id: "w126", type: "raster", source: "w126", paint: { "raster-opacity": 0, "raster-fade-duration": 0, "raster-opacity-transition": { duration: dur(320), delay: 0 } } },
          { id: "w585", type: "raster", source: "w585", paint: { "raster-opacity": 1, "raster-fade-duration": 0, "raster-opacity-transition": { duration: dur(320), delay: 0 } } },
          { id: "borders", type: "line", source: "regions", paint: { "line-color": "#FFFFFF", "line-width": 0.8 } },
          { id: "pts", type: "circle", source: "pts", paint: { "circle-radius": 4.5, "circle-color": "#FFFFFF", "circle-stroke-color": INK, "circle-stroke-width": 1.4 } },
          { id: "pts-sel", type: "circle", source: "pts", filter: ["==", ["get", "sp"], sel], paint: { "circle-radius": 6.5, "circle-color": INK, "circle-stroke-color": "#FFFFFF", "circle-stroke-width": 2 } },
        ],
      },
      center: [-80, 5],
      zoom: 3,
      minZoom: 1.6,
      maxZoom: 7.5,
      dragRotate: false,
      pitchWithRotate: false,
      attributionControl: false,
    });
    map.touchZoomRotate.disableRotation();
    map.keyboard.disableRotation();
    map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: "GBIF · CHELSA v2.1" }), "bottom-left");

    function pct(v) { return v == null ? "–" : v + "%"; }
    function render() {
      const sp = d.species[sel], m = sp[scen];
      const env = m.env == null
        ? `<b>Too few records <small>(needs 5+)</small></b>`
        : `<b class="num">${m.env}% <small>(models ${m.envLo}–${m.envHi}%)</small></b>`;
      $("#d-card").innerHTML = `
        <div class="card-head"><h3>${esc(sel)}</h3><span>${sp.n} localit${sp.n === 1 ? "y" : "ies"} · ${esc(sp.countries.join(", "))}</span></div>
        <div class="row"><span>Warming of the warmest month</span><b class="hot num">+${m.warm} °C <small>(${m.warmLo}–${m.warmHi})</small></b></div>
        <div class="row"><span>Sites past the genus heat limit</span><b class="num">${pct(m.limitToday)} → ${pct(m.limit)}</b></div>
        <div class="row"><span>Sites outside its own temperature range</span>${env}</div>`;
      const g = d.genus[scen];
      $("#g-warm").textContent = `+${g.warm.toFixed(1)} °C`;
      $("#g-limit").textContent = `5% → ${g.limit}%`;
      $("#g-limit-note").textContent = `sites past the genus heat limit (models ${g.range}%)`;
      $("#d-species").value = sel;
    }

    function setScen(k) {
      scen = k;
      document.querySelectorAll(".toggle button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.scen === k)));
      if (map.loaded() || map.isStyleLoaded()) {
        map.setPaintProperty("w585", "raster-opacity", k === "ssp585" ? 1 : 0);
        map.setPaintProperty("w126", "raster-opacity", k === "ssp126" ? 1 : 0);
      }
      render();
    }
    function pick(sp, fly) {
      sel = sp;
      if (map.getLayer("pts-sel")) map.setFilter("pts-sel", ["==", ["get", "sp"], sp]);
      render();
      if (fly) {
        const pts = d.points.filter((p) => p[0] === sp);
        const lon = pts.reduce((a, p) => a + p[1], 0) / pts.length, lat = pts.reduce((a, p) => a + p[2], 0) / pts.length;
        map.easeTo({ center: [lon, lat], duration: dur(650), easing: snap });
      }
    }

    document.querySelectorAll(".toggle button").forEach((b) => b.addEventListener("click", () => setScen(b.dataset.scen)));
    $("#d-species").addEventListener("change", (e) => pick(e.target.value, true));
    map.on("load", () => {
      map.setZoom(fitZoom(el, 3.4));
      map.on("mouseenter", "pts", () => { map.getCanvas().style.cursor = "pointer"; });
      map.on("mouseleave", "pts", () => { map.getCanvas().style.cursor = ""; });
      map.on("click", "pts", (ev) => pick(ev.features[0].properties.sp, false));
    });
    window.addEventListener("resize", () => map.resize());
    render();
  }

  // ---------------------------------------------------------------- motion
  function reveals() {
    const els = document.querySelectorAll(".reveal");
    if (!("IntersectionObserver" in window)) { els.forEach((x) => x.classList.add("in")); return; }
    // Watch each element's parent: a fully clipped element has no visible area,
    // so the browser would never report the element itself as on screen.
    const parents = new Set([...els].map((x) => x.parentElement));
    const io = new IntersectionObserver((entries) => entries.forEach((en) => {
      if (!en.isIntersecting) return;
      en.target.querySelectorAll(":scope > .reveal").forEach((x, i) => {
        x.style.transitionDelay = `${i * 80}ms`;
        x.classList.add("in");
      });
      io.unobserve(en.target);
    }), { threshold: 0.1 });
    parents.forEach((x) => io.observe(x));
  }

  function parallax() {
    if (!motionOK) return;
    const bands = [...document.querySelectorAll(".band")];
    let ticking = false;
    function update() {
      const vh = window.innerHeight;
      for (const b of bands) {
        const r = b.getBoundingClientRect();
        if (r.bottom < -100 || r.top > vh + 100) continue;
        const y = (r.top + r.height / 2 - vh / 2) * -0.12;
        b.querySelector("img").style.transform = `translate3d(0, ${y.toFixed(1)}px, 0)`;
      }
      ticking = false;
    }
    window.addEventListener("scroll", () => { if (!ticking) { ticking = true; requestAnimationFrame(update); } }, { passive: true });
    update();
  }

  reveals();
  parallax();

  Promise.all(["data/regions.geojson", "data/region_species.json", "data/dracula.json"].map((u) => fetch(u).then((r) => r.json())))
    .then(([regions, bySpecies, dracula]) => {
      originMap(regions, bySpecies);
      draculaMap(regions, dracula);
    })
    .catch((err) => {
      console.error(err);
      $("#aside").innerHTML = '<p class="note">The map data could not load. If you opened this file directly, serve the folder instead (for example: python3 -m http.server).</p>';
    });
})();
