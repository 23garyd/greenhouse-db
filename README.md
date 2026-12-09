# Greenhouse Collection Database

A cleaned, checked database of the Dartmouth greenhouse living collection
(about 1,430 plants), built from the two collection spreadsheets. It does four things:

- merges the orchid and general sheets into one SQLite database
- checks every name against Kew's World Checklist of Vascular Plants (WCVP)
- looks up IUCN Red List status for every species
- maps where the collection's wild species come from

Built for the Eggleston Plant Science Fellowship at the Dartmouth Life Sciences
Greenhouse. This repository holds the pipeline code only: the collection spreadsheets,
the database, and the IUCN API key stay out of git (see `.gitignore`).

## Setup (once)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
bash get_external_data.sh          # downloads WCVP + region boundaries (~90 MB)
```

Put the two spreadsheets in `data/raw/`. Any file names containing `Orchid` and
`Greenhouse` work. Put the Red List key in `.env` as `IUCN_API_KEY=...`.

## Run

```bash
bash run_all.sh
```

or one step at a time:

| Step | Script | What it does |
|---|---|---|
| 1 | `pipeline/01_clean.py` | Parses names, cultivars, awards, hybrid parentage, locations and origins; flags anything uncertain |
| 2 | `pipeline/02_build_db.py` | Builds `greenhouse.sqlite` from `schema.sql` |
| 3 | `pipeline/03_match_wcvp.py` | Matches names to WCVP, finds outdated names and typos, attaches native ranges |
| 4 | `pipeline/04_redlist.py` | Red List status per species (cached; about 10 min the first time) |
| 5 | `pipeline/05_make_map.py` | Writes `output/origins_map.html` |

Step 2 rebuilds the database from scratch. It refuses to run if care events
have been logged, so they can't be wiped by accident.

## Outputs

- `greenhouse.sqlite`: open with [DB Browser for SQLite](https://sqlitebrowser.org/) or
  `sqlite3`. Start with the `collection` view (one readable row per plant) and the
  `threatened` view.
- `output/origins_map.html`: open in a browser.
- `data/review/`: lists for greenhouse staff to check:
  - `needs_review.csv`: records the cleaner couldn't parse with confidence, with the Excel row
  - `names_outdated.csv`: names WCVP now treats as synonyms, with the current name
  - `names_fuzzy.csv`: probable misspellings and the closest real name (confirm each one)
  - `names_unmatched.csv`: names with no WCVP match (non-vascular plants, typos, abbreviations)
  - `family_mismatches.csv`: family in the spreadsheet differs from WCVP

The script never changes the spreadsheets. Corrections go into the source data,
then the pipeline is rerun.

## Database tables

`accessions` (one per plant) → `taxa` (one per botanical name, with WCVP match) →
`taxon_native_areas` → `wgsrpd_regions`. Also `locations`, `redlist`, and
`care_events` (empty, ready for logging repots, divisions, mounts and blooms).
See `schema.sql` for every column.

## Notes and limits

- Hybrids (grex names, crosses, cultivars of unnamed hybrids) have no wild range and
  aren't in WCVP. They link to a genus-level row and are left off the map.
- Orchid grex names are governed by the RHS orchid register, not WCVP, so they
  aren't checked here.
- Liverworts and algae (e.g. *Marchantia*, marimo) aren't vascular plants, so WCVP
  doesn't cover them.
- Fuzzy matches are suggestions. A person should confirm each one.
- The Red List lags taxonomy, so step 4 also tries the name as written when the
  current name isn't found.

## Data sources

- Govaerts R (ed.). WCVP: World Checklist of Vascular Plants. Royal Botanic Gardens, Kew.
  https://doi.org/10.34885/egs6-cp24
- Brummitt RK (2001). World Geographical Scheme for Recording Plant Distributions, 2nd ed.
  TDWG. https://github.com/tdwg/wgsrpd
- IUCN. The IUCN Red List of Threatened Species. https://www.iucnredlist.org
  (non-commercial use; raw assessment data not redistributed)
