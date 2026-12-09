"""Step 3: matching names to Kew's World Checklist (WCVP).

Uses a tiny hand-made excerpt of WCVP, so the tests run in a second without
the 440 MB download. The rows mirror real WCVP entries.
"""
import pandas as pd
import pytest

from conftest import load_step

match = load_step("03_match_wcvp.py")

COLS = ["plant_name_id", "taxon_rank", "taxon_status", "family", "genus", "species_hybrid", "species",
        "infraspecific_rank", "infraspecies", "taxon_name", "taxon_authors", "accepted_plant_name_id"]
ROWS = [
    ("g1", "Genus", "Accepted", "Orchidaceae", "Paphiopedilum", "", "", "", "", "Paphiopedilum", "Pfitzer", "g1"),
    ("1", "Species", "Accepted", "Orchidaceae", "Paphiopedilum", "", "rothschildianum", "", "",
     "Paphiopedilum rothschildianum", "(Rchb.f.) Stein", "1"),
    ("g2", "Genus", "Accepted", "Orchidaceae", "Vanda", "", "", "", "", "Vanda", "Jones ex R.Br.", "g2"),
    ("2", "Species", "Accepted", "Orchidaceae", "Vanda", "", "falcata", "", "", "Vanda falcata", "(Thunb.) Beer", "2"),
    ("g3", "Genus", "Synonym", "Orchidaceae", "Neofinetia", "", "", "", "", "Neofinetia", "Hu", "g2"),
    ("3", "Species", "Synonym", "Orchidaceae", "Neofinetia", "", "falcata", "", "", "Neofinetia falcata", "(Thunb.) Hu", "2"),
    ("g4", "Genus", "Accepted", "Asparagaceae", "Dracaena", "", "", "", "", "Dracaena", "Vand. ex L.", "g4"),
    ("g5", "Genus", "Synonym", "Asparagaceae", "Sansevieria", "", "", "", "", "Sansevieria", "Thunb.", "g4"),
    ("4", "Species", "Synonym", "Asparagaceae", "Sansevieria", "", "cylindrica", "", "", "Sansevieria cylindrica",
     "Bojer ex Hook.", "5"),
    ("5", "Species", "Accepted", "Asparagaceae", "Dracaena", "", "angolensis", "", "", "Dracaena angolensis",
     "Welw. ex Carrière", "5"),
    ("g6", "Genus", "Accepted", "Araceae", "Philodendron", "", "", "", "", "Philodendron", "Schott", "g6"),
]


@pytest.fixture(scope="module")
def matcher():
    w = pd.DataFrame(ROWS, columns=COLS)
    w["key"] = w["taxon_name"].map(match.norm)
    return match.Matcher(w)


def test_exact_match(matcher):
    row = matcher.best(match.norm("Vanda falcata"), "Orchidaceae")
    assert row.plant_name_id == "2" and row.taxon_status == "Accepted"


def test_outdated_name_points_to_current_name(matcher):
    row = matcher.best(match.norm("Neofinetia falcata"), "Orchidaceae")
    assert row.taxon_status == "Synonym"
    _, accepted = matcher.accepted(row)
    assert accepted.taxon_name == "Vanda falcata"


def test_misspelled_species_gets_closest_real_name(matcher):
    row, score = matcher.fuzzy("Paphiopedilum", "rothschildanum", "Orchidaceae")
    assert row.taxon_name == "Paphiopedilum rothschildianum"
    assert score >= match.FUZZY_CUTOFF


def test_misspelled_genus_in_same_family_is_corrected(matcher):
    row, _ = matcher.fuzzy("Sanseveria", "cylindrica", "Asparagaceae")
    assert row.taxon_name == "Sansevieria cylindrica"
    _, accepted = matcher.accepted(row)
    assert accepted.taxon_name == "Dracaena angolensis"


def test_misspelled_genus_in_other_family_is_rejected(matcher):
    # Similar spelling, but the spreadsheet says a different family: don't guess.
    row, _ = matcher.fuzzy("Sanseveria", "cylindrica", "Marchantiaceae")
    assert row is None


def test_no_close_name_means_no_match(matcher):
    row, score = matcher.fuzzy("Paphiopedilum", "xyzzyqq", "Orchidaceae")
    assert row is None and score == 0


def test_listed_synonym_abbreviations_expand():
    assert match.expand_abbrev_synonym("Neofinetia falcata", "Vanda") == "Neofinetia falcata"
    assert match.expand_abbrev_synonym("V. suavis", "Vanda") == "Vanda suavis"
    assert match.expand_abbrev_synonym("pardalina", "Vanda") == "Vanda pardalina"
