# How exposed are Dracula orchids to mid-century warming?

*Dracula* is a genus of about 150 orchids from the cloud forests of Central America and the northern Andes. They grow cool and wet, and growers know they decline in heat. This analysis asks how much of the climate where each species is known to grow will be outside today's conditions by 2041–2070.

The greenhouse collection holds several *Dracula* species, which is what prompted the question. The analysis itself uses only public data and covers the whole genus, so it does not reveal what the collection holds.

## Findings

![Map of warming at Dracula localities](figures/map_warming.png)

- **Known localities warm by 1.4 °C (low emissions) to 2.8 °C (very high emissions)** in the warmest month by 2041–2070, median of 5 climate models.
- **Heat limit.** Today only 5% of known *Dracula* sites have a warmest-month maximum above 26.7 °C. By mid-century, 9% of sites pass that line under SSP1-2.6 (8–15% across models) and 18% under SSP5-8.5 (13–23%).
- **Species with enough data.** Of the 12 species with at least 5 usable localities, *D. houtteana*, *D. lotax* and *D. pusilla* have most of their known sites move outside their own current temperature range under SSP5-8.5.

![Share of each species' localities outside its current temperature range](figures/species_envelope.png)

- **The biggest finding is the data gap.** Kew's WCVP recognizes 151 species. GBIF has georeferenced wild records for 101 of them (716 records), but only 215 localities for 61 species survive cleaning, and only 12 species have 5 or more. For most of the genus, the occurrence data cannot support a species-level climate assessment.

![Clean localities per species](figures/data_gap.png)

## Method

| Step | Script | What it does |
|---|---|---|
| 1 | `01_get_occurrences.py` | Downloads wild *Dracula* records from the GBIF API. Cultivated plants (botanic garden records) are excluded. |
| 2 | `02_clean_occurrences.py` | Cleans and thins the records (see below). |
| 3 | `03_get_climate.py` | Reads CHELSA v2.1 climate (~1 km grid) at every locality, for 1981–2010 and for 2041–2070 under 5 CMIP6 models × 2 scenarios. Files are read remotely over HTTP, fetching only the rows needed. |
| 4 | `04_exposure.py` | Computes exposure per species and makes the figures. |

Run it all with `bash run_climate.sh` from the project folder (about 15 minutes). `--species-file names.txt` limits it to a list of species.

**Cleaning** (counts in [`results/cleaning_log.csv`](results/cleaning_log.csv)):

1. Drop records identified only to genus.
2. Drop records with coordinate uncertainty over 5 km. iNaturalist blurs threatened species by about 31 km on purpose. In the Andes that can move a point from cloud forest to páramo or lowland, so its climate value would be meaningless. This one filter removes 312 of the 716 records.
3. Drop records with no stated uncertainty and fewer than 2 decimal places (coarser than ~1 km).
4. Spatial join against the TDWG botanical-country map: keep a record only if Kew's WCVP lists the species as native in the region where the point falls.
5. Keep one record per species per climate-grid cell, so heavily collected sites don't count many times.

**Exposure measures:**

- *Genus heat limit*: the 95th percentile of today's warmest-month maximum (CHELSA bio5) across all clean localities. It works for every species, including those with a single record.
- *Own temperature envelope*: for species with at least 5 localities, the min–max of annual mean temperature (bio1) and warmest-month maximum (bio5) across the species' own sites. Exposure is the share of its sites whose future temperature falls outside that range.
- Every number is computed for each model separately. Results report the median and the range across the 5 models.

**Why precipitation is not in the envelope.** The first version included annual precipitation (bio12). Results then went the wrong way for some species, with more exposure under low emissions than high. The cause was that the 5 models disagree on whether these sites get wetter or drier, and a rainfall range built from 5 points is narrow enough that any change pushes points outside. Precipitation change is reported separately in `results/species_exposure.csv`, with the number of models projecting wetter conditions.

## Limits

- This is a climate-exposure screen, not a species distribution model. Known localities are a small, biased sample of where each species can grow.
- A 1 km cell averages over steep terrain. Many *Dracula* grow in microsites (shaded ravines, stream banks) cooler than the cell average.
- Collection effort is uneven. Colombia and Ecuador hold 83% of the clean records.
- The GBIF search API is not a citable snapshot. A publication would use a GBIF download with a DOI.

## Outputs

- `results/species_exposure.csv`: every species with at least one clean locality, both scenarios
- `results/envelope_exposure.csv`: the 12 species with at least 5 localities
- `results/genus_summary.csv`: headline numbers
- `figures/`: the three charts above

## Data sources

- GBIF.org occurrence data, accessed December 2026 through the GBIF API. Records are CC0 or CC BY; see each record's dataset.
- Karger DN et al. (2017). Climatologies at high resolution for the earth's land surface areas. *Scientific Data* 4, 170122. CHELSA v2.1, https://chelsa-climate.org
- Govaerts R (ed.). WCVP: World Checklist of Vascular Plants. Royal Botanic Gardens, Kew. https://doi.org/10.34885/egs6-cp24
- Brummitt RK (2001). World Geographical Scheme for Recording Plant Distributions, 2nd ed. TDWG.
