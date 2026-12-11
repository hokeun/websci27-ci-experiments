# Two RELEASE-2026 packages from the authenticated NEON Data Portal

The author retrieved both requested site-month packages through the authenticated NEON Data Portal. Each download contains the observations for one site and month. In the original four paired cases, neither the published tutorial and its links nor those materials with an added calculation record recovered any identified original build input within ten minutes per case. Both conditions used the NEON file-list endpoint without a token and received HTTP 403 for both NEON cases. Gupta's R download instructions specify an account and token. [Timed runs](../../v1-baseline/paired-runs/paired.csv) · [File-list documentation](https://data.neonscience.org/data-api/endpoints/data/) · [Gupta's tutorial](https://www.neonscience.org/resources/learning-hub/tutorials/bird-occupancy-modelling)

| Portal filename | RELEASE-2026 product, site, month and package | SHA-256 of the downloaded ZIP |
| --- | --- | --- |
| `NEON_spectra-field.zip` | DP1.30012.001, RMNP, July 2020, expanded | `79de3a9d720a2cf5daf9f309c51689ffaea73069700dfc1513ec25b47b47454e` |
| `NEON_count-landbird.zip` | DP1.10003.001, BARR, July 2017, expanded | `cb0b83faab744e1540a8e83b84a5bbd71d69b35438b3f03afa473cc58a25912c` |

## Field spectra at Rocky Mountain National Park

Python and base R independently joined the spectral index to the sample metadata by `spectralSampleID`, verified sample identity in the measurement files and selected `top of foliage (sunward) on black reference` at 350 nm. From 268,875 rows, one row per sample qualified. The 25 sample assignments reproduced every displayed count, PICOL 5, PIPOS 5, POTR5 5, PIEN 3, PIFL2 3, PSME 3 and ABLAL 1. All 33 provider MD5 checks passed. We also compared both portal exports directly. Every product filename and its file content matched, although the earlier ZIP had SHA-256 `fc60582d9d7b827388c64ff98e9aae1b8b341fe7b260016fe2979862e06960f2`. [Hass's tutorial](https://www.neonscience.org/resources/learning-hub/tutorials/explore-field-spectra) · [Field spectra release](https://data.neonscience.org/data-products/DP1.30012.001/RELEASE-2026) · [Download receipt](rmnp-receipt.json) · [Common product file digests](rmnp-product-sha256.csv) · [Sample assignments and original comparison](../../v2-source-checks/rmnp-portal/README.md)

## A bird survey year at BARR

Gupta's code builds a survey key from plot, point, the first four-digit year in `eventID`, and survey round (`boutNumber`). It selects surveys with `samplingImpractical == "OK"` from 2017 onward, then joins count records with `taxonRank == "species"` on that key. It filters `scientificName` to `Melanerpes carolinus` (red-bellied woodpecker). Each surveyed site-year receives a one when the species was detected and a zero otherwise. A year without a valid survey stays missing. The saved tutorial record identifies the original capture and source lines for the download, joins, species filter, missing values and printed table. [Gupta's tutorial](https://www.neonscience.org/resources/learning-hub/tutorials/bird-occupancy-modelling) · [Source locations and site list](tutorial-source.json) · [Published BARR row and year headings](barr-display.txt)

All nine product files passed their provider MD5 checks. All 72 point surveys qualified. Of 553 count records, 426 joined at species rank and none identified the target species. The release catalog lists only July at BARR in 2017. Together these observations reproduce the displayed 2017 zero. The offline check uses all rows and only the columns needed for the comparison. With the original ZIP it also checks these columns against the provider's two tables in row order. [Point surveys](brd_perpoint.csv) · [Count records](brd_countdata.csv) · [Download receipt](barr-receipt.json) · [Landbird release](https://data.neonscience.org/data-products/DP1.10003.001/RELEASE-2026)

The BARR zero verifies one input to the occupancy model. Gupta downloaded the Basic package for 47 sites and displayed 2017–2024. The catalog lists 450 site-months for those sites and years before filtering. The supplied expanded landbird ZIP covers one site-month. The occupancy estimate of 0.4681362 and conditional detection estimate of 0.8604286 are values printed by Gupta. Re-estimation would require the multi-site detection histories. [Public release catalog](https://data.neonscience.org/api/v0/releases/RELEASE-2026/products/DP1.10003.001) · [Catalog used for these counts](landbird_release_inventory.json)

## Reproduce the comparisons

From the artifact root after standard setup, run the default check offline. It runs the BARR calculation independently in Python and base R, compares the result with the published cell and verifies the saved RMNP sample assignments and seven counts. The numeric input for Figure 2 is written to `build/reviewer/neon-portal.json`.

```sh
make reproduce
```

To repeat both calculations on the provider files, put the two unopened expanded ZIPs in one directory with the filenames shown above. Obtain the indicated site, month and package type from each release page. The reviewer archive includes the selected RMNP rows, counts and digests, the BARR table columns and the release inventory. The full replay reads the external ZIPs locally, compares the source rows and all 33 common RMNP file digests, and writes `build/neon-portal/verified.json`.

```sh
make replay-neon DATA_DIR="/path/to/downloads"
```

The individual commands also run from the artifact root.

```sh
make replay-rmnp RMNP_ZIP="/path/to/downloads/NEON_spectra-field.zip"
python3 experiments/v3-portal-replay/neon-portal/verify_barr_2017.py "/path/to/downloads/NEON_count-landbird.zip"
```
