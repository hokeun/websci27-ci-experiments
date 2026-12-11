# Compare the published NEON timestamp parser and subset with the HF001 station clock.
# check.py verifies the raw CSV and supplies its local path and an output directory.
args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 3L)
raw_file <- args[1]
omitted_file <- args[2]
output_dir <- args[3]

harMet_15Min <- read.csv(file = raw_file, stringsAsFactors = FALSE)
labels <- harMet_15Min$datetime

# Fixed UTC-05:00 has no clock changes. Move 24:00 to the following midnight.
fixed_zone <- "Etc/GMT+5"
midnight <- endsWith(labels, "T24:00")
fixed <- as.POSIXct(sub("T24:00$", "T00:00", labels),
                    format = "%Y-%m-%dT%H:%M", tz = fixed_zone)
fixed[midnight] <- fixed[midnight] + 86400
stopifnot(!anyNA(fixed))
in_window <- fixed >= as.POSIXct("2009-01-01", tz = fixed_zone) &
             fixed < as.POSIXct("2012-01-01", tz = fixed_zone)
fixed_labels <- format(fixed[in_window], "%Y-%m-%dT%H:%M", tz = fixed_zone)
stopifnot(!anyDuplicated(fixed_labels))

# Timestamp conversion and inclusive bounds as published in the NEON lesson.
harMet_15Min$datetime <- as.POSIXct(harMet_15Min$datetime,
                                    format = "%Y-%m-%dT%H:%M",
                                    tz = "America/New_York")
harMet15.09.11 <- subset(harMet_15Min,
                         datetime >= as.POSIXct('2009-01-01 00:00',
                                                tz = "America/New_York") &
                         datetime <= as.POSIXct('2011-12-31 23:59',
                                                tz = "America/New_York"))

civil <- harMet_15Min$datetime[in_window]
civil_labels <- format(civil, "%Y-%m-%dT%H:%M", tz = "America/New_York")
omitted <- read.csv(omitted_file, stringsAsFactors = FALSE)
gap <- match(omitted$station_clock_label, fixed_labels)
stopifnot(!anyNA(gap))
gap_results <- data.frame(
    station_clock_label = fixed_labels[gap],
    fixed_result = format(fixed[in_window][gap], "%Y-%m-%dT%H:%M%z", tz = fixed_zone),
    civil_result = format(civil[gap], "%Y-%m-%dT%H:%M%z", tz = "America/New_York"))
write.csv(gap_results, file.path(output_dir, "civil-spring.csv"), row.names = FALSE)

profile <- c(
    r_version = R.version.string, platform = R.version$platform,
    operating_system = sessionInfo()$running, kernel = unname(Sys.info()[["release"]]),
    system_timezone = Sys.timezone(), tz_environment = Sys.getenv("TZ", unset = "(unset)"),
    tz_directory = Sys.getenv("TZDIR", unset = "(unset)"),
    tz_database_version = attr(OlsonNames(), "Version"), time_locale = Sys.getlocale("LC_TIME"),
    literal_timezone = "America/New_York", fixed_timezone = fixed_zone)
write.csv(data.frame(field = names(profile), value = unname(profile)),
          file.path(output_dir, "r-environment.csv"), row.names = FALSE)

metrics <- c(
    fixed_window_rows = sum(in_window),
    fixed_distinct_timestamps = length(unique(fixed[in_window])),
    fixed_window_midnight_rollovers = sum(midnight[in_window]),
    fixed_missing_temperatures = sum(is.na(harMet_15Min$airt[in_window])),
    fixed_mean_deg_C = sprintf("%.6f", mean(harMet_15Min$airt[in_window], na.rm = TRUE)),
    civil_window_rows_after_lesson_subset = nrow(harMet15.09.11),
    civil_distinct_instants_after_subset = length(unique(harMet15.09.11$datetime)),
    civil_missing_timestamps_before_subset_in_fixed_window = sum(is.na(civil)),
    civil_nonmissing_labels_shifted_in_fixed_window = sum(civil_labels != fixed_labels, na.rm = TRUE),
    civil_missing_timestamps_after_lesson_subset = sum(is.na(harMet15.09.11$datetime)),
    civil_missing_temperatures = sum(is.na(harMet15.09.11$airt)),
    civil_mean_deg_C = sprintf("%.6f", mean(harMet15.09.11$airt, na.rm = TRUE)))
write.csv(data.frame(field = names(metrics), value = unname(metrics)),
          file.path(output_dir, "r-counts.csv"), row.names = FALSE)
