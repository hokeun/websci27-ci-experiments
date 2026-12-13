"""Draw the nine audited claims and the paired access outcomes from their frozen records."""
import csv
import io
import json
import textwrap
from decimal import Decimal

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import StrMethodFormatter

from audit import read

NAMES = {
    "field-spectra": "Plant species in leaf samples",
    "bird-occupancy": "Chance the bird uses a site",
    "classification-training": "Classifier training accuracy",
    "soil-duplicates": "Soil records with duplicate keys",
    "macroinvertebrate-richness": "Mean taxa per sample",
    "harvard-missing": "Missing temperature readings",
    "filtered-phosphorus": "Phosphorus results in filtered water",
    "january-discharge": "Mean January river flow (ft³/s)",
    "choptank-rows": "15-minute river flow records",
}
PAGE = {"agrees": "Values match", "differs": "Values differ", "uncheckable": "No value shown",
        "rounding_boundary": "Rounding boundary"}
COLORS = {"agrees": "#235948", "differs": "#8a391f", "uncheckable": "#374451", "rounding_boundary": "#67500c"}


def save(fig, out, name):
    fig.savefig(out / (name + ".pdf"), metadata={"Creator": "Matplotlib", "CreationDate": None,
                                                 "ModDate": None, "Title": name.replace("-", " ")})
    svg = io.StringIO()
    fig.savefig(svg, format="svg", metadata={"Date": None, "Creator": "Matplotlib"})
    # Matplotlib emits trailing spaces between rows of glyph coordinates.
    lines = (line.rstrip() for line in svg.getvalue().splitlines())
    (out / (name + ".svg")).write_text("\n".join(lines) + "\n", encoding="utf-8")
    plt.close(fig)


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def paired_evidence(cid, arm, original, native, service):
    key = (cid, arm)
    first, second = original[key], native[key]
    if first["attempt_status"] != "blocked" or second["historical_status"] != "blocked":
        raise ValueError(f"Inspect the historical outcomes for {cid}, arm {arm}")
    if key in service:
        capture = service[key]
        if (Decimal(capture["computed_value"]) != Decimal(second["current_value"])
                or capture["unit"] != second["unit"] or capture["versus_display"] != "agrees"
                or first["blocking_phase"] != "storage"):
            raise ValueError(f"Service calculations disagree for {cid}, arm {arm}")
        return "service_capture_only"
    if first["blocking_phase"] == "exchange" and second["http_status"] == "403" and not second["current_value"]:
        return "release_http_403"
    raise ValueError(f"Unrecognized outcome for {cid}, arm {arm}")


def display_number(value):
    if value == "":
        return "—"
    return format(Decimal(value), ",f")


def figure_style():
    families = {f.name for f in font_manager.fontManager.ttflist}
    return {"font.family": "Times New Roman" if "Times New Roman" in families else "STIXGeneral",
            "font.size": 9, "pdf.fonttype": 42, "svg.fonttype": "path", "svg.hashsalt": "claim-audit-release-v2"}


