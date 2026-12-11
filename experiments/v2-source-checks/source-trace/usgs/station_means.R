# Recalculate each station separately from the 62 daily-service rows on stdin.
d <- read.csv(file("stdin"), colClasses = "character", check.names = FALSE)
stations <- c("USGS-05428500", "USGS-02037500")
days <- seq(as.Date("2024-01-01"), as.Date("2024-01-31"), by = "day")
stopifnot(setequal(unique(d$monitoring_location_id), stations))
for (station in stations) {
    x <- d[d$monitoring_location_id == station, ]
    dates <- as.Date(x$time)
    values <- as.numeric(x$value)
    stopifnot(nrow(x) == 31L, !anyNA(dates), !anyDuplicated(dates), setequal(dates, days),
              length(unique(x$time_series_id)) == 1L, all(nzchar(x$time_series_id)),
              all(x$parameter_code == "00060"), all(x$statistic_id == "00003"),
              all(x$approval_status == "Approved"), all(x$unit_of_measure == "ft^3/s"),
              all(is.finite(values)))
    cat(station, nrow(x), sprintf("%.1f", sum(values)), sprintf("%.6f", mean(values)),
        sep = "\t")
    cat("\n")
}
