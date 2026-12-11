# Decode-to-CSV keeps every Parquet row. R selects the series and interval first.
args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 5L, args[1] == "discharge")
Sys.setenv(TZ = "UTC")
invisible(Sys.setlocale("LC_ALL", "C"))
d <- read.csv(args[4], colClasses = "character", na.strings = character())
dates <- as.Date(d$time)
in_scope <- d$monitoring_location_id == "USGS-02037500" &
    d$parameter_code == "00060" & d$statistic_id == "00003" &
    dates >= as.Date("2024-01-01") & dates <= as.Date("2024-01-31")
stopifnot(!anyNA(in_scope))
write.table(d[in_scope, ], args[2], sep = ",", row.names = FALSE, quote = TRUE,
            eol = "\n", qmethod = "double")
# Shared A/B function validates dates, station, series and unit, selects approved means and averages.
source(args[5], local = TRUE)
