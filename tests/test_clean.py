"""Step 1: turning messy spreadsheet text into consistent fields."""
import pytest

from conftest import load_step

clean = load_step("01_clean.py")


@pytest.mark.parametrize("raw, code, uncertain", [
    ("101", "101", False),
    ("Rm 101", "101", False),
    ("101S", "101", False),
    ("101 S", "101", False),
    ("102?", "102", True),
    ("Hallway", "HALL", False),
    ("1st floor", "FLOOR-1", False),
])
def test_location_variants_become_one_code(raw, code, uncertain):
    flags = []
    got_code, _, _, got_unc = clean.parse_location(raw, flags)
    assert got_code == code
    assert got_unc == uncertain


def test_unknown_location_is_kept_and_flagged():
    flags = []
    code, label, _, _ = clean.parse_location("desk by sink", flags)
    assert code == "OTHER" and label == "desk by sink"
    assert any("unrecognized location" in f for f in flags)


def test_two_rooms_flagged():
    flags = []
    code, _, detail, _ = clean.parse_location("103 / 104", flags)
    assert code == "103" and "also 104" in detail
    assert any("more than one location" in f for f in flags)


@pytest.mark.parametrize("text, name_type, species, infra", [
    ("vampira", "species", "vampira", None),
    ("equestris var. alba", "infraspecific", "equestris", "alba"),
    ("x aurantifolia", "nothospecies", "aurantifolia", None),
    ("ampullaria x ventricosa", "hybrid_formula", None, None),
    ("sp.", "genus_only", None, None),
    ("rosa- sinensis", "species", "rosa-sinensis", None),
])
def test_name_parsing(text, name_type, species, infra):
    p = clean.parse_epithet(text, [])
    assert p["name_type"] == name_type
    assert p["species"] == species
    assert p["infra_name"] == infra


def test_uncertain_id_is_flagged_not_dropped():
    flags = []
    p = clean.parse_epithet("vampira?", flags)
    assert p["species"] == "vampira"
    assert any("uncertain" in f for f in flags)


def test_cultivar_and_award_are_pulled_out():
    rest, cultivar, award = clean.pull_cultivar_and_award("Sogo Yukidian 'V3' AM/AOS")
    assert rest == "Sogo Yukidian"
    assert cultivar == "V3"
    assert award == "AM/AOS"


def test_author_name_is_not_read_as_parentage():
    assert not clean.looks_like_parentage("(Jacq.) Hodge")
    assert clean.looks_like_parentage("Copper Angel x veitchiana")
