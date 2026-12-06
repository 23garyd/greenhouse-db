-- Greenhouse living-collection database (SQLite)
--
-- taxa         one row per botanical name as recorded in the collection
--              (species / infraspecific), or a genus-level row for hybrids and
--              unidentified plants. WCVP match results live here.
-- accessions   one row per plant record (an accessioned plant or a division of one)
-- locations    rooms and other places plants are kept
-- care_events  repotting, dividing, mounting, blooming, etc. (filled in over time)
-- wgsrpd_regions / taxon_native_areas   native ranges on the TDWG botanical-country map
-- redlist      IUCN Red List status by accepted species name

PRAGMA foreign_keys = ON;

CREATE TABLE locations (
    location_code   TEXT PRIMARY KEY,          -- '410', 'HALL', 'FLOOR-1', ...
    label           TEXT NOT NULL,
    kind            TEXT NOT NULL CHECK (kind IN ('room', 'other'))
);

CREATE TABLE taxa (
    taxon_id            INTEGER PRIMARY KEY,
    rank                TEXT NOT NULL CHECK (rank IN ('genus', 'species', 'infraspecific')),
    family_listed       TEXT,                  -- family as written in the spreadsheet
    genus               TEXT NOT NULL,
    species             TEXT,
    infra_rank          TEXT,                  -- 'var.', 'subsp.', 'f.'
    infra_name          TEXT,
    is_nothospecies     INTEGER NOT NULL DEFAULT 0,
    name_as_recorded    TEXT NOT NULL,

    -- filled by pipeline/03_match_wcvp.py
    wcvp_id             TEXT,                  -- plant_name_id of the matched name
    wcvp_status         TEXT,                  -- Accepted / Synonym / ...
    match_type          TEXT,                  -- exact / species_fallback / fuzzy / via_listed_synonym / none
    match_score         REAL,
    matched_name        TEXT,
    accepted_wcvp_id    TEXT,
    accepted_name       TEXT,
    accepted_authors    TEXT,
    accepted_species    TEXT,                  -- accepted binomial (used for Red List lookups)
    accepted_family     TEXT,
    family_mismatch     INTEGER,               -- 1 if family_listed differs from WCVP's family
    lifeform            TEXT,
    climate             TEXT,                  -- WCVP climate_description
    wcvp_native_range   TEXT,                  -- WCVP geographic_area (text)

    UNIQUE (genus, species, infra_rank, infra_name, is_nothospecies)
);

CREATE TABLE accessions (
    record_id           TEXT PRIMARY KEY,      -- O0001 (orchid sheet), G0822 (greenhouse sheet)
    accession_number    TEXT,                  -- '12-144B' (orchids only so far)
    accession_year      INTEGER,
    accession_division  TEXT,                  -- 'A', 'B', ... for divisions
    source_sheet        TEXT NOT NULL,
    source_row          INTEGER NOT NULL,      -- Excel row in the original sheet
    taxon_id            INTEGER NOT NULL REFERENCES taxa(taxon_id),
    name_type           TEXT NOT NULL,         -- species / infraspecific / nothospecies /
                                               -- hybrid_grex / hybrid_formula / hybrid_unnamed /
                                               -- genus_only / unclear
    name_note           TEXT,
    grex                TEXT,
    cultivar            TEXT,
    award               TEXT,
    hybrid_parentage    TEXT,
    authority           TEXT,
    common_name         TEXT,
    location_code       TEXT REFERENCES locations(location_code),
    location_detail     TEXT,
    location_uncertain  INTEGER NOT NULL DEFAULT 0,
    native_range_text   TEXT,                  -- origin as written in the spreadsheet
    origin_is_hybrid    INTEGER NOT NULL DEFAULT 0,
    acquisition_note    TEXT,
    needs_review        INTEGER NOT NULL DEFAULT 0,
    review_reasons      TEXT,
    raw_name            TEXT,
    raw_extra           TEXT,
    raw_location        TEXT,
    raw_origin          TEXT
);
CREATE INDEX idx_accessions_taxon ON accessions(taxon_id);
CREATE INDEX idx_accessions_location ON accessions(location_code);

CREATE TABLE care_events (
    event_id        INTEGER PRIMARY KEY,
    record_id       TEXT NOT NULL REFERENCES accessions(record_id),
    event_date      TEXT NOT NULL,             -- ISO date, YYYY-MM-DD
    event_type      TEXT NOT NULL CHECK (event_type IN
                      ('repot', 'divide', 'mount', 'bloom', 'move', 'treat', 'fertilize', 'note')),
    notes           TEXT,
    recorded_by     TEXT
);
CREATE INDEX idx_care_record ON care_events(record_id);

CREATE TABLE wgsrpd_regions (
    area_code_l3    TEXT PRIMARY KEY,          -- 'ECU', 'PER', 'BOR', ...
    area            TEXT NOT NULL,
    region_code_l2  TEXT,
    region          TEXT,
    continent_code_l1 TEXT,
    continent       TEXT
);

CREATE TABLE taxon_native_areas (
    taxon_id        INTEGER NOT NULL REFERENCES taxa(taxon_id),
    area_code_l3    TEXT NOT NULL REFERENCES wgsrpd_regions(area_code_l3),
    source          TEXT NOT NULL DEFAULT 'WCVP',
    PRIMARY KEY (taxon_id, area_code_l3)
);

CREATE TABLE redlist (
    species_name    TEXT PRIMARY KEY,          -- accepted binomial (matches taxa.accepted_species)
    queried_name    TEXT,                      -- name the Red List answered to (may be an older name)
    found           INTEGER NOT NULL,          -- 0 = never assessed (or not in the Red List)
    category        TEXT,                      -- LC / NT / VU / EN / CR / EW / EX / DD
    year_published  INTEGER,
    assessment_id   TEXT,
    retrieved_at    TEXT NOT NULL
);

-- One readable row per plant
CREATE VIEW collection AS
SELECT a.record_id, a.accession_number, a.accession_year, a.source_sheet,
       t.genus, t.species, t.infra_rank, t.infra_name, a.name_type,
       a.grex, a.cultivar, a.common_name,
       COALESCE(t.accepted_family, t.family_listed) AS family,
       t.accepted_name, t.wcvp_status, t.match_type,
       a.location_code, l.label AS location, a.location_detail,
       a.native_range_text, t.wcvp_native_range, t.climate,
       r.category AS redlist_category,
       a.needs_review, a.review_reasons
FROM accessions a
JOIN taxa t ON t.taxon_id = a.taxon_id
LEFT JOIN locations l ON l.location_code = a.location_code
LEFT JOIN redlist r ON r.species_name = t.accepted_species;

-- Plants whose species is threatened in the wild
CREATE VIEW threatened AS
SELECT * FROM collection
WHERE redlist_category IN ('CR', 'EN', 'VU')
ORDER BY CASE redlist_category WHEN 'CR' THEN 1 WHEN 'EN' THEN 2 ELSE 3 END, genus, species;
