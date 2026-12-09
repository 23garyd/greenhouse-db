# Greenhouse Collection Database

![tests](https://github.com/23garyd/greenhouse-db/actions/workflows/tests.yml/badge.svg)

A living plant collection is only as useful as its records. The Dartmouth Life Sciences Greenhouse keeps about 1,430 plants, including rare orchids and threatened species, in two spreadsheets that grew over decades with different columns and conventions. This project turns them into one checked database: every name verified against Kew's World Checklist, every species linked to its native range and conservation status, and every uncertain value flagged for a person instead of guessed.

Built for the Eggleston Plant Science Fellowship. The collection data stays private; this repository holds the code, a synthetic sample dataset that runs end to end, and a climate analysis that uses only public data.

**[Visit the site: Mapping the Living Collection](https://23garyd.github.io/greenhouse-db/)** · **[Dracula climate-exposure analysis](climate/README.md)**

## What it does

| | |
|---|---|
| **Cleans** | Parses names, cultivars, awards, hybrid parentage, locations and origins from free text. On the real collection: 30 spellings of locations become 19 codes, and 80 records are flagged for staff to check rather than guessed. |
| **Checks names** | Matches every name to Kew's WCVP. On the real collection it found 159 outdated names, with the current name for each, and 45 probable misspellings with suggested corrections. |
| **Links to the world** | Attaches each species' native range (TDWG botanical countries) and IUCN Red List status. |
| **Maps** | Builds an interactive globe of where the collection's wild species come from (MapLibre GL, in `docs/`), with species search and a region browser. |
| **Rebuilds** | One command rebuilds everything from the spreadsheets. The scripts never edit the source files, so corrections go into the spreadsheets and the pipeline is rerun. |

## Run it on the sample data

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
bash get_external_data.sh     # once: WCVP + region boundaries (~90 MB download)
bash run_sample.sh            # ~30 seconds
pytest -q tests               # ~1 second, no downloads needed
```

The sample is 100 invented plant records in the same layout as the real spreadsheets (`sample/make_sample_data.py`). Every kind of problem the pipeline handles in the real data appears at least once. The review lists it produces are in [`sample/data/review/`](sample/data/review/): for example, `Paphiopedilum rothschildanum` is matched to *P. rothschildianum*, `Zygocactus truncatus` is updated to *Schlumbergera truncata*, and a liverwort is reported as outside WCVP's scope instead of being forced onto a flowering plant with a similar name.

## The website

`docs/` is a static site served by GitHub Pages: a MapLibre GL globe of the sample collection's origins and an interactive view of the Dracula climate analysis. `site/build_data.py` writes its data files from the sample database and the climate results; the real collection never reaches it. Dracula localities on the site are rounded to 0.1° so it doesn't pinpoint rare orchids. Preview locally with `python -m http.server -d docs 8000`.

## How it works

```
Orchid sheet ─┐
              ├─ 01 clean ── 02 build database ── 03 match to WCVP ── 04 Red List ── 05 map
General sheet ┘      │                                  │
                     └─ needs_review.csv                └─ names_outdated / names_fuzzy / names_unmatched.csv
```

| Step | Script | What it does |
|---|---|---|
| 1 | `pipeline/01_clean.py` | Parses both sheets into one table; flags anything uncertain with the Excel row |
| 2 | `pipeline/02_build_db.py` | Builds `greenhouse.sqlite` from `schema.sql`; refuses to run if care events have been logged, so they can't be wiped by accident |
| 3 | `pipeline/03_match_wcvp.py` | Name matching (below) and native ranges |
| 4 | `pipeline/04_redlist.py` | Red List status per species, cached so each species is asked once |
| 5 | `pipeline/05_make_map.py` | Writes the interactive map |

**Name matching**, in order: exact match on the full name; for a variety with no match, fall back to the species; a close spelling within the same genus (similarity ≥ 0.85); a synonym noted in the spreadsheet. A misspelled genus is only corrected if WCVP places the corrected genus in the family the spreadsheet gives, which stops non-vascular plants from being matched to flowering plants with similar names. Every fuzzy match goes to a review list for a person to confirm. The tests in `tests/` cover each of these cases.

**Database.** One row per plant (`accessions`) links to one row per name (`taxa`, with the WCVP match), which links to native regions (`taxon_native_areas` → `wgsrpd_regions`). There are also `locations`, `redlist`, and an empty `care_events` table ready for logging repots, divisions and blooms. See `schema.sql`.

## Running on the real collection

Put the two spreadsheets in `data/raw/` (file names containing `Orchid` and `Greenhouse`) and the Red List key in `.env` as `IUCN_API_KEY=...`, then run `bash run_all.sh`. Everything it writes (`data/`, `output/`, `greenhouse.sqlite`) is excluded from git. `GREENHOUSE_DATA=<folder>` points the pipeline at a different folder with the same layout; that is how the sample runs.

## Limits

- Hybrids and cultivars have no wild range and aren't in WCVP. They link to a genus-level row and are left off the map. Orchid grex names follow the RHS register, which isn't checked here.
- Liverworts and algae aren't vascular plants, so WCVP doesn't cover them.
- Fuzzy matches are suggestions. A person should confirm each one.
- The Red List lags taxonomy, so step 4 also tries the name as written when the current name isn't found.

## Data sources

- Govaerts R (ed.). WCVP: World Checklist of Vascular Plants. Royal Botanic Gardens, Kew. https://doi.org/10.34885/egs6-cp24
- Brummitt RK (2001). World Geographical Scheme for Recording Plant Distributions, 2nd ed. TDWG. https://github.com/tdwg/wgsrpd
- IUCN. The IUCN Red List of Threatened Species. https://www.iucnredlist.org (non-commercial use; raw assessment data not redistributed)
- Climate analysis sources are listed in [`climate/README.md`](climate/README.md).
