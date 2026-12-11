#!/usr/bin/env Rscript
# Independent base R calculation on the NEON expanded release ZIP.
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 2L) stop("Usage: Rscript --vanilla replay_rmnp.R ZIP_PATH OUTPUT_DIR")
archive <- normalizePath(args[[1L]], mustWork = TRUE)
out <- args[[2L]]
Sys.setlocale("LC_COLLATE", "C")

members <- utils::unzip(archive, list = TRUE)$Name
target <- grep("(^|/)NEON\\.D10\\.RMNP\\.DP1\\.30012\\.001\\.2020-07\\.expanded\\.[0-9TZ]+\\.RELEASE-2026/[^/]+$", members, value = TRUE)
names(target) <- basename(target)
stopifnot(length(target) > 0, !anyDuplicated(names(target)))
read_member <- function(n) {
    con <- unz(archive, n, open = "r")
    on.exit(close(con))
    lines <- readLines(con, warn = FALSE)
    utils::read.csv(text = lines, colClasses = "character", na.strings = character(),
                    stringsAsFactors = FALSE, check.names = FALSE)
}
read_table <- function(phrase) {
    n <- target[grepl(phrase, names(target), fixed = TRUE)]
    stopifnot(length(n) == 1L)
    read_member(unname(n[[1L]]))
}
id <- "spectralSampleID"
meta <- read_table(".fsp_sampleMetadata.")
idx <- read_table(".fsp_spectralData.")
stopifnot(nrow(meta) > 0L, !anyDuplicated(meta[[id]]), !anyDuplicated(idx[[id]]),
          all(nzchar(meta[[id]])), all(nzchar(meta$taxonID)),
          setequal(meta[[id]], idx[[id]]), all(meta$siteID == "RMNP"),
          all(startsWith(meta$collectDate, "2020-07")))
index_order <- match(meta[[id]], idx[[id]])
for (key in c("locationID", "collectDate", "spectralSampleCode")) {
    stopifnot(identical(meta[[key]], idx[[key]][index_order]))
}
measurements <- target[grepl("^FSP_.*\\.csv$", names(target))]
stopifnot(length(measurements) == nrow(idx), !anyDuplicated(idx$downloadFileName),
          setequal(names(measurements), idx$downloadFileName))

observations <- lapply(seq_len(nrow(idx)), function(k) {
    d <- read_member(unname(measurements[[idx$downloadFileName[[k]]]]))
    stopifnot(nrow(d) > 0L, all(d[[id]] == idx[[id]][[k]]))
    d[c(id, "wavelength", "reflectanceCondition")]
})
sp <- do.call(rbind, observations)
lookup <- merge(idx[c(id, "downloadFileName")], meta[c(id, "taxonID")], by = id)
joined <- merge(lookup, sp, by = id)
stopifnot(nrow(joined) == nrow(sp))
nm <- as.numeric(joined$wavelength)
stopifnot(!anyNA(nm))
keep <- joined[nm == 350 & joined$reflectanceCondition == "top of foliage (sunward) on black reference", ]
stopifnot(nrow(keep) == nrow(meta), !anyDuplicated(keep[[id]]), setequal(keep[[id]], meta[[id]]))
freq <- table(keep$taxonID)
ans <- data.frame(taxonID = names(freq), n = as.integer(freq), stringsAsFactors = FALSE)
ans <- ans[order(-ans$n, ans$taxonID), ]
dir.create(out, recursive = TRUE, showWarnings = FALSE)
utils::write.table(ans, file.path(out, "taxon_counts.csv"), sep = ",", row.names = FALSE, col.names = TRUE, quote = FALSE, eol = "\n")
sample_ids <- keep[order(keep[[id]]), c(id, "taxonID")]
utils::write.table(sample_ids, file.path(out, "sample_taxa.csv"), sep = ",", row.names = FALSE, col.names = TRUE, quote = FALSE, eol = "\n")
writeLines(c(R.version.string, paste("platform", R.version$platform)), file.path(out, "r-environment.txt"))
cat(sprintf("%d taxa from %d spectral samples (%d input measurement rows).\n", nrow(ans), nrow(keep), nrow(sp)))
print(ans, row.names = FALSE)
