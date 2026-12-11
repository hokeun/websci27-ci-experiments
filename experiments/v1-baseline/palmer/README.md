# Reconstructing the Palmer Station penguin dataset

We chose the Palmer Station Long Term Ecological Research vignette for its explicit archive citations. This supplemental case asks whether three archived species tables can reproduce the curated CSV in `palmerpenguins` 0.1.1. We analyzed it separately from the nine sampled tutorials and four paired cases. We recorded the package counts before comparing them with the vignette. Both calculations used fresh base R 4.6.2 processes on macOS 26.5.2, aarch64.

## Offline reproduction

From this directory, run the following with Python 3, Rscript, and either shasum or sha256sum. The recorded run used R 4.6.2 with only the base distribution. Choose an empty or new output directory.

```sh
python3 reproduce.py /tmp/palmer-replay
```

The command checks each archive file against the byte length and SHA-1 registered by DataONE and its locally recorded SHA-256. It reconstructs and hashes the curated CSV in archive row order before opening either package table. It then compares the bytes with the release, checks the separately aligned rows and fields, and repeats the package counts. It runs offline using the files in this directory.

## The released table

In the published vignette, “The palmerpenguins package” reports dimensions, complete rows and missing cells around the first `glimpse(penguins)` block. In version 0.1.1, 333 of 344 rows were complete across eight variables. Nineteen of 2,752 cells were missing. Sex was missing in 11 records and each of the four measurements was missing in two. The count treats blank fields and `NA` as missing. The published CSV matches the CRAN release of August 15, 2022, byte for byte. [Vignette](https://allisonhorst.github.io/palmerpenguins/articles/intro.html#the-palmerpenguins-package) · [CRAN](https://cran.r-project.org/package=palmerpenguins)

## From the Environmental Data Initiative archives

| Species in release order | Preparation revision | Vignette revision | Verified records |
| --- | --- | --- | ---: |
| Adélie | knb-lter-pal.219.3 | knb-lter-pal.219.5 | 152 |
| Gentoo | knb-lter-pal.220.3 | knb-lter-pal.220.5 | 124 |
| Chinstrap | knb-lter-pal.221.2 | knb-lter-pal.221.6 | 68 |

Both released CSVs match the files in the package authors’ repository at the last commit before CRAN publication, `fb25be2e911234f04ca03689026b40d0f437a270`. That commit also preserves the preparation script. The script and the site’s download example use the earlier revisions in the table. The published vignette cites the later revisions. [Release-period preparation script](https://github.com/allisonhorst/palmerpenguins/blob/fb25be2e911234f04ca03689026b40d0f437a270/data-raw/penguins.R) · [Vignette references](https://allisonhorst.github.io/palmerpenguins/articles/intro.html#references) · [Download example](https://allisonhorst.github.io/palmerpenguins/articles/download.html)

Six direct requests to the Environmental Data Initiative (EDI) returned HTTP 403. For each revision we followed the DOI in the public DataONE index to the registered data file. For each species, a public DataLad copy matched the byte length and SHA-1 registered for both revisions. The script and vignette therefore identify the same three data files. The archive records give the revision, file and SHA-256 for each comparison. [Archive records](sources/archive-bindings.csv) · [DataONE](https://search.dataone.org/) · [DataLad copy](https://hub.datalad.org/edu/penguins/src/commit/87e48f461293e12694cda52058d7e0897b3bb593) · [EDI access change](https://www.edirepository.org/news/news-20250117.00)

`archive_replay.R` combines the three species tables in the published order and retains all individuals. It keeps island and the first word of the species name (`Adelie`, `Gentoo`, `Chinstrap`), renames the two culmen measurements as bill measurements (mm), reads flipper length (mm) and mass (g) as integers, standardizes sex to lowercase, and derives year from egg date. It treats blank fields, `NA`, and a period as missing. For Gentoo sample 117 (individual N36A1), it retains the 217 mm flipper measurement and converts the period in the sex field to a missing value. The CSV comparison uses the labels of the R factors in the package. [Preparation source](https://github.com/allisonhorst/palmerpenguins/blob/fb25be2e911234f04ca03689026b40d0f437a270/data-raw/penguins.R)

We repeated the reconstruction using only the three archived inputs and their manifest. We kept their original rows in Adélie, Gentoo and Chinstrap file order and wrote the eight derived fields as a CSV. Its 15,241 bytes yielded SHA-256 `f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93` before the released table was opened. The subsequent byte comparison matched. Gentoo sample 117 is record 269 in this CSV. [Native-order digest](native-order-run/native-order-digest.csv) · [Source row and derived fields](native-order-run/traced-row.csv) · [Release CSV](https://github.com/cran/palmerpenguins/blob/0.1.1/inst/extdata/penguins.csv)

The separate keyed comparison matched the archives to the package’s raw table by species, study name, sample number and individual ID. The curated CSV omits those identifiers but shares the raw table’s row order. All 344 keys were complete and unique. All 5,848 raw cells (344 × 17) and 2,752 curated cells (344 × 8) from this one dataset matched, including the missing values.

## Study records and source files

| File | Evidence |
| --- | --- |
| `upstream-plan.md` | Archive identity, field comparison and missing-value rules recorded before comparison |
| `package-run/receipt.csv`, `vignette-comparison.csv` | Counts from the released table and their subsequent comparison with the vignette |
| `sources/requests.csv`, `sources/release.json` | Request times, HTTP responses, file checksums and the CRAN and authors’ source files |
| `sources/archive-bindings.csv`, `sources/archive-rights.csv` | DOIs, package revisions, file checksums and the rights statements in the metadata for each revision |
| `native-order-run/native-order-digest.csv`, `native-order-run/traced-row.csv` | Digest of the archive-only reconstruction and one source-to-release observation |
| `archive-run/comparison.csv`, `archive-run/field-comparison.csv` | Counts, unique keys, row order, field equality and digests of key-aligned tables |
| `archive-run/*-differences.csv`, `archive-run/*-raw-fields.csv` | Keyed differences and parsed equality for all 17 source fields |
| `package-run/sessionInfo.txt`, `archive-run/sessionInfo.txt` | R and package versions, locale, time zone and time zone database |

To download the source files again, run `python3 acquire.py NEW_SOURCE_DIRECTORY` with curl and network access. The first command below derives the CSV with only the three species files and `archive-bindings.csv` present in the source directory. The second runs the package counts. The third runs both the native-order and keyed comparisons. Use new output directories.

```sh
Rscript --vanilla archive_replay.R sources NEW_NATIVE_OUTPUT
Rscript --vanilla palmer_replay.R data/penguins.csv NEW_PACKAGE_OUTPUT
Rscript --vanilla archive_replay.R sources data/penguins.csv NEW_ARCHIVE_OUTPUT
```

## Data and preparation rights

Kristen Gorman and Palmer Station Antarctica LTER collected the species observations. Allison Horst, Alison Hill and Kristen Gorman released the curated and raw package tables. The metadata for each cited revision specify CC0 1.0 for the three archived CSVs. The CRAN package, including the preserved preparation script, declares CC0. Attribute the data and package creators when reusing these files. DataLad supplied the copies checked against the DataONE registry. [Adélie](https://doi.org/10.6073/pasta/98b16d7d563f265cb52372c8ca99e60f) · [Gentoo](https://doi.org/10.6073/pasta/7fca67fb28d56ee2ffa3d9370ebda689) · [Chinstrap](https://doi.org/10.6073/pasta/c14dfcfada8ea13a17536e73eb6fbe9e) · [CRAN package](https://cran.r-project.org/package=palmerpenguins) · [CC0](https://creativecommons.org/publicdomain/zero/1.0/)
