"""
Step 3: Check every name against the World Checklist of Vascular Plants (WCVP)
and attach native ranges.

Reads:   greenhouse.sqlite (from step 2)
         data/external/wcvp/wcvp_names.csv, wcvp_distribution.csv
           (download wcvp.zip from https://sftp.kew.org/pub/data-repositories/WCVP/ and unzip)
Writes:  taxa match columns, wgsrpd_regions, taxon_native_areas in greenhouse.sqlite
         data/review/names_outdated.csv    names WCVP treats as synonyms, with the current name
         data/review/names_fuzzy.csv       probable typos, matched to the closest real name
         data/review/names_unmatched.csv   names with no WCVP match
         data/review/family_mismatches.csv family in the spreadsheet differs from WCVP

Matching order for each name:
  1. exact match on the full name (with × hybrid signs ignored)
  2. for varieties/subspecies with no match, fall back to the species
  3. close spelling match within the genus (difflib), flagged for review
  4. a synonym listed in the spreadsheet ('syn. ...'), flagged for review
When a name has several WCVP entries (homonyms), prefer Accepted names and the
family written in the spreadsheet.

Cite: Govaerts R (ed.). WCVP: World Checklist of Vascular Plants. Royal Botanic
Gardens, Kew. https://doi.org/10.34885/egs6-cp24
"""
import csv
import difflib
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "greenhouse.sqlite"
WCVP = ROOT / "data" / "external" / "wcvp"
REVIEW = ROOT / "data" / "review"

STATUS_RANK = {"Accepted": 0, "Artificial Hybrid": 0, "Synonym": 1, "Orthographic": 2,
               "Unplaced": 3, "Local Biotype": 4, "Illegitimate": 5, "Invalid": 6, "Misapplied": 9}
FUZZY_CUTOFF = 0.85


def norm(s):
    return re.sub(r"\s+", " ", str(s).replace("×", " ").lower()).strip()


def load_wcvp():
    cols = ["plant_name_id", "taxon_rank", "taxon_status", "family", "genus", "species_hybrid",
            "species", "infraspecific_rank", "infraspecies", "taxon_name", "taxon_authors",
            "accepted_plant_name_id", "geographic_area", "lifeform_description", "climate_description"]
    print("Loading WCVP names (about 1.4 million rows)...")
    w = pd.read_csv(WCVP / "wcvp_names.csv", sep="|", dtype=str, quoting=csv.QUOTE_NONE,
                    usecols=cols, keep_default_na=False)
    w["key"] = w["taxon_name"].map(norm)
    return w


class Matcher:
    def __init__(self, w):
        self.w = w
        self.by_id = w.set_index("plant_name_id")
        self.by_key = defaultdict(list)
        for i, k in zip(w.index, w["key"]):
            self.by_key[k].append(i)
        genera = w.loc[w["taxon_rank"] == "Genus", "genus"]
        self.genera = sorted(set(genera))
        self.genus_families = w.groupby("genus")["family"].apply(set).to_dict()
        sp = w[w["taxon_rank"] == "Species"]
        self.epithets_by_genus = sp.groupby("genus")["species"].apply(lambda s: sorted(set(s))).to_dict()

    def best(self, key, family=None, authority=None):
        idx = self.by_key.get(key)
        if not idx:
            return None
        rows = self.w.loc[idx]

        def score(r):
            s = STATUS_RANK.get(r.taxon_status, 8) * 10
            if family and r.family != family:
                s += 5
            if authority and r.taxon_authors and authority.split(",")[0].strip().startswith(
                    r.taxon_authors.split(" ex ")[-1][:4]):
                s -= 2
            return s

        return min((r for _, r in rows.iterrows()), key=score)

    def accepted(self, row):
        aid = row.accepted_plant_name_id
        if aid and aid in self.by_id.index:
            a = self.by_id.loc[aid]
            return aid, a
        return None, None

    def fuzzy(self, genus, species, family=None):
        """Closest real name within the (possibly misspelled) genus."""
        g = genus if genus in self.epithets_by_genus or genus in self.genera else None
        g_score = 1.0
        if not g:
            # A misspelled genus is only accepted if WCVP puts the corrected genus in the
            # same family; otherwise e.g. liverworts (not in WCVP) get matched to random
            # flowering-plant genera with similar spellings.
            close = difflib.get_close_matches(genus, self.genera, n=3, cutoff=FUZZY_CUTOFF)
            close = [c for c in close if not family or family in self.genus_families.get(c, set())]
            if not close:
                return None, 0
            g = close[0]
            g_score = difflib.SequenceMatcher(None, genus, g).ratio()
        if not species:
            return self.best(norm(g), family), g_score
        eps = self.epithets_by_genus.get(g, [])
        close = difflib.get_close_matches(species, eps, n=1, cutoff=FUZZY_CUTOFF)
        if not close:
            return None, 0
        s_score = difflib.SequenceMatcher(None, species, close[0]).ratio()
        return self.best(norm(f"{g} {close[0]}"), family), round(g_score * s_score, 3)