def render(root, tab, out):
    out.mkdir(parents=True, exist_ok=True)
    ranks = [r for r in read(tab / "results/ranked_frame.csv") if r["main"] == "1"]
    claims = {r["unit_id"]: r for r in read(tab / "results/claims.csv") if r["cohort"] == "main"}
    original = {(r["claim_id"], r["condition"]): r for r in read(root / "data/claims/paired_runs.csv")}
    service = {(r["claim_id"], r["condition"]): r for r in read(root / "data/claims/sensitivity_checks.csv")}
    native = {(r["claim_id"], r["condition"]): r for r in read(tab / "native/paired.csv")}
    portal = json.loads((tab / "neon-portal.json").read_text())
    spectra, bird = portal["field-spectra"], portal["bird-occupancy"]
    if spectra["taxa_reproduced"] != spectra["taxa_displayed"]:
        raise ValueError("The later release no longer reproduces all displayed taxon counts")
    if bird["displayed_cell"] != 0 or bird["detection_history_cell"] != 0:
        raise ValueError("The verified BARR site-year is no longer a nondetection")
    james = service["january-discharge", "A"]
    phosphorus = service["filtered-phosphorus", "A"]
    later = {
        "field-spectra": ("Named release only",
                         f"{spectra['taxa_displayed']} taxa and all {spectra['taxa_reproduced']} sample counts"),
        "bird-occupancy": ("Named release only",
                           f"{bird['site']} {bird['year']} nondetection only. Occupancy unverified"),
        "filtered-phosphorus": ("Later capture only", f"{phosphorus['computed_value']} filtered result"),
        "january-discharge": ("Later capture only",
                              f"January mean of {display_number(james['computed_value'])} ft³/s "
                              f"from {james['denominator_rows']} days"),
    }
    rows = []
    for rank in ranks:
        claim = claims[rank["unit_id"]]
        cid = claim["claim_id"]
        outcome = "unpaired"
        if rank["replay_planned"] == "1":
            a, b = [paired_evidence(cid, arm, original, native, service) for arm in ("A", "B")]
            if a != b:
                raise ValueError(f"Show separate arms for {cid}, whose outcomes differ")
            outcome = a
        link, recomputed = later[cid] if outcome != "unpaired" else ("", "")
        rows.append(dict(portal=rank["portal"], claim_id=cid, unit=claim["unit"], prose=claim["prose_value"],
                         displayed=claim["display_normalized"], page_result=claim["page_result"],
                         historical_endpoint="not_reached" if outcome != "unpaired" else "unpaired",
                         evidence_in_both_arms=outcome, link_to_page_build=link, what_was_recomputed=recomputed))
    write_csv(out / "claim-outcomes.csv", rows)

    with plt.rc_context(figure_style()):
        heights = [19 if r["what_was_recomputed"] else 12 for r in rows]
        height = sum(heights) + 22
        fig = plt.figure(figsize=(7.04, height / 72))
        ax = fig.add_axes([.002, .004, .996, .992])
        ax.set(xlim=(0, 1), ylim=(height, 0))
        ax.axis("off")
        xs = (.003, .065, .346, .432, .500)
        heads = ("Catalog", "Quantity reported in the tutorial", "In text", "Displayed", "Text vs. display")
        alignment = ("left", "left", "right", "right", "center")
        for x, label, ha in zip(xs, heads, alignment):
            ax.text(x, 10, label, ha=ha, va="center", weight="bold", fontsize=7.75, color="#172f39")
        ax.text(.636, 10, "Link to page build", ha="center", va="center",
                weight="bold", fontsize=7.9, linespacing=1.0, color="#172f39")
        ax.text(.718, 10, "What was recomputed", ha="left", va="center",
                weight="bold", fontsize=7.9, color="#172f39")
        tints = {"agrees": "#deeee5", "differs": "#f8e5cc", "uncheckable": "#e8ecee",
                 "rounding_boundary": "#f7efcc"}
        approximate = {"bird-occupancy", "classification-training", "macroinvertebrate-richness", "january-discharge"}
        previous = None
        top = 20
        for row, row_height in zip(rows, heights, strict=True):
            y = top + row_height / 2
            catalog = row["portal"]
            if previous != catalog:
                ax.axhline(top, lw=.65, color="#86999e")
            label = PAGE[row["page_result"]]
            prose = ("≈" if row["claim_id"] in approximate else "") + display_number(row["prose"])
            values = (catalog if previous != catalog else "", NAMES[row["claim_id"]], prose,
                      display_number(row["displayed"]), label)
            ax.add_patch(plt.Rectangle((xs[-1]-.060, y-4.6), .120, 9.2, color=tints[row["page_result"]], lw=0))
            for col, (x, value, ha) in enumerate(zip(xs, values, alignment)):
                color = COLORS[row["page_result"]] if col == 4 else "#182d37"
                ax.text(x, y, value, ha=ha, va="center", color=color, fontsize=7.9 if col in (1, 4) else 8.1,
                        weight="bold" if col == 0 else "normal")
            ax.text(.636, y, row["link_to_page_build"] or "—", ha="center",
                    va="center", fontsize=7.85, color="#203740")
            follow = textwrap.fill(row["what_was_recomputed"] or "—", width=32, break_long_words=False)
            ax.text(.718, y, follow, ha="left", va="center", fontsize=8.0, linespacing=1.0,
                    color="#205547" if row["evidence_in_both_arms"] == "release_http_403" else "#203740")
            top += row_height
            previous = catalog
        ax.axhline(top, lw=.65, color="#86999e")
        save(fig, out, "claim-outcomes")


