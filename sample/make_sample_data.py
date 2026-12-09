"""
Writes two synthetic spreadsheets in the same layout as the real collection sheets,
so anyone can run the pipeline without the (private) collection data.

    python sample/make_sample_data.py
    GREENHOUSE_DATA=sample bash run_all.sh

Every row is invented. The species are common, widely grown plants; the rooms,
accession numbers and donors are made up. The mess is deliberate: each kind of
problem the pipeline handles in the real data appears at least once (noted in
the comment beside it).
"""
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent / "data" / "raw"

ORCHID_COLS = ["Accession Number", "Genus", "Species or Hybrid Name",
               "Authority or Hybrid Description", "Location", "Country of Origin"]
ORCHIDS = [
    ("12-101", "Dracula", "vampira", "(Luer) Luer", "101", "Ecuador"),
    ("12-102", "Dracula", "chimaera", "(Rchb.f.) Luer", "Rm 101", "Colombia"),
    ("12-103", "Dracula", "simia", "(Luer) Luer", "101S", "Ecuador, Peru"),
    ("12-104A", "Dracula", "bella", "(Rchb.f.) Luer", "101 S", "Colombia"),
    ("12-104B", "Dracula", "bella", "(Rchb.f.) Luer", "101 N", "Colombia"),           # division of one plant
    ("13-110", "Dracula", "vampira?", "", "101", "Ecuador"),                          # uncertain ID
    ("13-111", "Dracula", "sp.", "", "101", "Andes"),                                 # genus only
    ("13-112", "Masdevallia", "veitchianna", "Rchb.f.", "101", "Peru"),               # typo (veitchiana)
    ("13-113", "Masdevallia", "coccinea", "Linden ex Lindl.", "102", "Colombia"),
    ("13-114", "Masdevallia", "", "Copper Angel x veitchiana", "102", "Hybrid"),      # parentage in wrong column
    ("14-120", "Paphiopedilum", "rothschildanum", "(Rchb.f.) Stein", "102 N", "Borneo"),  # typo
    ("14-121", "Paphiopedilum", "Maudiae", "", "102", "Hybrid"),                     # grex
    ("14-122", "Paphiopedilum", "fairrieanum", "(Lindl.) Stein", "102?", "India, Bhutan"),  # uncertain location
    ("14-123", "Paphiopedilum", "insigne", "(Wall. ex Lindl.) Pfitzer", "102", "India"),
    ("14-124", "Paphiopedilum", "callosum", "(Rchb.f.) Stein", "102", "Thailand"),
    ("15-130", "Phalaenopsis", "amablis", "(L.) Blume", "103", "Indonesia"),         # typo (amabilis)
    ("15-131", "Phalaenopsis", "equestris", "var. alba", "103", "Philippines"),       # variety in authority column
    ("15-132", "Phalaenopsis", "Sogo Yukidian 'V3' AM/AOS", "", "103", "bred by humans"),  # grex, cultivar, award
    ("15-133", "Phalaenopsis", "schilleriana", "Rchb.f.", "103 / hall", "Philippines"),   # two locations
    ("15-133", "Phalaenopsis", "stuartiana", "Rchb.f.", "103", "Philippines"),       # duplicate accession number
    ("16-140", "Oncidium", "flexuosum", "Sims", "103", "Brazil"),                    # outdated (now Gomesa)
    ("16-141", "Encyclia", "cochleata", "(L.) Lemée", "Hallway", "Central America"),  # outdated (now Prosthechea)
    ("16-142", "Sophronitis", "coccinea", "(Lindl.) Rchb.f.", "103", "Brazil"),      # outdated (now Cattleya)
    ("16-143", "Neofinetia", "falcata", "(Thunb.) Hu", "103", "Japan"),              # outdated (now Vanda)
    ("16-144", "Ascocentrum", "ampullaceum", "(Roxb.) Schltr.", "103", "Himalaya"),  # outdated (now Vanda)
    ("17-150", "Cattleya", "walkeriana", "Gardner", "104", "Brazil"),
    ("17-151", "Cattleya", "Mini Purple", "", "104", "Hybrid"),
    ("17-152", "Cattleya", "intermedia", "Graham", "104", "Rolfe"),                  # author in origin column
    ("17-153", "Dendrobium", "kingianum", "Bidwill ex Lindl.", "104", "Australia"),
    ("17-154", "Dendrobium", "nobile", "Lindl.", "104", "Himalaya to China"),
    ("17-155", "Dendrobium", "cuthbertsonii", "F.Muell.", "1st floor", "New Guinea"),
    ("18-160", "Bulbophyllum", "medusae", "(Lindl.) Rchb.f.", "104", "Malaysia"),
    ("18-161", "Bulbophyllum", "lobbii", "Lindl.", "104", "Southeast Asia"),
    ("18-162", "Pleurothallis", "restrepioides", "Lindl.", "101", "Ecuador"),
    ("18-163", "Restrepia", "guttulata", "Lindl.", "101", "Venezuela to Ecuador"),
    ("18-164", "Lepanthes", "telipogoniflora", "Luer & R.Escobar", "101", "Colombia"),
    ("19-170", "Vanda", "falcata", "(syn Neofinetia falcata)", "103", "Japan, Korea"),  # synonym noted
    ("19-171", "Vanda", "coerulea", "Griff. ex Lindl.", "west wall", "Assam"),
    ("19-172", "Laelia", "anceps", "Lindl.", "104", "Mexico"),
    ("19-173", "Brassavola", "nodosa", "(L.) Lindl.", "104", "Mexico to Peru"),
    ("20-180", "Psychopsis", "papilio", "(Lindl.) H.G.Jones", "104", "Trinidad, Venezuela"),
    ("20-181", "Stanhopea", "tigrina", "Bateman ex Lindl.", "Rm 104", "Mexico"),
    ("20-182", "Zygopetalum", "maculatum", "(Kunth) Garay", "", "Brazil"),           # no location
    ("20-183", "Ludisia", "discolor", "(Ker Gawl.) A.Rich.", "104", "Southeast Asia"),
    ("21-190", "Angraecum", "sesquipedale", "Thouars", "104", "Madagascar"),
    ("21-191", "Aerangis", "citrata", "(Thouars) Schltr.", "104", "Madagascar"),
    ("21-192", "Miltoniopsis", "", "", "102", ""),                                    # genus only, nothing else
    ("21-193", "Coelogyne", "cristata", "Lindl.", "102", "Himalaya"),
    ("", "Pleione", "formosana", "Hayata", "102", "Taiwan"),                          # missing accession
    ("22-201", "Prosthechea", "cochleata", "(L.) W.E.Higgins", "104", "Florida to Venezuela"),
]

