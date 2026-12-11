# Native R runs for the four paired cases

We repeated the original Python runs in R for the same four prespecified claims. Condition A used the published materials. Condition B added a record of the inputs and calculation that omitted the expected result. Historical reconstruction succeeded in 0 of 4 cases in each condition. R reproduced the displayed James River discharge mean and Maumee River filtered phosphorus count from saved service responses. Both NEON data requests returned HTTP 403 in each condition.

Two additional calculations are reported separately. The unfiltered phosphorus count concerns a different population in the Maumee River article. The Harvard Forest tutorial was one of the nine sampled tutorials and fell outside the four paired cases.

## Offline reviewer check

Run the following from the repository root with a new or empty output directory. This command uses Python 3.9 or later and base R with `tools::sha256sum` (tested in R 4.6.2).

```sh
python3 experiments/v1-baseline/paired-runs/offline_check.py build/native
```

The command checks the recorded protocol, inputs and run order, then rebuilds `paired.csv` from the eight R run records. It repeats the 31-day discharge calculation for both saved responses and counts distinct phosphorus result identifiers. For Harvard Forest it checks the recorded checksums and the difference between the two denominators. Supply the Figshare teaching ZIP to count missing temperatures directly from the observations. The optional `--parquet-python` argument selects a Python installation with PyArrow 24.0.0 to decode the original USGS Parquet file again.

```sh
python3 experiments/v1-baseline/paired-runs/offline_check.py build/native-with-archive \
    --harvard-zip /path/to/harvard-teaching.zip --parquet-python python3
```

The USGS source record gives the public query, capture time and checksums for the service response and the file used in R. The Maumee tables retain the station, characteristic, result identifier and change date for every row. The James River files include the original GeoJSON and Parquet and a CSV containing eight fields for every Parquet row. The full phosphorus responses and Figshare ZIP were retained with the study. The supplement includes page evidence for all nine decisions. Credit the U.S. Geological Survey for the observations. [USGS source record](inputs/sources.json) · [USGS copyright and credit policy](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits) · [Page evidence](../../../review/page-evidence/index.html)

## Evidence and calculations

The sealed receipts establish the execution order. The protocol was recorded first, followed by the four baseline runs and then the augmented records. Both conditions used the same machine, installed dependencies and ten-minute limit per case. Python 3.9.6 launched fresh `Rscript --vanilla` processes with base R 4.6.2, `LC_ALL=C` and `TZ=UTC`. The runs used no provider token, package installations or random draws. The 53.147 seconds recorded for B preparation also included other work. The operator knew the earlier results and ran A first, so the times cannot establish how much time a new reader would need. [Protocol](paired_plan.md) · [A checksums](A-seal.json) · [B preparation](B-preparation.json) · [Environment](environment.txt) · [Software versions](runtime-lock.json)

| Paired claim | Observations requested | Result in both native R runs |
| --- | --- | --- |
| Field spectra | RELEASE-2026 DP1.30012.001, RMNP, July 2020. The lesson uses expanded inputs. The site-month URL specified the release and omitted the package parameter. | The token-free request returned HTTP 403 before the taxa could be counted. |
| Bird occupancy | RELEASE-2026 DP1.10003.001, first required month at BARR, July 2017 | The provider returned HTTP 403 before the detection history could be constructed or the occupancy model fitted. |
| Maumee River filtered phosphorus | USGS-04183500, characteristic `Phosphorus as phosphorus, water, filtered` | One distinct result identifier in one row of the saved CSV. A separate unfiltered response contained 1,322 distinct identifiers. |
| James River January discharge | USGS-02037500, parameter 00060, statistic 00003, January 1–31, 2024 | The 31 approved daily values sum to 489,400 and average 15,787.097 ft³/s. A used GeoJSON. In B, R selected the site, series and month from 33,671 decoded Parquet rows. The dates and values matched A. |

In `records/`, the B records give the release or file checksum, the selected observations, the calculation and the source links. In `paired.csv`, `historical_status` records whether the calculation could be repeated on the observations used for the original display. The `current_value` field holds a calculation on a saved service response. An empty value and denominator mean the observations were unavailable. The USGS HTTP 200 statuses refer to the earlier downloads. The NEON HTTP 403 statuses came from requests made during the R runs. [Paired results](paired.csv)

The system Python lacked PyArrow, so the B discharge run retried the Parquet conversion with the installed Python 3.12.0 and PyArrow 24.0.0. R used the same averaging function as in A. The discharge run finished 144.657 seconds after the B records were ready, including the retry. Initial DNS failures in A preceded the recorded provider responses.

For Harvard Forest we used Figshare file 3701572 and the Fisher Tower CSV at `NEON-DS-Met-Time-Series/HARV/FisherTower-Met/hf001-10-15min-m.csv`. For 2009–2011, R moved 1,095 labels written as `24:00` to the following midnight and retained repeated rows. Keeping all 105,120 local labels yielded two missing air temperatures (`airt`). Excluding 12 nonexistent spring-forward times in `America/New_York` yielded two among 105,108 valid timestamps, the denominator in the tutorial. The run record gives the checksums for the ZIP, the CSV and the table used in R. [Teaching ZIP](https://ndownloader.figshare.com/files/3701572) · [Harvard Forest run record](harvard.json)

## Published NEON procedures

The original runner and sealed records document the timed A and B requests. The offline commands above verify those observations and receipts. In the later authenticated NEON Data Portal follow-up, two expanded site-month packages reproduced the seven RMNP taxon counts and the BARR 2017 nondetection. [Original runner](run_case.py) · [Follow-up replay](../../v3-portal-replay/neon-portal/README.md)

* **Field spectra.** Use the expanded July 2020 observations for RMNP from the cited release. Join the field metadata as in the lesson, then merge the raw spectra by `spectralSampleID`. Select the sunward top-of-foliage measurements on black reference at 350 nm. Tabulate `taxonID` and count the distinct taxa. Save the selected rows, taxon counts and source file checksums. [NEON data tutorial](https://www.neonscience.org/resources/learning-hub/tutorials/explore-field-spectra) · [Data release](https://doi.org/10.48443/w373-v325) · [Versioned R source](https://api.github.com/repos/NEONScience/NEON-Data-Skills/git/blobs/a1c8a774aa2492e5739a699f4cab1a820aca4fab)
* **Bird occupancy.** Obtain the RELEASE-2026 basic package for all sites listed in the lesson. Construct the point-survey key from plot, point, year and bout. Keep completed surveys marked `OK` from 2017 onward and detections identified to species. For *Melanerpes carolinus*, use the survey records to distinguish a surveyed site and year with no detection (0) from one with no survey (`NA`). Pass the detection history to `RPresence::createPao`, then fit `occMod` with `type="so"` and intercept-only formulas for `psi` and `p`. Compare the fitted occupancy probability `psi` with the tutorial’s claim. Record the conditional detection probability `p` and check model convergence. The model uses all study sites. [NEON data tutorial](https://www.neonscience.org/resources/learning-hub/tutorials/bird-occupancy-modelling) · [Data release](https://doi.org/10.48443/v6hs-mx57) · [Versioned R source](https://api.github.com/repos/NEONScience/NEON-Data-Skills/git/blobs/b18c23608ebbc71b3188d791efa8d872be69d964)
