# Rocky Mountain National Park field spectra

After the timed site-month request returned HTTP 403, we separately obtained NEON's expanded July 2020 package for Rocky Mountain National Park (RMNP, domain D10). All seven counts displayed by Bridget Hass were recoverable from the 25 samples. The exact input to the HTML build remains unidentified. Field spectra was already one of five page agreements among nine tutorials. Both original timed arms remain at 0/4 historical results. [Field spectral data, DP1.30012.001, RELEASE-2026](https://doi.org/10.48443/W373-V325) · [Hass tutorial](https://www.neonscience.org/resources/learning-hub/tutorials/explore-field-spectra)

## Evidence and selection

The timed RMNP site-month URL specified the release and omitted the package parameter. Both native receipts identify the intended subset as expanded and record a token-free GET with HTTP 403. The later portal download supplied an expanded package. These records establish the request and the later recovery. They do not isolate the reason for the different outcomes. [Original URL](../../../data/reconstructions/A/neon-spectra-month.json) · [Added record](../../../data/reconstructions/B/field-spectra-record.json) · [Native A](../../v1-baseline/paired-runs/A/field-spectra.json) · [Native B](../../v1-baseline/paired-runs/B/field-spectra.json)

The captured lesson’s field-spectra `loadByProduct` call selects `DP1.30012.001`, `RMNP` and `package="expanded"`. It leaves the month and release unspecified. The printed names include `citation_30012_RELEASE-2026`. The displayed count table following the 350 nm filter supplies the comparison values. [Capture receipt](../../../data/snapshots/neon-explore-field-spectra/b877a1efce5ccc7e6652ca97e83695310a17d2b90d4240365450ce975c9110b8.json) · [Displayed counts](displayed_counts.csv)

The portal request spans May 2020 through August 2024 and lists one expanded site-month package. It contains the spectral index, sample metadata and 25 per-sample measurement CSVs. Python verified the length and provider MD5 of all 33 listed product files, and the lengths of the two supplemental guides. SHA-256 `fc60582d9d7b827388c64ff98e9aae1b8b341fe7b260016fe2979862e06960f2` identifies this ZIP. A new portal wrapper can change that digest while retaining the same product files. [Export receipt](saved/python/receipt.json) · [Provider checksums](saved/python/manifest_checksums.csv)

Python and base R each read the ZIP. Each matched the unique `spectralSampleID` keys in `fsp_spectralData` and `fsp_sampleMetadata`, verified the index-to-file correspondence and checked the sample ID in every measurement row. From 268,875 measurements, each selected the exact `reflectanceCondition` of `top of foliage (sunward) on black reference` and numeric `wavelength == 350` nm. Each of the 25 samples contributed one row. Grouping by the joined `taxonID` gave PICOL 5, PIPOS 5, POTR5 5, PIEN 3, PIFL2 3, PSME 3 and ABLAL 1. The comparison checks every sample assignment before comparing counts with the displayed table. [Selected rows](saved/python/selected_350nm.csv) · [R assignments](saved/r/sample_taxa.csv) · [Computed counts](saved/python/taxon_counts.csv)

The sentence explaining the filter mentions 426 bands. In these measurement files every sample has 2,151 distinct wavelengths for the selected condition, from 350 through 2,500 nm at 1 nm intervals. The field product user guide (revision E, printed p. 6) describes the five measurement conditions. The grid comes from the CSVs. This observation concerns the filter explanation and falls outside the original page coding. [Grid receipt](saved/python/receipt.json)

## Check or recompute

The subsequent authenticated portal follow-up repeated this calculation on a fresh field-spectra ZIP, checked all 33 product files against this export, and verified a BARR bird detection-history entry from a separate July 2017 package. [Both packages and the combined replay](../../v3-portal-replay/neon-portal/README.md)

From the artifact root, `make reproduce` includes a check of the saved Python and R outputs, the measurement-selection receipt and the displayed table. To run only that check, or to recompute from the expanded site-month ZIP, use the respective command below.

```sh
python3 experiments/v2-source-checks/rmnp-portal/check.py
make replay-rmnp RMNP_ZIP="/path/to/NEON_spectra-field.zip"
```

For the full replay, obtain the expanded July 2020 RMNP package from the release page and supply the unopened ZIP. The command runs the standard-library Python calculation and the base R calculation before opening any saved results. It writes each attempt under `build/rmnp-portal/run-*/`, including both implementations' outputs for inspection. The comparison checks the regenerated product-file inventory and selected rows against this export. The two commands run locally after setup. [Release download page](https://data.neonscience.org/data-products/DP1.30012.001/RELEASE-2026)

The saved outputs were computed on macOS 26.5.2 (25F84), arm64, with CPython 3.12.0 and R 4.6.2 (`aarch64-apple-darwin23`). NEON supplied the observations and the package documentation. The selected measurement rows retain their provider attribution. [R environment](saved/r/r-environment.txt) · [Source credits and data terms](../../../DATA-NOTICES.md)
