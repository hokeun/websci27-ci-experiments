# Native calculations. Run in a fresh Rscript --vanilla process.
args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) >= 1L)
options(warn = 2)
Sys.setenv(TZ = "UTC")
invisible(Sys.setlocale("LC_ALL", "C"))

report <- function(...) {
    values <- list(...)
    for (key in names(values)) {
        value <- paste(values[[key]], collapse = "|")
        stopifnot(!grepl("[\t\r\n]", value))
        cat(key, value, sep = "\t")
        cat("\n")
    }
}
hash <- function(path) unname(tools::sha256sum(path))
csv <- function(path) {
    read.csv(path, colClasses = "character", na.strings = character(),
             check.names = FALSE, fileEncoding = "UTF-8-BOM")
}
canonical <- function(rows, path) {
    write.table(rows, path, sep = ",", row.names = FALSE, quote = TRUE,
                eol = "\n", qmethod = "double", na = "NA")
    hash(path)
}

environment <- function() {
    cat("Execution flags: Rscript --vanilla; TZ=UTC; LC_ALL=C\n")
    cat("R tzdb:", attr(OlsonNames(), "Version"), "\n")
    print(sessionInfo())
}

probe <- function(url, target) {
    stopifnot(startsWith(url, "https://data.neonscience.org/api/v0/data/"))
    # curl takes credentials from its stdin config. Its argv and receipts contain no tokens.
    credential <- Sys.getenv("NEON_TOKEN", unset = "")
    if (nzchar(credential)) {
        stopifnot(!grepl('[\r\n"\\\\]', credential))
        config <- paste0('header = "X-API-Token: ', credential, '"')
    } else {
        config <- '# No provider credential'
    }
    err <- tempfile()
    params <- c("--disable", "--silent", "--show-error", "--max-time", "45",
                "--output", shQuote(target), "--write-out", shQuote("%{http_code}"),
                "--config", "-", shQuote(url))
    status <- suppressWarnings(system2("curl", params, input = config, stdout = TRUE, stderr = err))
    if (!is.null(attr(status, "status")) || !length(status) || identical(status, "000")) {
        stop("Provider transport failed before an HTTP response (curl exit ",
             attr(status, "status"), ").", call. = FALSE)
    }
    report(http_status = status, response_sha256 = hash(target), response_bytes = file.size(target),
           credential_used = if (nzchar(credential)) "provider-token" else "none")
}

discharge <- function(path, selected_path) {
    d <- csv(path)
    stopifnot(nrow(d) > 0L, all(d$monitoring_location_id == "USGS-02037500"),
              all(d$parameter_code == "00060"), all(d$statistic_id == "00003"),
              all(d$unit_of_measure == "ft^3/s"), all(nzchar(d$time_series_id)),
              length(unique(d$time_series_id)) == 1L)
    days <- seq(as.Date("2024-01-01"), as.Date("2024-01-31"), by = "day")
    observed <- as.Date(d$time)
    stopifnot(!anyNA(observed), !anyDuplicated(observed), setequal(observed, days))
    approved <- d[tolower(d$approval_status) == "approved", , drop = FALSE]
    values <- as.numeric(approved$value)
    stopifnot(length(values) > 0L, all(is.finite(values)))
    out <- data.frame(date = approved$time, value = approved$value)
    digest <- canonical(out[order(out$date), , drop = FALSE], selected_path)
    report(value = sprintf("%.3f", mean(values)), unit = "ft^3/s", denominator = length(values),
           daily_sum = sum(values), returned_rows = nrow(d), calendar_days = length(days),
           time_series_id = unique(approved$time_series_id),
           transformed_sha256 = digest)
}

phosphorus <- function(path, fraction, selected_path) {
    stopifnot(fraction %in% c("filtered", "unfiltered"))
    d <- csv(path)
    label <- paste("Phosphorus as phosphorus, water,", fraction)
    stopifnot(all(c("Location_Identifier", "Result_CharacteristicUserSupplied",
                    "Result_MeasureIdentifier", "LastChangeDate") %in% names(d)),
              all(d$Location_Identifier == "USGS-04183500"),
              all(d$Result_CharacteristicUserSupplied == label))
    ids <- d$Result_MeasureIdentifier
    stopifnot(all(nzchar(trimws(ids))), !anyDuplicated(ids))
    out <- data.frame(result_id = sort(ids), stringsAsFactors = FALSE)
    report(value = length(ids), denominator = nrow(d), unit = "count", characteristic = label,
           distinct_result_ids = length(unique(ids)),
           last_change_min = min(d$LastChangeDate), last_change_max = max(d$LastChangeDate),
           transformed_sha256 = canonical(out, selected_path))
}

harvard <- function(path, selected_path) {
    member <- "NEON-DS-Met-Time-Series/HARV/FisherTower-Met/hf001-10-15min-m.csv"
    member_path <- unzip(path, files = member, exdir = tempdir(), junkpaths = TRUE)
    d <- csv(member_path)
    stopifnot(all(c("datetime", "airt") %in% names(d)))
    label <- d$datetime
    end_of_day <- endsWith(label, "T24:00")
    next_day <- as.Date(substr(label[end_of_day], 1L, 10L)) + 1
    label[end_of_day] <- paste0(next_day, "T00:00")
    inside <- label >= "2009-01-01T00:00" & label < "2012-01-01T00:00"
    missing <- trimws(d$airt[inside]) %in% c("", "NA")
    local <- label[inside]
    zone <- "America/New_York"
    fmt <- "%Y-%m-%dT%H:%M"
    parsed <- as.POSIXct(local, format = fmt, tz = zone)
    valid <- !is.na(parsed) & format(parsed, fmt, tz = zone) == local
    # A repeated fall-back hour retains each supplied row. A nonexistent label fails the round trip.
    out <- data.frame(local_label = local, missing = as.integer(missing),
                      valid_timestamp = as.integer(valid))
    report(member = member, archive_sha256 = hash(path), observation_csv_sha256 = hash(member_path),
           timezone = zone, local_timestamp_window_rows = length(local),
           normalized_midnight_rows_in_window = sum(end_of_day & inside),
           nonexistent_eastern_time_rows = sum(!valid),
           missing_when_preserving_all_local_labels = sum(missing),
           rows_after_excluding_nonexistent_local_times = sum(valid),
           missing_after_excluding_nonexistent_local_times = sum(missing & valid),
           transformed_sha256 = canonical(out, selected_path))
}

switch(args[1], environment = environment(), probe = probe(args[2], args[3]),
       discharge = discharge(args[2], args[3]),
       phosphorus = phosphorus(args[2], args[3], args[4]),
       harvard = harvard(args[2], args[3]), stop("Unknown R operation."))
