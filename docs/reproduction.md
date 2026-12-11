# Inputs and regenerated results

Run `make reproduce` from the artifact root with the dependencies in the [README](../README.md). Paths in the output column are relative to `build/reviewer/`.

| Paper evidence | Inputs and calculation | Regenerated output |
| --- | --- | --- |
| Nine first claims in catalog order | Frozen catalog, definitions, original coding and value comparisons in `data/` | `results/claims.csv`, `results/ranked_frame.csv` and `results/summary.json` |
| Evidence for each page decision | Three complete frozen pages and six byte-for-byte HTML excerpts, tied to dated receipts. The alternate Maumee capture checks the second widget separately. | The check regenerates the distributed [index](../review/page-evidence/index.csv) and [offline reader guide](../review/page-evidence/index.html) in memory and verifies their contents and local links. |
| Figure 1, verification workflow | The two checks and the acquisition, exchange, storage and analysis phases of the study protocol | `figures/claim-workflow.pdf` and its SVG |
| Table 1, catalog screening | Frozen frame and classifications, grouped by catalog | `exports/main_table.tex` |
| Figure 2, nine page comparisons and follow-up evidence | The original timed column combines the baseline and augmented outcomes after checking both languages and conditions. The last column uses the two NEON package checks and the later USGS service comparisons. | `figures/claim-outcomes.csv` and its PDF and SVG |
| Figure 3 and Table 2, source comparisons | Two station responses, four pinned R Markdown files, two embedded Maumee tables, separate filtered and unfiltered service counts, and the Harvard join receipt | `figures/usgs-quantities.pdf` and its SVG, `exports/source-comparison.tex` and `source-trace/usgs.json` |
| Four prespecified historical attempts | Frozen Python runs, later response checks, R protocol, four A and four B receipts, original daily GeoJSON and Parquet, and phosphorus result IDs | `results/paired_summary.json`, `native/paired.csv` and `native/native_checks.json` |
| Authenticated NEON portal follow-up | The default target verifies the 25 RMNP sample assignments and seven displayed counts. It recalculates the BARR 2017 entry from the two projected tables in Python and R, checks release coverage, and compares with the printed zero. | `neon-portal.json` contains the two results and model scope. `checks.json` identifies the inputs and commands. |
| Selection sensitivity | Frozen candidate ledger, salted URL ranking, six borderline decisions and page classifications for the original draw | `frame-sensitivity/scenarios.csv`, `summary.json` and `agreement-bounds.json` in that directory |
| Palmer reconstruction | Three archive files, release-period preparation code, registry digests and released package 0.1.1 | `palmer/archive/native-order-digest.csv`, `traced-row.csv` and `comparison.csv` in that directory, plus `palmer/package/receipt.csv` |

In the figure data, `release_http_403` identifies an access result for a named NEON release in this environment. `service_capture_only` identifies a USGS computation that matched the display using saved service observations. Its historical input is unidentified. The eight native arm records refer to the four cases in the original comparison. The original run ledger retains the human_check field as recorded at execution time. The separate author source-review ledgers document the subsequent confirmation for the nine selected claims and six borderline eligibility records. The two discovery entries fall outside that scope. An empty correction field means no correction was reported. [Original runs](../data/claims/paired_runs.csv) · [Review of claims](../data/claims/author_review.csv) · [Review of eligibility](../data/frames/eligibility_review.csv)

## Individual checks

The portal replay checks both packages. The first command needs only the extracted artifact. The second also reads both original portal ZIPs, verifies their contents and writes `build/neon-portal/verified.json`. The RMNP-only command independently processes all measurement files in Python and R and writes both sets of results under `build/rmnp-portal/`. [Input and output details](../experiments/v3-portal-replay/neon-portal/README.md)

```sh
python3 experiments/v3-portal-replay/neon-portal/check.py
make replay-neon DATA_DIR="/path/to/downloads"
make replay-rmnp RMNP_ZIP="/path/to/NEON_spectra-field.zip"
```

Run these from the artifact root after setup. Give the Palmer and paired-run checks a fresh output directory.

```sh
python3 scripts/frame_sensitivity.py --repo . --out build/sensitivity
python3 experiments/v1-baseline/paired-runs/offline_check.py build/native-check --parquet-python python3
python3 experiments/v1-baseline/palmer/reproduce.py build/palmer-check
python3 experiments/v2-source-checks/source-trace/page_evidence.py
python3 experiments/v2-source-checks/source-trace/usgs/check.py --output build/usgs.json
python3 experiments/v2-source-checks/source-trace/harvard/check.py
```

The page check verifies the original receipts, both complete widget projections, the included source digests and the nine classifications against the claim and author-review ledgers. For holders of the original captures, the optional `--originals /path/to/raw/pages` argument also verifies all nine complete responses and re-extracts the exact indexed line ranges. The dated URLs identify the providers. All evidence needed to inspect the page decisions opens locally.

The USGS check executes the pinned inline R expression and compares structured sentence fields with the selected data row. The independently written control and the station-only, unit-only and interval-only mutations are software tests. The root README gives the separate download and full Harvard run. That run emits `archive-summary.json`, `omitted-temperatures.csv` and `r-parser.json`. The last file records the observed R version, local clock environment and each spring label. [USGS provenance](../experiments/v2-source-checks/source-trace/usgs/sources.json) · [Harvard provenance](../experiments/v2-source-checks/source-trace/harvard/sources.json)

The catalog table records the source and resolved URLs, capture time, byte count, retrieval method and checksum for all 164 NEON and 20 USGS listings. To repeat text extraction for the full screening frame, run `python3 scripts/catalog.py --extract /path/to/raw/pages` with the original HTML collection. The command verifies each page against the table before writing the screening text. [Catalog capture table](../data/frames/listed_pages.csv)

The six uncertain eligibility decisions yield four distinct NEON draws. Only the diel-cycle and disturbance-events lessons can enter. Both rank below the paired NEON tutorials. Their outcomes were never coded. The 64 assignments carry no probability weights. The summary records the checksum of the ranking code used by this version. [Selection records](../experiments/v2-source-checks/frame-sensitivity/scenarios.csv)

The archived package and species records identify each Palmer file and its license. The historical NEON requests, Harvard teaching data and later USGS responses remain distinct acquisition records throughout the artifact. [Native execution records](../experiments/v1-baseline/paired-runs/README.md) · [Rights and credit](../DATA-NOTICES.md)