def workflow(out):
    with plt.rc_context(figure_style()):
        fig = plt.figure(figsize=(7.04, 1.22))
        ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 7.04), ylim=(-.19, 1.03))
        ax.axis("off")
        lanes = [
            (.78, "(a) Compare the claim", "with displayed output", "#205647", "#eef5f0",
             [("Read the interpretation", "Record population, unit, precision"),
              ("Locate the named result", "Inspect code, tables and widgets"),
              ("Classify the comparison", "Agreement, difference or no output")]),
            (.24, "(b) Trace the calculation", "to its original inputs", "#254c65", "#eef3f7",
             [("Acquisition", "Select product, site, dates"), ("Exchange", "Record query and status"),
              ("Storage", "Verify build file and hash"), ("Analysis", "Filter rows and recompute")]),
        ]
        for y, title, continuation, ink, tint, steps in lanes:
            ax.text(.015, y+.081, title, color=ink, fontsize=9.0, fontweight="bold", va="center")
            ax.text(.015, y-.082, continuation, color=ink, fontsize=9.0, fontweight="bold", va="center")
            start, end, gap = 1.41, 7.02, .14
            width = (end-start-gap*(len(steps)-1))/len(steps)
            for i, (label, detail) in enumerate(steps):
                x = start + i*(width+gap)
                ax.add_patch(FancyBboxPatch((x, y-.183), width, .366, boxstyle="round,pad=0,rounding_size=.028",
                                            facecolor=tint, edgecolor=ink, linewidth=.75))
                ax.text(x+width/2, y+.078, label, ha="center", va="center", color=ink,
                        fontweight="bold", fontsize=8.8)
                ax.text(x+width/2, y-.081, detail, ha="center", va="center", color="#1f3139", fontsize=7.75)
                if i+1 < len(steps):
                    ax.annotate("", (x+width+gap-.018, y), (x+width+.012, y),
                                arrowprops=dict(arrowstyle="-|>", mutation_scale=7, lw=.8, color=ink,
                                                shrinkA=0, shrinkB=0))
        ax.annotate("", (2.03, .431), (2.03, .591), arrowprops=dict(
            arrowstyle="-|>", mutation_scale=7, lw=.8, color="#254c65", shrinkA=0, shrinkB=0))
        ax.text(.015, -.076, "Baseline condition (A)", va="center", color="#254c65", fontsize=8.4, weight="bold")
        ax.text(1.17, -.076, "Published tutorial and its links", va="center", color="#1f3139", fontsize=8.2)
        ax.text(2.94, -.076, "Augmented condition (B)", va="center", color="#254c65", fontsize=8.4, weight="bold")
        ax.text(4.23, -.076, "Same materials plus an input and calculation record",
                va="center", color="#1f3139", fontsize=8.2)
        save(fig, out, "claim-workflow")


