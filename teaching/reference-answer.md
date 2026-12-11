# Instructor reference for the Fisher Tower exercise

The page's prose and displayed R output both give **two missing air temperatures**. That numerator was the claim coded in the nine-tutorial audit. The teaching archive lets students ask a further question about the denominator. [NEON lesson](https://www.neonscience.org/resources/learning-hub/tutorials/dc-subset-data-no-data-values-r) · [Figshare teaching data, file 3701572](https://doi.org/10.6084/m9.figshare.2009586.v10)

The dictionary in the ZIP identifies Harvard Forest dataset HF001, defines `datetime` as the end of a 15-minute interval, and gives the units and missing-value code for `airt`. Boose and VanScoy's station methods specify Eastern Standard Time throughout the year. Interpret each source label on UTC−05:00, moving `24:00` to midnight on the next date, then select labels from 2009-01-01 inclusive to 2012-01-01 exclusive. Read the bundled subset's timestamps as printed for the join. [HF001 station methods](https://harvardforest1.fas.harvard.edu/exist/apps/datasets/showData.html?id=HF001) · [Versioned archive citation](https://doi.org/10.6073/pasta/00eae8d70316abe9b27a18760093d3fb)

| Population | Unique timestamp labels | Missing air temperatures | Observations used for mean | Mean (°C) |
| --- | ---: | ---: | ---: | ---: |
| Raw station file, station-clock window | 105,120 | 2 | 105,118 | 8.467404 |
| Bundled three-year CSV | 105,108 | 2 | 105,106 | 8.467904 |

The twelve timestamps found only in the raw file fall at 02:00, 02:15, 02:30 and 02:45 on March 8, 2009, March 14, 2010 and March 13, 2011. Those labels exist on the station clock and fall in gaps in New York civil time. Each has a measured temperature and an empty temperature flag. For example, the first omitted measurement was 9.1 °C at 02:00 on March 8, 2009. Temperatures and temperature flags agree at all shared timestamps. Both missing readings carry flag `M`. The bundled mean is about 0.0005 °C higher for this period. Use the full station-clock window to describe station observations and the bundled population to reproduce the released teaching table. [Omitted readings](../experiments/v2-source-checks/source-trace/harvard/omitted-temperatures.csv) · [Join and means](../experiments/v2-source-checks/source-trace/harvard/archive-summary.json)

The lesson calls `as.POSIXct` with `America/New_York`. On macOS 26.5.2, R 4.6.2 with time-zone database 2026f returned `NA` for the twelve spring labels, and the subsequent date filter dropped those rows. The R fixed-offset computation retained them all. Students should record how their platform handles these labels. The two files establish which measurements the teaching subset contains. Its historical export platform is unidentified. [Recorded R run](../experiments/v2-source-checks/source-trace/harvard/r-parser.json) · [Input checksums](../experiments/v2-source-checks/source-trace/harvard/sources.json)

From the artifact root, the first command below sets the path to the checks. The download needs network access. The full replay needs Python 3.9 or later, an IANA time-zone database and base R on the executable path.

```sh
H=experiments/v2-source-checks/source-trace/harvard
python3 "$H/check.py" --download build/harvard-teaching.zip
python3 "$H/check.py" --archive build/harvard-teaching.zip --output-dir build/harvard-source-check
```
