# Run the pinned inline expression on each complete saved widget table.
args <- commandArgs(trailingOnly = TRUE)
sentence <- readLines(args[1], warn = FALSE, encoding = "UTF-8")[as.integer(args[2])]
parts <- strsplit(sentence, "`", fixed = TRUE)[[1L]]
stopifnot(length(parts) >= 3L, startsWith(parts[2], "r "), startsWith(parts[3], " filtered phosphorus"))
inline <- str2lang(substring(parts[2], 3))
expected <- quote(data_at_site$resultCount[data_at_site$characteristicUserSupplied ==
                                           "Phosphorus as phosphorus, water, unfiltered"])
stopifnot(identical(inline, expected))
for (path in args[-c(1, 2)]) {
    table <- read.csv(path, check.names = FALSE, stringsAsFactors = FALSE)
    stopifnot(nrow(table) == 110L, !anyDuplicated(table$characteristicUserSupplied))
    value <- eval(inline, list(data_at_site = table), baseenv())
    stopifnot(length(value) == 1L, is.numeric(value), is.finite(value))
    cat(value, "\n", sep = "")
}
