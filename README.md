# Tracing Numerical Claims from Online Tutorials to Scientific Data Releases

This repository contains the data and code for an audit of six NEON tutorials and three USGS articles. The page evidence guide pairs each selected sentence with its displayed output and source location. [Browse the nine tutorial claims](review/page-evidence/index.html)

## Reproduce the paper

Use CPython 3.12, R 4.6.2 (or a compatible version with `tools::sha256sum`), Make and a system time-zone database. Install the pinned Python dependencies once. The rebuild runs offline.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
make reproduce
```

The command runs the tests and writes the three figures, two paper tables and verified results to `build/reviewer/`. The tables include the catalog totals and the station, phosphorus and temperature comparisons. [Commands and output files](docs/reproduction.md)

## Experiments

| Version | Evidence | Result |
| --- | --- | --- |
| [v1-baseline](experiments/v1-baseline) | Tutorial pages, timed attempts, alternate Maumee rendering and Palmer Station control | Five page claims agreed, two differed and two lacked comparable output. Each timed condition recovered 0/4 original build inputs. The Palmer reconstruction matched all 2,752 cells. |
| [v2-source-checks](experiments/v2-source-checks) | Catalog sensitivity, USGS source code, Harvard Forest files and field spectra | The January station edit retained the previous river's mean. The phosphorus code selected an unfiltered count and labeled it filtered. The Harvard Forest teaching file omitted twelve measured temperatures. |
| [v3-portal-replay](experiments/v3-portal-replay/neon-portal/README.md) | Two authenticated NEON downloads and the published results | Twenty-five spectral samples reproduced seven taxon counts at RMNP. Seventy-two valid bird surveys reproduced one BARR detection-history entry. |

## Original observation files

To rerun both NEON calculations, put the unopened `NEON_spectra-field.zip` and `NEON_count-landbird.zip` in the same directory. To replay just the spectra, supply that ZIP directly.

```sh
make replay-neon DATA_DIR="/path/to/downloads"
make replay-rmnp RMNP_ZIP="/path/to/downloads/NEON_spectra-field.zip"
```

For Harvard Forest, the download command verifies the provider file. The second command joins the station and teaching tables and repeats the mean calculations with both clock conventions.

```sh
H=experiments/v2-source-checks/source-trace/harvard
python "$H/check.py" --download build/harvard-teaching.zip
python "$H/check.py" --archive build/harvard-teaching.zip --output-dir build/harvard-source
```

The anonymous ZIP includes `SHA256SUMS`. From its extracted `claim-audit` directory, run `shasum -a 256 -c SHA256SUMS` or `sha256sum -c SHA256SUMS`. The repository also contains the selection protocol, review ledgers and proposed classroom exercise. [Protocol](docs/protocol.md) · [Claim review](data/claims/author_review.csv) · [Eligibility review](data/frames/eligibility_review.csv) · [Teaching exercise](teaching/common-exercise.md) · [Source credits](DATA-NOTICES.md) · [Software license](LICENSE)
