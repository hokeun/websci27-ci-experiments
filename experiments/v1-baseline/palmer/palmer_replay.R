#!/usr/bin/env Rscript
# Base R. Run in a fresh process. This script contains no target counts.
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 2L) stop("Usage: Rscript --vanilla experiments/v1-baseline/palmer/palmer_replay.R INPUT.csv NEW_OUTPUT_DIRECTORY")
input <- normalizePath(args[1L], mustWork = TRUE)
out <- args[2L]
if (file.exists(out)) stop("Use a new directory so an earlier receipt cannot be overwritten.")
expected <- "f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93"
if (nzchar(Sys.which("shasum"))) {
  digest <- system2("shasum", c("-a", "256", shQuote(input)), stdout = TRUE)
} else if (nzchar(Sys.which("sha256sum"))) {
  digest <- system2("sha256sum", shQuote(input), stdout = TRUE)
} else stop("Install shasum or sha256sum to verify the input.")
if (length(digest) != 1L || !is.null(attr(digest, "status"))) stop("Could not verify the input.")
actual <- strsplit(digest, "[[:space:]]+")[[1L]][1L]
if (!identical(actual, expected)) stop("Input differs from the pinned release CSV.")
d <- read.csv(input, stringsAsFactors = FALSE, check.names = FALSE,
              na.strings = c("", "NA"), colClasses = "character")
fields <- c("species", "island", "bill_length_mm", "bill_depth_mm",
            "flipper_length_mm", "body_mass_g", "sex", "year")
stopifnot(identical(names(d), fields))
cc <- complete.cases(d)
r <- data.frame(package_version = "0.1.1", input_sha256 = actual,
                rows = nrow(d), columns = ncol(d), complete_rows = sum(cc),
                incomplete_rows = sum(!cc), missing_cells = sum(is.na(d)),
                run_utc = format(Sys.time(), "%Y-%m-%dT%H:%M:%SZ", tz = "UTC"),
                r_version = R.version.string, os = Sys.info()[["sysname"]],
                arch = R.version$arch, check.names = FALSE)
if (!dir.create(out, recursive = TRUE, showWarnings = FALSE)) stop("Could not create output directory.")
write.csv(r, file.path(out, "receipt.csv"), row.names = FALSE)
writeLines(c(capture.output(sessionInfo()), paste("Locale", Sys.getlocale())),
           file.path(out, "sessionInfo.txt"))
print(r[c("rows", "columns", "complete_rows", "incomplete_rows", "missing_cells")])
