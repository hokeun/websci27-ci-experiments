#!/usr/bin/env Rscript
# Re-implement the documented field operations in base R, preserving NA and row keys.
args <- commandArgs(trailingOnly = TRUE)
if (!length(args) %in% 2:3) stop("Usage: Rscript --vanilla archive_replay.R SOURCES [CURATED_CSV] NEW_OUTPUT")
sources <- args[[1]]
out <- tail(args, 1L)
if (dir.exists(out) || !dir.create(out, recursive = TRUE)) stop("Choose a new output directory")

sha256 <- function(path) {
  if (nzchar(Sys.which("shasum"))) {
    text <- system2("shasum", c("-a", "256", shQuote(path)), stdout = TRUE)
  } else {
    text <- system2("sha256sum", shQuote(path), stdout = TRUE)
  }
  stopifnot(length(text) == 1L, is.null(attr(text, "status")))
  sub(" .*", "", text)
}
read_table <- function(path, expected) {
  if (!identical(sha256(path), expected)) stop("File identity mismatch: ", basename(path))
  read.csv(path, na.strings = c("", "NA", "."), stringsAsFactors = FALSE,
           check.names = FALSE, colClasses = "character", fileEncoding = "UTF-8")
}
bindings <- read.csv(file.path(sources, "archive-bindings.csv"), stringsAsFactors = FALSE)
key_fields <- c("Species", "studyName", "Sample Number", "Individual ID")
key <- function(d) {
  columns <- d[key_fields]
  stopifnot(all(complete.cases(columns)), !anyDuplicated(columns))
  do.call(paste, c(columns, sep = "|"))
}
select_fields <- function(raw) {
  data.frame(
    species = sub(" .*", "", raw[["Species"]]),
    island = raw[["Island"]],
    bill_length_mm = as.numeric(raw[["Culmen Length (mm)"]]),
    bill_depth_mm = as.numeric(raw[["Culmen Depth (mm)"]]),
    flipper_length_mm = as.integer(raw[["Flipper Length (mm)"]]),
    body_mass_g = as.integer(raw[["Body Mass (g)"]]),
    sex = tolower(raw[["Sex"]]),
    year = as.integer(format(as.Date(raw[["Date Egg"]], format = "%Y-%m-%d"), "%Y")),
    stringsAsFactors = FALSE
  )
}
write_curated <- function(derived, path) {
  # The released CSV uses unquoted fields, LF endings and literal NA for missing entries.
  value_text <- unlist(lapply(derived, as.character), use.names = FALSE)
  stopifnot(!any(grepl('[,"\r\n]', value_text), na.rm = TRUE))
  write.table(derived, path, sep = ",", eol = "\n", na = "NA", row.names = FALSE, quote = FALSE)
}
read_archives <- function(rows) {
  stopifnot(identical(rows$species, c("adelie", "gentoo", "chinstrap")))
  tables <- Map(function(file, hash) read_table(file.path(sources, file), hash),
                rows$file, rows$input_sha256)
  do.call(rbind, unname(tables))
}

# Follow the preparation script's species order and the archived order within each file.
# Only the three registry-verified inputs are read at this point; no package row supplies the order.
preparation <- bindings[bindings$role == "preparation", , drop = FALSE]
native_raw <- read_archives(preparation)
native_table <- select_fields(native_raw)
native_path <- file.path(out, "native-order-curated.csv")
write_curated(native_table, native_path)
native_sha256 <- sha256(native_path)
write.csv(data.frame(species_order = paste(preparation$species, collapse = "|"),
                     rows = nrow(native_table), fields = ncol(native_table),
                     bytes = file.size(native_path), sha256 = native_sha256),
          file.path(out, "native-order-digest.csv"), row.names = FALSE)
gentoo <- preparation[preparation$species == "gentoo", ]
gentoo_literals <- read.csv(file.path(sources, gentoo$file), na.strings = character(),
                            stringsAsFactors = FALSE, check.names = FALSE, colClasses = "character")
traced_row <- function(raw) {
  index <- which(raw$studyName == "PAL0910" & raw[["Sample Number"]] == "117" &
                 raw[["Individual ID"]] == "N36A1" & startsWith(raw$Species, "Gentoo "))
  stopifnot(length(index) == 1L)
  index
}
source_row <- traced_row(gentoo_literals)
output_row <- traced_row(native_raw)
write.csv(data.frame(preparation_revision = gentoo$package, source_file = gentoo$file,
                     source_record = source_row, study = gentoo_literals$studyName[source_row],
                     sample = gentoo_literals[["Sample Number"]][source_row],
                     individual = gentoo_literals[["Individual ID"]][source_row],
                     source_flipper_mm = gentoo_literals[["Flipper Length (mm)"]][source_row],
                     source_sex = gentoo_literals$Sex[source_row], output_record = output_row,
                     native_table[output_row, , drop = FALSE]),
          file.path(out, "traced-row.csv"), row.names = FALSE)
if (length(args) == 2L) {
  cat("Derived the native-order CSV from the three archives. SHA-256", native_sha256, "\n")
  quit(status = 0L)
}

