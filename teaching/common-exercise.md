# Harvard Forest cross-site exercise

The Harvard Forest lesson reports missing air temperatures at Fisher Tower. Its download contains both the station file and a three-year teaching subset. Use them to decide which observations belong in the denominator. A semester course and a quarter course would use the same exercise and rubric.

1. **Repeat the calculation.** Find the sentence about missing air temperatures, its displayed output and the named source CSV. Run the lesson's timestamp conversion and date filter. Record your R version, operating system, time zone, retained rows, missing temperatures and mean with missing readings removed. [NEON lesson](https://www.neonscience.org/resources/learning-hub/tutorials/dc-subset-data-no-data-values-r)
2. **Identify the clock and population.** Read the data dictionary beside the Fisher Tower CSV and the station methods. What clock did the instrument record, and which end of an interval does the label mark? Use that convention to normalize `24:00` and select local labels from January 1, 2009 inclusive to January 1, 2012 exclusive. Join the raw CSV to `Met_HARV_15min_2009_2011.csv` by timestamp. Check for duplicate labels, compare shared temperatures and flags, and trace one unmatched row to its value and quality flag. Report each denominator, missing count and mean. Explain which evidence would support using each population. [Teaching archive](https://doi.org/10.6084/m9.figshare.2009586.v10) · [HF001 station methods](https://harvardforest1.fas.harvard.edu/exist/apps/datasets/showData.html?id=HF001)
3. **Revise the instructions.** Give another student a JSON record with the public source, the selected observations, the release identifier or file checksum, and the command to run in a new process. Omit the expected result so the student can calculate it independently.

Submit a one-page comparison of the prose and output, a run log or explanation of why the calculation stopped, and the JSON record. Each criterion earns zero points for missing evidence, one for partial evidence, or two for complete evidence.

| Criterion | Evidence for two points |
| --- | --- |
| Claim and scope | The date and location of the sentence and output, the population, units and reported precision |
| Source and selection | Archive and CSV identifiers, station and interval convention, and the documentation supporting the clock |
| Calculation | Actual parser behavior, a timestamp join, denominators, missing counts and means, or the exact input and step needed to finish |
| Evidence another reader needs | A command to run in a new process and a checksum for its input, or the exact file or version still needed |

Use the dictionary and CSVs under `NEON-DS-Met-Time-Series/HARV/FisherTower-Met/` in Figshare file 3701572. Instructors can compare the submissions with the documented archive and platform results. [Teaching ZIP](https://ndownloader.figshare.com/files/3701572) · [Instructor reference answer](reference-answer.md)