def expand_abbrev_synonym(syn, genus):
    """'Den lindleyi' / 'V. suavis' / 'pardalina' -> full binomial guesses."""
    syn = re.split(r",", syn)[0].strip()
    parts = syn.split()
    if len(parts) == 1:
        return f"{genus} {parts[0]}"
    if len(parts[0]) <= 4 or parts[0].endswith("."):
        return f"{genus} {' '.join(parts[1:])}"  # abbreviated genus: assume same genus
    return syn


def main():
    if not DB.exists():
        raise SystemExit("Run pipeline/02_build_db.py first.")
    REVIEW.mkdir(parents=True, exist_ok=True)
    w = load_wcvp()
    m = Matcher(w)

    con = sqlite3.connect(DB)
    taxa = pd.read_sql("SELECT * FROM taxa", con)
    taxa = taxa.astype(object).where(taxa.notna(), None)  # NaN -> None so empty fields test False
    notes = pd.read_sql(
        "SELECT taxon_id, group_concat(name_note, ' | ') AS notes, "
        "group_concat(authority, ' | ') AS authorities FROM accessions GROUP BY taxon_id", con
    ).set_index("taxon_id").fillna("")

    results = []
    for t in taxa.itertuples(index=False):
        fam = t.family_listed if t.family_listed else None
        auth = None
        if t.taxon_id in notes.index and notes.at[t.taxon_id, "authorities"]:
            auth = notes.at[t.taxon_id, "authorities"].split(" | ")[0]
        res = dict(taxon_id=t.taxon_id, match_type="none", match_score=None, row=None)

        if t.rank == "genus":
            row = m.best(norm(t.genus), fam)
            if row is not None:
                res.update(match_type="exact", row=row)
            else:
                row, sc = m.fuzzy(t.genus, None, fam)
                if row is not None:
                    res.update(match_type="fuzzy", match_score=sc, row=row)
        else:
            sp_key = norm(f"{t.genus} {t.species}")
            full_key = norm(f"{t.genus} {t.species} {t.infra_rank} {t.infra_name}") if t.infra_name else sp_key
            row = m.best(full_key, fam, auth)
            if row is not None:
                res.update(match_type="exact", row=row)
            elif t.infra_name and (row := m.best(sp_key, fam, auth)) is not None:
                res.update(match_type="species_fallback", row=row)
            else:
                row, sc = m.fuzzy(t.genus, t.species, fam)
                if row is not None:
                    res.update(match_type="fuzzy", match_score=sc, row=row)
                elif t.taxon_id in notes.index and notes.at[t.taxon_id, "notes"]:
                    for syn in re.findall(r"listed synonym: ([^;|]+)", notes.at[t.taxon_id, "notes"]):
                        guess = expand_abbrev_synonym(syn, t.genus)
                        row = m.best(norm(guess), fam)
                        if row is not None:
                            res.update(match_type="via_listed_synonym", row=row)
                            break
        results.append(res)

    # Write match results to taxa
    updates = []
    for res in results:
        row = res["row"]
        if row is None:
            updates.append(dict(taxon_id=res["taxon_id"], match_type="none"))
            continue
        aid, acc = m.accepted(row)
        acc_species = None
        if acc is not None and acc.taxon_rank != "Genus" and acc.species:
            acc_species = f"{acc.genus} {'× ' if acc.species_hybrid else ''}{acc.species}"
        updates.append(dict(
            taxon_id=res["taxon_id"], wcvp_id=row.plant_name_id, wcvp_status=row.taxon_status,
            match_type=res["match_type"], match_score=res["match_score"], matched_name=row.taxon_name,
            accepted_wcvp_id=aid,
            accepted_name=None if acc is None else acc.taxon_name,
            accepted_authors=None if acc is None else acc.taxon_authors,
            accepted_species=acc_species,
            accepted_family=row.family if acc is None else acc.family,
            lifeform=None if acc is None else (acc.lifeform_description or None),
            climate=None if acc is None else (acc.climate_description or None),
            wcvp_native_range=None if acc is None else (acc.geographic_area or None),
        ))
    up = pd.DataFrame(updates)
    cols = [c for c in up.columns if c != "taxon_id"]
    con.executemany(
        f"UPDATE taxa SET {', '.join(c + ' = ?' for c in cols)} WHERE taxon_id = ?",
        [tuple(None if pd.isna(v) else v for v in r[cols]) + (int(r["taxon_id"]),)
         for _, r in up.iterrows()],
    )
    con.execute("""UPDATE taxa SET family_mismatch = CASE
                     WHEN accepted_family IS NULL OR family_listed IS NULL THEN NULL
                     WHEN family_listed = accepted_family THEN 0 ELSE 1 END""")

    # Native ranges (native, not extinct, not doubtful)
    print("Loading WCVP distributions...")
    d = pd.read_csv(WCVP / "wcvp_distribution.csv", sep="|", dtype=str, keep_default_na=False)
    regions = d[["area_code_l3", "area", "region_code_l2", "region", "continent_code_l1", "continent"]]
    regions = regions[regions["area_code_l3"] != ""].drop_duplicates("area_code_l3")
    con.execute("DELETE FROM taxon_native_areas")
    con.execute("DELETE FROM wgsrpd_regions")
    con.executemany("INSERT INTO wgsrpd_regions VALUES (?, ?, ?, ?, ?, ?)",
                    regions.itertuples(index=False, name=None))
    native = d[(d["introduced"] == "0") & (d["extinct"] == "0") & (d["location_doubtful"] == "0")
               & (d["area_code_l3"] != "")]
    areas_by_id = native.groupby("plant_name_id")["area_code_l3"].apply(set).to_dict()

    acc = pd.read_sql("SELECT taxon_id, accepted_wcvp_id, accepted_species FROM taxa "
                      "WHERE accepted_wcvp_id IS NOT NULL AND rank != 'genus'", con)
    species_id = {}
    sp_rows = w[(w["taxon_rank"] == "Species") & (w["taxon_status"] == "Accepted")]
    for pid, name in zip(sp_rows["plant_name_id"], sp_rows["taxon_name"]):
        species_id[name] = pid
    pairs = []
    for tid, aid, sp in acc.itertuples(index=False):
        areas = areas_by_id.get(aid) or areas_by_id.get(species_id.get(sp, ""), set())
        pairs += [(tid, a) for a in sorted(areas)]
    con.executemany("INSERT INTO taxon_native_areas (taxon_id, area_code_l3) VALUES (?, ?)", pairs)
    con.commit()

    # Review files
    def n_plants(sql_where):
        return pd.read_sql(f"""
            SELECT t.name_as_recorded, t.family_listed, t.matched_name, t.wcvp_status, t.match_type,
                   t.match_score, t.accepted_name, t.accepted_family,
                   COUNT(a.record_id) AS n_plants,
                   group_concat(DISTINCT a.location_code) AS locations,
                   group_concat(a.record_id) AS record_ids
            FROM taxa t JOIN accessions a USING (taxon_id)
            WHERE {sql_where}
            GROUP BY t.taxon_id ORDER BY t.genus, t.species""", con)

    outdated = n_plants("t.wcvp_status = 'Synonym' AND t.rank != 'genus'")
    fuzzy = n_plants("t.match_type IN ('fuzzy', 'via_listed_synonym')")
    unmatched = n_plants("t.match_type = 'none'")
    fam = n_plants("t.family_mismatch = 1")
    outdated.to_csv(REVIEW / "names_outdated.csv", index=False)
    fuzzy.to_csv(REVIEW / "names_fuzzy.csv", index=False)
    unmatched.to_csv(REVIEW / "names_unmatched.csv", index=False)
    fam.drop_duplicates(["family_listed", "accepted_family"])[
        ["family_listed", "accepted_family", "name_as_recorded"]].to_csv(
        REVIEW / "family_mismatches.csv", index=False)

    q = lambda sql: con.execute(sql).fetchone()[0]
    sp_total = q("SELECT COUNT(*) FROM taxa WHERE rank != 'genus'")
    print(f"\nSpecies-level names: {sp_total}")
    for mt, n in con.execute("SELECT match_type, COUNT(*) FROM taxa WHERE rank != 'genus' "
                             "GROUP BY 1 ORDER BY 2 DESC"):
        print(f"  {mt:20s} {n}")
    n_acc = q("SELECT COUNT(*) FROM taxa WHERE rank != 'genus' AND wcvp_status = 'Accepted'")
    n_genus_none = q("SELECT COUNT(*) FROM taxa WHERE rank = 'genus' AND match_type = 'none'")
    print(f"  matched to a currently accepted name: {n_acc}")
    print(f"  outdated (synonyms):  {len(outdated)} names, {outdated['n_plants'].sum()} plants")
    print(f"Genus-level rows unmatched: {n_genus_none}")
    print(f"Family differs from WCVP: {fam['family_listed'].nunique()} listed families")
    print(f"Species with native ranges: {q('SELECT COUNT(DISTINCT taxon_id) FROM taxon_native_areas')}")
    print(f"Review files written to {REVIEW}")
    con.close()


if __name__ == "__main__":
    main()