# The full run now opens the release for a byte comparison. The keyed diagnostics follow separately.
curated <- read_table(args[[2]], "f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93")
stopifnot(identical(readBin(native_path, "raw", n = file.size(native_path)),
                    readBin(args[[2]], "raw", n = file.size(args[[2]]))))
raw_path <- file.path(sources, "penguins_raw.csv")
package_raw <- read_table(raw_path, "144f623143c9360fd77322a4f86acb06dc198814dbd2669724c63e6457b907bd")
# Compare parsed column values with a separate NA category. The CRAN CSV carries no factors.
equality <- function(a, b) {
  (is.na(a) & is.na(b)) | (!is.na(a) & !is.na(b) & a == b)
}
for (field in c("bill_length_mm", "bill_depth_mm", "flipper_length_mm", "body_mass_g", "year")) {
  curated[[field]] <- as.numeric(curated[[field]])
}
package_keys <- key(package_raw)
stopifnot(nrow(package_raw) == nrow(curated))
raw_numeric <- c("Sample Number", "Culmen Length (mm)", "Culmen Depth (mm)", "Flipper Length (mm)",
                 "Body Mass (g)", "Delta 15 N (o/oo)", "Delta 13 C (o/oo)")
compare <- function(role, source_table) {
  keys <- key(source_table)
  stopifnot(setequal(keys, package_keys), identical(names(source_table), names(package_raw)))
  idx <- match(package_keys, keys)
  aligned <- source_table[idx, , drop = FALSE]
  derived <- select_fields(aligned)
  stopifnot(identical(names(derived), names(curated)))
  eq <- as.data.frame(Map(equality, derived, curated))
  field_results <- data.frame(scope = role, field = names(derived), n = nrow(derived),
                              missing = colSums(is.na(derived)), matches = colSums(eq),
                              mismatches = colSums(!eq), row.names = NULL)
  # Compare all raw fields as a second diagnostic, including non-curated observations.
  raw_matches <- vapply(names(package_raw), function(field) {
    a <- aligned[[field]]
    b <- package_raw[[field]]
    if (field %in% raw_numeric) {
      a <- as.numeric(a)
      b <- as.numeric(b)
    }
    sum(equality(a, b))
  }, integer(1))
  write.csv(data.frame(field = names(raw_matches), n = nrow(aligned), matches = unname(raw_matches)),
            file.path(out, paste0(role, "-raw-fields.csv")), row.names = FALSE)
  mismatch <- which(!as.matrix(eq), arr.ind = TRUE)
  diffs <- data.frame(key = package_keys[mismatch[, 1]], field = names(derived)[mismatch[, 2]],
                      derived = as.matrix(derived)[mismatch], released = as.matrix(curated)[mismatch])
  write.csv(diffs, file.path(out, paste0(role, "-differences.csv")), row.names = FALSE)
  path <- file.path(out, paste0(role, "-curated.csv"))
  write_curated(derived, path)
  summary <- data.frame(scope = role, rows = nrow(derived), fields = ncol(derived),
                        unique_keys = length(keys), row_order_equal = identical(keys, package_keys),
                        equal_rows = sum(rowSums(!eq) == 0), cells = length(as.matrix(eq)),
                        equal_cells = sum(as.matrix(eq)), raw_cells = ncol(aligned) * nrow(aligned),
                        equal_raw_cells = sum(raw_matches), complete_rows = sum(complete.cases(derived)),
                        missing_cells = sum(is.na(derived)), derived_sha256 = sha256(path))
  list(summary = summary, fields = field_results)
}

results <- list(compare("package-raw", package_raw))
for (role in c("preparation", "vignette")) {
  rows <- bindings[bindings$role == role, , drop = FALSE]
  stopifnot(identical(rows$species, c("adelie", "gentoo", "chinstrap")))
  if (any(!nzchar(rows$file))) {
    writeLines(paste("Unrecovered data entities:", paste(rows$package[!nzchar(rows$file)], collapse = ", ")),
               file.path(out, paste0(role, "-blocker.txt")))
    next
  }
  source_table <- if (role == "preparation") native_raw else read_archives(rows)
  results[[length(results) + 1L]] <- compare(role, source_table)
}
summary <- do.call(rbind, lapply(results, "[[", "summary"))
write.csv(summary, file.path(out, "comparison.csv"), row.names = FALSE)
write.csv(do.call(rbind, lapply(results, "[[", "fields")), file.path(out, "field-comparison.csv"),
          row.names = FALSE)
tz_file <- file.path(R.home("share"), "zoneinfo", "VERSION")
tz_version <- if (file.exists(tz_file)) readLines(tz_file, n = 1) else "unreported by R"
writeLines(c(format(Sys.time(), "%Y-%m-%dT%H:%M:%SZ", tz = "UTC"), capture.output(sessionInfo()),
             paste("Time zone database version:", tz_version), paste("Locale:", Sys.getlocale()),
             "Seed: inapplicable (no random operations)"), file.path(out, "sessionInfo.txt"))
print(summary[c("scope", "rows", "equal_rows", "cells", "equal_cells", "equal_raw_cells")],
      row.names = FALSE)
