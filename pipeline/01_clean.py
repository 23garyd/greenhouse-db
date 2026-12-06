"""
Step 1: Clean and merge the two collection spreadsheets.

Reads:   data/raw/*Orchid*.xlsx, data/raw/*Greenhouse*.xlsx
Writes:  data/interim/accessions_clean.csv   one row per plant record, both sheets
         data/review/needs_review.csv        records a person should check, with reasons

Nothing here guesses silently. When a value can't be parsed with confidence,
the raw text is kept and the record is flagged for review.
"""
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
INTERIM = ROOT / "data" / "interim"
REVIEW = ROOT / "data" / "review"

# ---------------------------------------------------------------------------
# Small text helpers
# ---------------------------------------------------------------------------

def clean_text(v):
    """Trim, collapse whitespace/newlines; return None for blanks."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    s = re.sub(r"\s+", " ", str(v)).strip()
    return s or None


OPEN_Q = "‘“'\""
CLOSE_Q = "’”'\""
# A cultivar epithet is quoted, starts after whitespace/start/"(", and its closing
# quote is followed by whitespace, end, an award, ")" or ",". The non-greedy body
# lets apostrophes inside a name survive (e.g. ‘Edna’s Flame’).
CULTIVAR_RE = re.compile(
    rf"(?:(?<=\s)|(?<=\()|^)[{OPEN_Q}](.+?)[{CLOSE_Q}](?=\s|$|\)|,|\(|[A-Z]{{2,4}}/)"
)
AWARD_RE = re.compile(r"\b([A-Z]{2,4})\s*/\s*(AOS|RHS|JOGA|AOC|CSA|WOC|HOS)\b")
RANK_RE = re.compile(r"\b(var\.?|v\.|subsp\.?|ssp\.?|f\.|forma)(?:\s+|$)", re.I)
RANK_NORMAL = {"var": "var.", "v": "var.", "subsp": "subsp.", "ssp": "subsp.", "f": "f.", "forma": "f."}
VARIEGATED_WORDS = {"variegata", "variegatum", "variegatus", "variegated", "varigated"}
# Horticultural colour forms, growth forms, clone numbers and ploidy that growers
# append to a species name. They are kept as a note, not treated as a botanical rank.
FORM_WORDS = {"alba", "album", "semi", "semi-alba", "coerulea", "caerulea", "aurea", "rubra",
              "concolor", "flamea", "flammea", "vinicolor", "sanguinea", "cristata", "cristate",
              "monstrose", "monstrosa", "mini", "(mini)", "dwarf", "compacta"}
FORM_TOKEN_RE = re.compile(r"^(#\d+|\d+n|\(.*\)\??)$", re.I)


def pull_cultivar_and_award(s):
    """Remove quoted cultivar names and AOS-style awards from s."""
    if not s:
        return s, None, None
    cultivars = [c.strip() for c in CULTIVAR_RE.findall(s)]
    s2 = CULTIVAR_RE.sub(" ", s)
    awards = ["/".join(a) for a in AWARD_RE.findall(s2)]
    s2 = AWARD_RE.sub(" ", s2)
    s2 = clean_text(s2)
    return s2, ("; ".join(cultivars) or None), ("; ".join(awards) or None)


def looks_like_parentage(s):
    """Hybrid parentage always has an 'x' between parents; '(Jacq.) Hodge' is an author."""
    return bool(s) and re.search(r"(^|\s)[xX×]\s|\s[xX×](\s|$)", s) is not None


SYN_RE = re.compile(r"\(?\s*syn\.?\s+([^)]+)\)?", re.I)


def parse_epithet(text, flags):
    """
    Parse a lowercase botanical name part such as
      'luteo-alba', 'reniforme var. sinense', 'x aurantifolia', 'ampullaria x ventricosa',
      'equestris alba', 'pentapterum #1', 'sumatrana (syn inscriptiosinensis)'
    Returns dict with species / infra_rank / infra_name / name_type / hybrid_parentage /
    cultivar / name_note.
    """
    out = dict(species=None, infra_rank=None, infra_name=None, name_type=None,
               hybrid_parentage=None, cultivar=None, name_note=None)
    t = clean_text(text)
    if not t:
        out["name_type"] = "genus_only"
        return out
    t = t.replace("- ", "-")  # 'rosa- sinensis' -> 'rosa-sinensis'
    notes = []
    syn = SYN_RE.search(t)
    if syn:
        notes.append(f"listed synonym: {syn.group(1).strip()}")
        t = clean_text(SYN_RE.sub(" ", t))
    if "?" in t or "mislabel" in t.lower():
        flags.append(f"identification marked uncertain ('{t}')")
        notes.append(f"uncertain ID as written: {t}")
        t = clean_text(re.sub(r"\?.*$", "", t)) or ""
    low = t.lower()

    if low.split()[0:1] in (["sp"], ["sp."], ["spp."], ["unknown"], ["species"]) or not low:
        out["name_type"] = "genus_only"
        out["name_note"] = "; ".join(notes) or None
        return out
    if re.fullmatch(r"[a-z]?\d+", low):  # 'u304' style codes
        out["name_type"] = "genus_only"
        flags.append(f"species field holds a code ('{t}'), not a name")
        return out
    if "/" in t:
        out["name_type"] = "unclear"
        flags.append(f"two possible species listed ('{t}')")
        return out
    if "hybrid" in low:
        out["name_type"] = "hybrid_unnamed"
        parent = low.replace("hybrid", "").strip()
        if parent and parent not in {"rhizomatous", "rhizatomous"}:
            out["hybrid_parentage"] = f"{parent} x ?"
        notes.append(f"recorded as '{t}'")
        out["name_note"] = "; ".join(notes)
        return out
    m = re.fullmatch(r"[x×]\s+([a-z-]+)", t)
    if m:  # nothospecies, e.g. Citrus x aurantifolia
        out.update(species=m.group(1), name_type="nothospecies")
        return out
    if looks_like_parentage(t):
        out["name_type"] = "hybrid_formula"
        out["hybrid_parentage"] = t
        return out

    parts = RANK_RE.split(t, maxsplit=1)
    if len(parts) == 3:  # species, rank, infra
        sp, rank, infra = parts
        out["species"] = sp.strip().lower()
        out["infra_rank"] = RANK_NORMAL[rank.lower().rstrip(".")]
        infra = clean_text(infra)
        if infra:
            if infra[0].isupper():
                flags.append(f"capitalized infraspecific name ('{infra}'): variety or cultivar?")
            out["infra_name"] = infra.split()[0].lower()
            out["name_type"] = "infraspecific"
        else:
            out["infra_rank"] = None
            out["name_type"] = "species"
            flags.append(f"rank given with no name ('{t}')")
    else:
        words = t.split()
        out["species"] = words[0].lower()
        out["name_type"] = "species"
        extra = words[1:]
        forms = [w for w in extra if w.lower() in FORM_WORDS or FORM_TOKEN_RE.match(w)]
        rest = [w for w in extra if w not in forms]
        if forms:
            notes.append("grower's form/clone: " + " ".join(forms))
        if len(rest) == 1 and rest[0].lower() in VARIEGATED_WORDS:
            out["cultivar"] = "Variegata"
        elif len(rest) == 1:
            out["infra_name"] = rest[0].lower()
            out["name_type"] = "infraspecific"
            flags.append(f"second epithet with no rank ('{t}'): variety, form or cultivar?")
        elif rest:
            flags.append(f"unparsed extra words in name ('{t}')")
            notes.append(f"unparsed: {' '.join(rest)}")

    # Apostrophes aren't allowed in botanical epithets (d’alessandroi -> dalessandroi)
    out["species"] = re.sub(r"[’'‘]", "", out["species"] or "") or None
    if out["species"] and not re.fullmatch(r"[a-z][a-z-]+", out["species"]):
        flags.append(f"species epithet looks malformed ('{out['species']}')")
    out["name_note"] = "; ".join(notes) or None
    return out


# ---------------------------------------------------------------------------
# Location
# ---------------------------------------------------------------------------

NAMED_PLACES = [
    (r"sherry", "OFFICE-SHERRY", "Sherry's office"),
    (r"\b(1st|first) floor", "FLOOR-1", "1st floor"),
    (r"\b(2nd|second) floor", "FLOOR-2", "2nd floor"),
    (r"\bentry", "ENTRY", "Entry"),
    (r"^w ?wall", "W-WALL", "West wall (?)"),
    (r"hall", "HALL", "Hallway"),
]


def parse_location(raw, flags):
    """Return (location_code, location_label, location_detail, uncertain)."""
    s = clean_text(raw)
    if not s:
        flags.append("no location recorded")
        return None, None, None, False
    uncertain = "?" in s
    if uncertain:
        flags.append(f"location marked uncertain ('{s}')")
    rooms = re.findall(r"(\d{3})\s*([A-Za-z]?)", s)
    if rooms:
        code = rooms[0][0]
        detail_bits = []
        if rooms[0][1]:
            detail_bits.append(f"{code}{rooms[0][1]}")
        for r, suf in rooms[1:]:
            detail_bits.append(f"also {r}{suf}")
        if re.search(r"hall", s, re.I):
            detail_bits.append("also hallway")
        if len(rooms) > 1:
            flags.append(f"more than one location listed ('{s}')")
        return code, f"Room {code}", ("; ".join(detail_bits) or None), uncertain
    for pat, code, label in NAMED_PLACES:
        if re.search(pat, s, re.I):
            return code, label, None, uncertain
    flags.append(f"unrecognized location ('{s}')")
    return "OTHER", s, None, uncertain


# ---------------------------------------------------------------------------
# Origin / provenance text
# ---------------------------------------------------------------------------

def parse_origin(raw, flags):
    """Return (native_range_text, origin_is_hybrid)."""
    s = clean_text(raw)
    if not s:
        return None, False
    low = s.lower()
    if low in {"hybrid", "bred by humans"}:
        return None, True
    is_hybrid = "hybrid" in low or "bred " in low
    if re.search(r"\d", s):
        flags.append(f"origin field contains numbers, may be acquisition info ('{s}')")
    if re.fullmatch(r"[A-Z][a-z]+\.?", s) and s.lower() in {"rolfe", "lindl", "rchb", "hook"}:
        flags.append(f"origin field holds an author name ('{s}')")
        return None, False
    return s, is_hybrid


# ---------------------------------------------------------------------------
# Sheet-specific parsing
# ---------------------------------------------------------------------------

ACC_RE = re.compile(r"^(\d{2})-(\d{3})([A-Za-z]?)$")


def parse_orchid_row(row):
    flags = []
    rec = dict(source_sheet="orchid", family_listed="Orchidaceae")

    acc = clean_text(row["Accession Number"])
    rec["raw_accession"] = acc
    if acc and ACC_RE.match(acc.replace(" ", "")):
        yy, num, div = ACC_RE.match(acc.replace(" ", "")).groups()
        rec["accession_number"] = f"{yy}-{num}{div.upper()}"
        rec["accession_year"] = 1900 + int(yy) if int(yy) >= 70 else 2000 + int(yy)
        rec["accession_division"] = div.upper() or None
    else:
        rec["accession_number"] = None
        flags.append("missing accession number" if not acc else f"unusual accession number ('{acc}')")

    rec["genus"] = clean_text(row["Genus"])
    raw_name = clean_text(row["Species or Hybrid Name"])
    raw_extra = clean_text(row["Authority or Hybrid Description"])
    rec["raw_name"], rec["raw_extra"] = raw_name, raw_extra

    name_part, cultivar, award = pull_cultivar_and_award(raw_name)
    rec.update(species=None, infra_rank=None, infra_name=None, grex=None,
               hybrid_parentage=None, authority=None, name_note=None)

    if not name_part:
        rec["name_type"] = "hybrid_formula" if looks_like_parentage(raw_extra) else "genus_only"
    elif looks_like_parentage(name_part):
        rec["name_type"] = "hybrid_formula"
        rec["hybrid_parentage"] = name_part
    elif name_part[0].isupper() and not name_part.lower().startswith("unknown"):
        rec["name_type"] = "hybrid_grex"
        rec["grex"] = name_part
    else:
        p = parse_epithet(name_part, flags)
        rec.update({k: v for k, v in p.items() if k != "cultivar" or v})
        cultivar = cultivar or p.get("cultivar")

    # Authority column: author citation, parentage, or a cultivar name
    if raw_extra:
        extra_part, c2, a2 = pull_cultivar_and_award(raw_extra)
        rank_m = re.match(r"^(var|v|subsp|ssp)(?:\.\s*|\s+)(.+)$", raw_extra, re.I)
        if SYN_RE.match(raw_extra):
            rec["name_note"] = "; ".join(x for x in [rec.get("name_note"),
                                 f"listed synonym: {SYN_RE.match(raw_extra).group(1).strip()}"] if x)
            extra_part = None
        elif rank_m and rec.get("species") and not rec.get("infra_name"):
            rec["infra_rank"] = RANK_NORMAL[rank_m.group(1).lower()]
            rec["infra_name"] = rank_m.group(2).split()[0].lower()
            rec["name_type"] = "infraspecific"
            if rank_m.group(2)[0].isupper():
                flags.append(f"capitalized infraspecific name ('{raw_extra}'): variety or cultivar?")
            extra_part = None
        if looks_like_parentage(raw_extra):
            rec["hybrid_parentage"] = rec["hybrid_parentage"] or raw_extra
        elif extra_part:
            rec["authority"] = extra_part
        if c2 and not looks_like_parentage(raw_extra):
            cultivar = "; ".join(x for x in [cultivar, c2] if x)
        if a2 and not looks_like_parentage(raw_extra):
            award = "; ".join(x for x in [award, a2] if x)

    rec["cultivar"], rec["award"] = cultivar, award
    rec["common_name"] = None

    code, label, detail, unc = parse_location(row["Location"], flags)
    rec.update(location_raw=clean_text(row["Location"]), location_code=code,
               location_label=label, location_detail=detail, location_uncertain=unc)

    rng, hyb = parse_origin(row["Country of Origin"], flags)
    rec.update(origin_raw=clean_text(row["Country of Origin"]), native_range_text=rng,
               origin_is_hybrid=hyb or rec["name_type"] in {"hybrid_grex", "hybrid_formula", "hybrid_unnamed"})
    rec["acquisition_note"] = None

    if rec["name_type"] == "genus_only":
        flags.append("no species or hybrid name")
    rec["review_reasons"] = flags
    return rec


def parse_greenhouse_row(row):
    flags = []
    rec = dict(source_sheet="greenhouse", accession_number=None, accession_year=None,
               accession_division=None, raw_accession=None, authority=None, award=None, grex=None)
    rec["family_listed"] = clean_text(row["Family"])
    rec["genus"] = clean_text(row["Genus"])
    raw_name = clean_text(row["Species"])
    raw_extra = clean_text(row["Cultivar/Hybrid"])
    rec["raw_name"], rec["raw_extra"] = raw_name, raw_extra

    p = parse_epithet(raw_name, flags)
    cultivar = p.pop("cultivar")
    rec.update(p)

    if raw_extra and raw_extra.lower() not in {"unknown"}:
        rank_m = re.match(r"^(var|v|subsp|ssp)(?:\.\s*|\s+)(.+)$", raw_extra, re.I)
        extra_noq, c2, _ = pull_cultivar_and_award(raw_extra)
        if rank_m and not rec["infra_name"]:
            rec["infra_rank"] = RANK_NORMAL[rank_m.group(1).lower()]
            rec["infra_name"] = rank_m.group(2).split()[0].lower()
            if rec["name_type"] == "species":
                rec["name_type"] = "infraspecific"
        elif re.search(r"\s[xX×]\s", raw_extra):
            rec["hybrid_parentage"] = rec["hybrid_parentage"] or raw_extra
            if rec["name_type"] == "genus_only":
                rec["name_type"] = "hybrid_formula"
        elif c2:
            cultivar = "; ".join(x for x in [cultivar, c2] if x)
            if extra_noq:
                flags.append(f"extra text next to cultivar ('{raw_extra}')")
        elif raw_extra.lower() in VARIEGATED_WORDS:
            cultivar = cultivar or "Variegata"
        else:
            cultivar = "; ".join(x for x in [cultivar, raw_extra.strip("‘’'\"“” ")] if x)
            flags.append(f"cultivar not in quotes ('{raw_extra}'): cultivar, clone name or variety?")
    rec["cultivar"] = cultivar
    rec["common_name"] = clean_text(row["Common Name"])

    code, label, detail, unc = parse_location(row["Location"], flags)
    rec.update(location_raw=clean_text(row["Location"]), location_code=code,
               location_label=label, location_detail=detail, location_uncertain=unc)

    prov = clean_text(row["Provenance"])
    rec["origin_raw"] = prov
    rec["acquisition_note"] = None
    rng, hyb = parse_origin(prov, flags)
    # Provenance sometimes records where the plant came from instead of its native range
    if prov and (re.search(r"\d", prov) or re.search(r"\bfrom [A-Z][a-z]+\.?$", prov)):
        rec["acquisition_note"], rng = prov, None
    rec["native_range_text"], rec["origin_is_hybrid"] = rng, hyb or rec["name_type"] in {"hybrid_formula", "hybrid_unnamed"}

    if rec["name_type"] == "genus_only" and not rec["hybrid_parentage"]:
        flags.append("no species name")
    if rec["name_type"] == "hybrid_unnamed" and not cultivar:
        flags.append(f"hybrid with no cultivar or parent names ('{raw_name}')")
    rec["review_reasons"] = flags
    return rec


# ---------------------------------------------------------------------------

COLUMNS = [
    "record_id", "source_sheet", "source_row", "accession_number", "accession_year",
    "accession_division", "family_listed", "genus", "species", "infra_rank", "infra_name",
    "name_type", "name_note", "grex", "cultivar", "award", "hybrid_parentage", "authority", "common_name",
    "location_code", "location_label", "location_detail", "location_uncertain",
    "native_range_text", "origin_is_hybrid", "acquisition_note",
    "raw_accession", "raw_name", "raw_extra", "location_raw", "origin_raw",
    "needs_review", "review_reasons",
]


def find_sheet(pattern):
    hits = sorted(RAW.glob(pattern))
    if not hits:
        raise SystemExit(f"Couldn't find {pattern} in {RAW}. Copy the spreadsheets there first.")
    return hits[0]


def load(path):
    df = pd.read_excel(path, dtype=str)
    df["source_row"] = df.index + 2  # Excel row number (row 1 is the header)
    return df.dropna(how="all", subset=[c for c in df.columns if c != "source_row"])


def main():
    INTERIM.mkdir(parents=True, exist_ok=True)
    REVIEW.mkdir(parents=True, exist_ok=True)

    orchids = load(find_sheet("*Orchid*.xlsx"))
    general = load(find_sheet("*Greenhouse*.xlsx"))

    records = []
    for _, row in orchids.iterrows():
        r = parse_orchid_row(row)
        r["source_row"] = row["source_row"]
        records.append(r)
    for _, row in general.iterrows():
        r = parse_greenhouse_row(row)
        r["source_row"] = row["source_row"]
        records.append(r)

    df = pd.DataFrame(records)

    # Duplicate accession numbers
    dup = df["accession_number"].notna() & df.duplicated("accession_number", keep=False)
    for i in df.index[dup]:
        df.at[i, "review_reasons"] = df.at[i, "review_reasons"] + [
            f"accession number {df.at[i, 'accession_number']} used more than once"]

    df.insert(0, "record_id", [f"{'O' if s == 'orchid' else 'G'}{i:04d}"
                               for i, s in enumerate(df["source_sheet"], start=1)])
    df["needs_review"] = df["review_reasons"].map(bool)
    df["review_reasons"] = df["review_reasons"].map(lambda xs: " | ".join(xs) or None)
    df = df[COLUMNS]
    df.to_csv(INTERIM / "accessions_clean.csv", index=False)

    rev = df[df["needs_review"]].copy()
    rev["sheet"] = rev["source_sheet"].map({"orchid": "Orchid_DB", "greenhouse": "Greenhouse_DB"})
    rev[["record_id", "sheet", "source_row", "accession_number", "genus", "raw_name", "raw_extra",
         "location_raw", "origin_raw", "review_reasons"]].rename(
        columns={"source_row": "excel_row"}).to_csv(REVIEW / "needs_review.csv", index=False)

    print(f"Orchid records:     {len(orchids)}")
    print(f"Greenhouse records: {len(general)}")
    print(f"Total:              {len(df)}")
    print("\nName types:")
    print(df["name_type"].value_counts().to_string())
    print("\nLocations:")
    print(df["location_code"].value_counts(dropna=False).to_string())
    print(f"\nRecords flagged for review: {df['needs_review'].sum()} -> {REVIEW / 'needs_review.csv'}")


if __name__ == "__main__":
    main()