GENERAL_COLS = ["Family", "Genus", "Species", "Cultivar/Hybrid", "Common Name", "Location", "Provenance"]
GENERAL = [
    ("Araceae", "Amorphophallus", "titanum", "", "titan arum", "105", "Sumatra"),
    ("Araceae", "Amorphophallus", "konjac", "", "konjac", "105", "China"),
    ("Araceae", "Monstera", "deliciosa", "'Thai Constellation'", "Swiss cheese plant", "105", "Mexico to Panama"),
    ("Araceae", "Monstera", "deliciosa", "variegata", "Swiss cheese plant", "105", "Mexico"),
    ("Araceae", "Scindapsus", "aureus", "", "pothos", "105", "Donated 2019 by J. Smith"),  # outdated (Epipremnum); acquisition note
    ("Araceae", "Anthurium", "warocqueanum", "", "queen anthurium", "105N", "Colombia"),
    ("Araceae", "Philodendron", "hybrid", "", "philodendron", "105", "Hybrid"),          # unnamed hybrid
    ("Asparagaceae", "Sansevieria", "trifasciata", "Laurentii", "snake plant", "106", "West Africa"),  # outdated + unquoted cultivar
    ("Asparagaceae", "Sanseveria", "cylindrica", "", "spear sansevieria", "106", "Angola"),  # genus typo
    ("Asparagaceae", "Agave", "victoriae-reginae", "", "queen victoria agave", "106", "Mexico"),
    ("Asphodelaceae", "Aloe", "vera", "", "aloe", "106", "Arabia"),
    ("Asphodelaceae", "Haworthia", "attenuata", "", "zebra plant", "106", "South Africa"),
    ("Cactaceae", "Zygocactus", "truncatus", "", "christmas cactus", "106", "Brazil"),     # outdated (Schlumbergera)
    ("Cactaceae", "Echinocactus", "grusonii", "", "golden barrel", "106 S", "Mexico"),
    ("Cactaceae", "Mammillaria", "elongata", "cristata", "ladyfinger cactus", "106", "Mexico"),
    ("Cactaceae", "Opuntia", "sp.", "", "prickly pear", "106", "Americas"),               # genus only
    ("Commelinaceae", "Rhoeo", "spathacea", "", "oyster plant", "107", "Mexico"),           # outdated (Tradescantia)
    ("Commelinaceae", "Zebrina", "pendula", "", "wandering dude", "107", "Mexico"),         # outdated (Tradescantia)
    ("Euphorbiaceae", "Euphorbia", "milii", "", "crown of thorns", "107", "Madagascar"),
    ("Euphorbiaceae", "Euphorbia", "obesa", "", "baseball plant", "107", "South Africa"),
    ("Moraceae", "Ficus", "elastica", "", "rubber plant", "2nd floor", "India to Malaysia"),
    ("Moraceae", "Ficus", "lyrata", "", "fiddle-leaf fig", "Entry", "West Africa"),
    ("Musaceae", "Musa", "acuminata", "'Dwarf Cavendish'", "banana", "107", "Southeast Asia"),
    ("Nepenthaceae", "Nepenthes", "ampullaria", "", "pitcher plant", "108", "Borneo"),
    ("Nepenthaceae", "Nepenthes", "ventricosa", "", "pitcher plant", "108", "Philippines"),
    ("Nepenthaceae", "Nepenthes", "", "ampullaria x ventricosa", "pitcher plant", "108", "Hybrid"),  # parentage only
    ("Nepenthaceae", "Nepenthes", "rajah", "", "giant pitcher plant", "108?", "Borneo"),
    ("Droseraceae", "Dionaea", "muscipula", "", "venus flytrap", "108", "North and South Carolina"),
    ("Droseraceae", "Drosera", "capensis", "", "cape sundew", "108", "South Africa"),
    ("Sarraceniaceae", "Sarracenia", "purpurea", "", "purple pitcher plant", "108", "Eastern North America"),
    ("Bromeliaceae", "Tillandsia", "usneoides", "", "spanish moss", "Hallway", "Southeastern US to Argentina"),
    ("Bromeliaceae", "Tillandsia", "xerographica", "", "air plant", "109", "Mexico, Guatemala"),
    ("Bromeliaceae", "Guzmania", "lingulata", "", "scarlet star", "109", "Central America"),
    ("Bromeliaceae", "Ananas", "comosus", "", "pineapple", "109", "bred by humans"),
    ("Piperaceae", "Peperomia", "argyreia", "", "watermelon peperomia", "109", "Brazil"),
    ("Piperaceae", "Piper", "nigrum", "", "black pepper", "109", "India"),
    ("Rubiaceae", "Coffea", "arabica", "", "coffee", "109", "Ethiopia"),
    ("Malvaceae", "Theobroma", "cacao", "", "cacao", "109", "Amazon"),
    ("Malvaceae", "Hibiscus", "rosa- sinensis", "'Painted Lady'", "hibiscus", "109", "from Logee's"),  # stray space; acquisition
    ("Rutaceae", "Citrus", "x aurantifolia", "", "key lime", "109", "Southeast Asia"),      # nothospecies
    ("Gesneriaceae", "Streptocarpus", "ionanthus", "", "african violet", "110", "Tanzania"),
    ("Gesneriaceae", "Saintpaulia", "ionantha", "", "african violet", "110", "Tanzania"),   # outdated (Streptocarpus)
    ("Begoniaceae", "Begonia", "rex", "", "painted-leaf begonia", "110", "Assam"),
    ("Begoniaceae", "Begonia", "maculata", "'Wightii'", "polka dot begonia", "110", "Brazil"),
    ("Cycadaceae", "Cycas", "revoluta", "", "sago palm", "110", "Japan"),
    ("Zamiaceae", "Encephalartos", "horridus", "", "eastern cape blue cycad", "110", "South Africa"),
    ("Welwitschiaceae", "Welwitschia", "mirabilis", "", "welwitschia", "110", "Namibia, Angola"),
    ("Polypodiaceae", "Platycerium", "bifurcatum", "", "staghorn fern", "110", "Australia"),
    ("Marchantiaceae", "Marchantia", "polymorpha", "", "liverwort", "110", "Cosmopolitan"),  # not a vascular plant
    ("Cladophoraceae", "Aegagropila", "linnaei", "", "marimo", "desk by sink", "Japan"),   # alga; odd location
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(ORCHIDS, columns=ORCHID_COLS).to_excel(OUT / "Sample Orchid DB.xlsx", index=False)
    pd.DataFrame(GENERAL, columns=GENERAL_COLS).to_excel(OUT / "Sample Greenhouse DB.xlsx", index=False)
    print(f"Wrote {len(ORCHIDS)} orchid rows and {len(GENERAL)} general rows to {OUT}")


if __name__ == "__main__":
    main()
