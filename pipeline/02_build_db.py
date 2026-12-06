"""
Step 2: Build the SQLite database from the cleaned records.

Reads:   schema.sql, data/interim/accessions_clean.csv
Writes:  greenhouse.sqlite

Rebuilds the database from scratch each run. If care events have been
logged in an existing database, it stops rather than deleting them
(run with --force to rebuild anyway).
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "greenhouse.sqlite"
CLEAN = ROOT / "data" / "interim" / "accessions_clean.csv"
SCHEMA = ROOT / "schema.sql"


def none_if_nan(v):
    return None if pd.isna(v) else v


def guard_existing_care_events():
    if not DB.exists() or "--force" in sys.argv:
        return
    with sqlite3.connect(DB) as con:
        try:
            n = con.execute("SELECT COUNT(*) FROM care_events").fetchone()[0]
        except sqlite3.OperationalError:
            return
    if n:
        raise SystemExit(f"{DB.name} already has {n} care events. Back it up, then rerun with --force.")


def name_as_recorded(genus, species, rank, infra, notho):
    parts = [genus]
    if species:
        parts.append(("× " if notho else "") + species)
    if rank and infra:
        parts += [rank, infra]
    return " ".join(parts)


def main():
    if not CLEAN.exists():
        raise SystemExit("Run pipeline/01_clean.py first.")
    guard_existing_care_events()
    df = pd.read_csv(CLEAN, dtype=str)

    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA.read_text())

    # Locations
    locs = df[["location_code", "location_label"]].dropna().drop_duplicates("location_code")
    con.executemany(
        "INSERT INTO locations VALUES (?, ?, ?)",
        [(c, l, "room" if c.isdigit() else "other") for c, l in locs.itertuples(index=False)],
    )

    # Taxa: species-level names get their own row; hybrids and unidentified
    # plants point at a genus-level row.
    taxon_ids = {}

    def taxon_for(r):
        has_species = r.name_type in {"species", "infraspecific", "nothospecies"} and pd.notna(r.species)
        notho = int(r.name_type == "nothospecies")
        if has_species:
            rank_ = r.infra_rank if pd.notna(r.infra_rank) and pd.notna(r.infra_name) else None
            infra = r.infra_name if rank_ else None
            key = (r.genus, r.species, rank_, infra, notho)
            rank = "infraspecific" if infra else "species"
        else:
            key = (r.genus, None, None, None, 0)
            rank = "genus"
        if key not in taxon_ids:
            cur = con.execute(
                "INSERT INTO taxa (rank, family_listed, genus, species, infra_rank, infra_name, "
                "is_nothospecies, name_as_recorded) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (rank, none_if_nan(r.family_listed), *key, name_as_recorded(*key)),
            )
            taxon_ids[key] = cur.lastrowid
        return taxon_ids[key]

    rows = []
    for r in df.itertuples(index=False):
        rows.append((
            r.record_id, none_if_nan(r.accession_number),
            None if pd.isna(r.accession_year) else int(float(r.accession_year)),
            none_if_nan(r.accession_division), r.source_sheet, int(r.source_row), taxon_for(r),
            r.name_type, none_if_nan(r.name_note), none_if_nan(r.grex), none_if_nan(r.cultivar),
            none_if_nan(r.award), none_if_nan(r.hybrid_parentage), none_if_nan(r.authority),
            none_if_nan(r.common_name), none_if_nan(r.location_code), none_if_nan(r.location_detail),
            int(r.location_uncertain == "True"), none_if_nan(r.native_range_text),
            int(r.origin_is_hybrid == "True"), none_if_nan(r.acquisition_note),
            int(r.needs_review == "True"), none_if_nan(r.review_reasons),
            none_if_nan(r.raw_name), none_if_nan(r.raw_extra), none_if_nan(r.location_raw),
            none_if_nan(r.origin_raw),
        ))
    con.executemany(f"INSERT INTO accessions VALUES ({', '.join('?' * 27)})", rows)
    con.commit()

    q = lambda sql: con.execute(sql).fetchone()[0]
    print(f"Built {DB.name}")
    print(f"  accessions: {q('SELECT COUNT(*) FROM accessions')}")
    n_taxa = q("SELECT COUNT(*) FROM taxa")
    n_genus = q("SELECT COUNT(*) FROM taxa WHERE rank = 'genus'")
    print(f"  taxa:       {n_taxa} ({n_taxa - n_genus} species-level, {n_genus} genus-level)")
    print(f"  locations:  {q('SELECT COUNT(*) FROM locations')}")
    con.close()


if __name__ == "__main__":
    main()
