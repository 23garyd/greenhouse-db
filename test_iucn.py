import os
import requests
from dotenv import load_dotenv

load_dotenv()
KEY = os.environ.get("IUCN_API_KEY")
if not KEY:
    raise SystemExit("No IUCN_API_KEY found. Check that .env is in this folder and spelled right.")

BASE = "https://api.iucnredlist.org/api/v4"
HEADERS = {"Authorization": KEY, "Accept": "application/json"}

def lookup(genus, species):
    r = requests.get(
        f"{BASE}/taxa/scientific_name",
        params={"genus_name": genus, "species_name": species},
        headers=HEADERS,
        timeout=30,
    )
    print(f"\n{genus} {species}: HTTP {r.status_code}")
    if r.status_code in (401, 403):
        print("  Key rejected. Recheck the key in .env, or whether it's activated yet.")
        return
    if r.status_code == 404:
        print("  Not assessed (or name not recognized by the Red List).")
        return
    if r.status_code != 200:
        print("  Unexpected response:", r.text[:300])
        return

    data = r.json()
    assessments = data.get("assessments", [])
    latest = [a for a in assessments if a.get("latest")] or assessments[-1:]
    if not latest:
        print("  200 but no assessments in response. Top-level keys:", list(data.keys()))
        return
    a = latest[0]
    print("  Category:", a.get("red_list_category_code"))
    print("  Year published:", a.get("year_published"))
    print("  Assessment ID:", a.get("assessment_id"))

lookup("Panthera", "leo")
lookup("Dracula", "vampira")
lookup("Paphiopedilum", "rothschildianum")