def usgs_quantities(usgs_file, claims_file, out):
    usgs = json.loads(usgs_file.read_text())
    stations = {row["station_id"]: Decimal(row["mean"]) for row in usgs["station_months"]}
    james = next(r for r in read(claims_file) if r["claim_id"] == "january-discharge")
    flow = [("Sentence after edit", Decimal(james["prose_value"])),
            ("Yahara replay", stations["USGS-05428500"]),
            ("James display", Decimal(james["display_normalized"])),
            ("James replay", stations["USGS-02037500"])]
    samples = [(r["actually_filtered_results"], r["selected_unfiltered_results"]) for r in usgs["page_renderings"]]
    service = usgs["separate_service_result_identifiers"]
    samples.append((service["Phosphorus as phosphorus, water, filtered"],
                    service["Phosphorus as phosphorus, water, unfiltered"]))
    with plt.rc_context(figure_style()):
        fig, (a, b) = plt.subplots(1, 2, figsize=(7.04, 1.66))
        fig.subplots_adjust(left=.142, right=.978, bottom=.25, top=.79, wspace=.65)
        for ax, title, unit in ((a, "January discharge", "Mean discharge (ft³/s)"),
                                (b, "Maumee phosphorus", "Number of results")):
            ax.set_title(title, loc="left", fontsize=10.2, weight="bold", color="#193e4e", pad=5)
            ax.set_xlabel(unit, fontsize=8.3, labelpad=1)
            ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
            ax.tick_params(axis="both", length=0, labelsize=8.1, pad=3)
            ax.spines[["top", "left", "right"]].set_visible(False)
            ax.spines["bottom"].set_color("#93a0a4")
            ax.grid(axis="x", linewidth=.5, color="#d8dfe1")
            ax.set_axisbelow(True)
        a.set(xlim=(-400, 16700), ylim=(-.45, 3.5), xticks=[0, 5000, 10000, 15000],
              yticks=[3, 2, 1, 0], yticklabels=[name for name, _ in flow])
        for i, (_, value) in enumerate(flow):
            y = 3-i
            ink = "#924817" if i == 0 else "#205547"
            a.plot(float(value), y, "D" if i == 0 else "o", ms=4, color=ink)
            text = f"≈{value:.0f}" if i == 0 else f"{value:,.3f}"
            near_left = value < 5000
            a.annotate(text, (value, y), (5 if near_left else -5, 0), textcoords="offset points",
                       ha="left" if near_left else "right", va="center", color=ink, fontsize=8.2)
        b.set(xlim=(-40, 1400), ylim=(-.45, 2.5), xticks=[0, 400, 800, 1200],
              yticks=[2, 1, 0], yticklabels=["Frozen page", "Alternate page", "Later service"])
        for y, (filtered, unfiltered) in zip((2, 1, 0), samples, strict=True):
            b.plot([filtered, unfiltered], [y, y], color="#ccd5d6", lw=.7)
            for value, mark, ink, dx in ((filtered, "o", "#205547", 5), (unfiltered, "D", "#924817", -5)):
                b.plot(value, y, mark, ms=4, mec=ink, mfc=ink if mark=="o" else "white")
                b.annotate(f"{value:,}", (value, y), (dx, 3), textcoords="offset points",
                           ha="left" if dx > 0 else "right", va="bottom", color=ink, fontsize=8.2)
        save(fig, out, "usgs-quantities")


def source_table(usgs_file, harvard_file, output):
    usgs = json.loads(usgs_file.read_text())
    harvard = json.loads(harvard_file.read_text())
    literals = {r["station_id"]: r["literal_ft3_s"] for r in usgs["discharge_source_history"]}
    stations = {r["station_id"]: r for r in usgs["station_months"]}
    renders = {r["role"]: r for r in usgs["page_renderings"]}
    frozen, alternate = renders["frozen audit"], renders["alternate rendering of same tutorial"]
    rows = [
        r"\begin{table}[t]",
        r"\caption{Source comparisons. The January means use approved daily discharge values. "
        r"The two Maumee columns count results in separate renderings. "
        r"Both Fisher Tower means exclude the two missing readings.}",
        r"\label{tab:trace}",
        r"\centering\small",
        r"\begin{tabular*}{\columnwidth}{@{}l@{\extracolsep{\fill}}rr@{}}",
        r"\toprule",
        r"Station & Jan. mean (ft$^3$/s) & Prose \\",
        r"\midrule",
    ]
    for station_id, label in (("USGS-05428500", "Yahara"), ("USGS-02037500", "James")):
        monthly = Decimal(stations[station_id]["mean"])
        rows.append(f"{label} & {monthly:,.3f} & about {literals[station_id]}" + r" \\")
    rows += [r"\midrule", r"Phosphorus fraction & Frozen page & Alternate page \\", r"\midrule"]
    for label, field in (("Filtered", "actually_filtered_results"), ("Unfiltered (selected)", "selected_unfiltered_results")):
        rows.append(f"{label} & {frozen[field]:,} & {alternate[field]:,}" + r" \\")
    rows += [r"\midrule", r"Fisher Tower input & Intervals & Mean ($^\circ$C) \\", r"\midrule"]
    for name, label in (("station", "Station file"), ("bundled_subset", "Three-year file")):
        sample = harvard[name]
        mean = Decimal(sample["mean_nonmissing_deg_C"])
        rows.append(f"{label} & {sample['unique_labels']:,} & {mean:.2f}" + r" \\")
    rows += [r"\bottomrule", r"\end{tabular*}", r"\end{table}"]
    output.write_text("\n".join(rows) + "\n")
