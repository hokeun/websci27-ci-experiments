# Recompute Gupta's BARR site-year entry from the two published table projections.
args <- commandArgs(trailingOnly = TRUE)
perpoint <- read.csv(file.path(args[1], "brd_perpoint.csv"), colClasses = "character")
counts <- read.csv(file.path(args[1], "brd_countdata.csv"), colClasses = "character")

survey_keys <- function(table) {
  table$year <- regmatches(table$eventID, regexpr("[0-9]{4}", table$eventID))
  table$pointSurveyID <- with(table, paste(plotID, "point", pointID, year, "bout", boutNumber, sep = "_"))
  table
}
perpoint <- survey_keys(perpoint)
counts <- survey_keys(counts)
valid <- subset(perpoint, samplingImpractical == "OK" & as.integer(year) >= 2017)
stopifnot(!anyDuplicated(valid$pointSurveyID))
species <- subset(counts, taxonRank == "species")
joined <- merge(species, valid["pointSurveyID"], by = "pointSurveyID")
target <- subset(joined, scientificName == "Melanerpes carolinus")
site_years <- unique(valid[c("siteID", "year")])
detections <- unique(target[c("siteID", "year")])
detections$present <- rep(1L, nrow(detections))
history <- merge(site_years, detections, by = c("siteID", "year"), all.x = TRUE)
history$present[is.na(history$present)] <- 0L
# Looking up an unsurveyed site-year returns NA. It does not enter the filling step.
cell <- function(site, year) history$present[match(paste(site, year), with(history, paste(siteID, year)))]
stopifnot(is.na(cell("BARR", "2016")))
write.csv(data.frame(valid = nrow(valid), joined = nrow(joined), hits = nrow(target),
                     cell = cell("BARR", "2017")), stdout(), row.names = FALSE)
