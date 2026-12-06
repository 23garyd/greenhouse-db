"""
Step 4: Look up IUCN Red List status for every species in the collection.

Reads:   greenhouse.sqlite (after step 3), IUCN_API_KEY from .env
Writes:  redlist table in greenhouse.sqlite
         data/external/iucn_cache.json   so each species is only ever asked once

Queries the accepted WCVP name first. If the Red List doesn't know it, tries the
name as written in the spreadsheet, since the Red List sometimes still uses an
older name. A 404 means the species has never been assessed.

Run time: ~900 species at about 2 per second, so roughly 8–10 minutes the first
time. Rerunning only asks about species not already in the cache. Use --refresh
to ask again about everything.

Data use: IUCN Red List data, non-commercial. Cite as
  IUCN. 2026. The IUCN Red List of Threatened Species. Version <year-version>.
  https://www.iucnredlist.org
"""
import json
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "greenhouse.sqlite"
CACHE = ROOT / "data" / "external" / "iucn_cache.json"
BASE = "https://api.iucnredlist.org/api/v4"
PAUSE = 0.5  # seconds between requests


def is_global(a):
    for s in a.get("scopes") or []:
        desc = s.get("description")
        desc = desc.get("en") if isinstance(desc, dict) else desc
        if str(s.get("code")) == "1" or (desc and desc.lower() == "global"):
            return True
    return False


def summarize(payload):
    """Pick the latest global assessment out of an API response."""
    assessments = payload.get("assessments") or []
    if not assessments:
        return None
    pool = [a for a in assessments if is_global(a)] or assessments
    latest = [a for a in pool if a.get("latest")] or sorted(
        pool, key=lambda a: a.get("year_published") or 0)[-1:]
    a = latest[0]
    return {
        "category": a.get("red_list_category_code") or a.get("category"),
        "year_published": a.get("year_published"),
        "assessment_id": a.get("assessment_id"),
    }


def ask(session, name):
    parts = name.replace("×", " ").split()
    genus, species = parts[0], parts[1]
    for attempt in range(5):
        r = session.get(f"{BASE}/taxa/scientific_name",
                        params={"genus_name": genus, "species_name": species}, timeout=30)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code in (401, 403):
            raise SystemExit("The Red List rejected the API key. Check IUCN_API_KEY in .env.")
        if r.status_code == 404:
            return {"found": False}
        r.raise_for_status()
        s = summarize(r.json())
        return {"found": bool(s), **(s or {})}
    raise SystemExit(f"Gave up on {name} after repeated server errors. Rerun later; progress is saved.")


def main():
    load_dotenv(ROOT / ".env")
    key = os.environ.get("IUCN_API_KEY")
    if not key:
        raise SystemExit("No IUCN_API_KEY found. Put it in .env in the project folder.")
    if not DB.exists():
        raise SystemExit("Run steps 1–3 first.")

    cache = json.loads(CACHE.read_text()) if CACHE.exists() and "--refresh" not in sys.argv else {}
    con = sqlite3.connect(DB)
    names = con.execute("""
        SELECT accepted_species,
               MIN(genus || ' ' || CASE WHEN is_nothospecies = 1 THEN '× ' ELSE '' END || species)
        FROM taxa WHERE accepted_species IS NOT NULL GROUP BY accepted_species
        ORDER BY accepted_species""").fetchall()

    session = requests.Session()
    session.headers.update({"Authorization": key, "Accept": "application/json"})
    todo = [(acc, rec) for acc, rec in names if acc not in cache]
    print(f"{len(names)} species; {len(names) - len(todo)} already cached; asking about {len(todo)}.")

    for i, (acc, recorded) in enumerate(todo, 1):
        result = ask(session, acc)
        result["queried_name"] = acc
        recorded_binomial = " ".join(recorded.replace("×", " ").split()[:2])
        if not result["found"] and recorded_binomial != " ".join(acc.replace("×", " ").split()[:2]):
            time.sleep(PAUSE)
            alt = ask(session, recorded_binomial)
            if alt["found"]:
                result = {**alt, "queried_name": recorded_binomial}
        result["retrieved_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        cache[acc] = result
        if i % 25 == 0 or i == len(todo):
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(json.dumps(cache, indent=1, sort_keys=True))
            print(f"  {i}/{len(todo)}")
        time.sleep(PAUSE)

    con.execute("DELETE FROM redlist")
    con.executemany(
        "INSERT INTO redlist (species_name, queried_name, found, category, year_published, "
        "assessment_id, retrieved_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(acc, c.get("queried_name"), int(c["found"]), c.get("category"), c.get("year_published"),
          None if c.get("assessment_id") is None else str(c["assessment_id"]), c["retrieved_at"])
         for acc, c in cache.items() if acc in {n for n, _ in names}],
    )
    con.commit()

    print("\nRed List categories (species):")
    for cat, n in con.execute("""SELECT COALESCE(category, 'not assessed'), COUNT(*) FROM redlist
                                 GROUP BY 1 ORDER BY 2 DESC"""):
        print(f"  {cat:14s} {n}")
    t_sp, t_pl = con.execute("""SELECT COUNT(DISTINCT t.accepted_species), COUNT(*)
                                FROM accessions a JOIN taxa t USING (taxon_id)
                                JOIN redlist r ON r.species_name = t.accepted_species
                                WHERE r.category IN ('CR', 'EN', 'VU')""").fetchone()
    print(f"\nThreatened (CR/EN/VU): {t_sp} species, {t_pl} plants. See the 'threatened' view.")
    con.close()


if __name__ == "__main__":
    main()
