"""Checks of the thesis text. Exit 1 on an error.

    python docs/thesis/check_thesis.py

E1  a number that appears in no source (measured results, data, code, the earlier thesis) and is not a derived number below
E2  a citation [n] with no entry in the references
E3  a "Table x.y" / "Figure x.y" / "Section x.y" / "Appendix X" with no target
W1  dashes used as punctuation, and stock words (reported, not an error)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = ROOT.parent / "KU_Staff_Scheduling_Thesis" / "docs" / "thesis" / "v11_final"
TEXT = [HERE / "abstract.md", HERE / "front_matter.md", HERE / "abbreviations.md"] + sorted((HERE / "src").glob("*.md"))
OLD_REPO = ROOT.parent / "KU_Staff_Scheduling_Thesis"
SOURCES = ([ROOT / "docs" / n for n in ("RESUME.md", "timing.md", "sample_run.txt", "two_runs.txt", "WALKTHROUGH.md")]
           + [OLD_REPO / "docs" / "THESIS_RESULTS_NOTES.md"] + sorted((OLD_REPO / "docs" / "results").glob("*.md"))   # Section 4.6
           + sorted((OLD_REPO / "backend" / "experiments" / "results").glob("*.md"))
           + sorted((ROOT / "data" / "ku_campus").glob("*.csv")) + [ROOT / "ku_scheduler.py"] + sorted((ROOT / "tests").glob("*.py"))
           + sorted((OLD / "src").glob("*.md")) + [OLD / "abstract.md", OLD / "front_matter.md"])
# Numbers computed from measured ones (Tables 4.3 and 4.5); each is checked here, so a changed source breaks the check.
C, F, P, B = (96093.4, 25.48, 431), (107585.9, 13.42, 483), (103598.2, 24.92, 236), (100388.5, 19.14, 327)
DERIVED = {
    "11492.5": round(F[0] - C[0], 1), "12.0": round(100 * (F[0] - C[0]) / C[0], 1), "47.3": round(100 * (C[1] - F[1]) / C[1], 1),
    "45.2": round(100 * (C[2] - P[2]) / C[2], 1), "7.8": round(100 * (P[0] - C[0]) / C[0], 1), "4.5": round(100 * (B[0] - C[0]) / C[0], 1),
    "24.9": round(100 * (C[1] - B[1]) / C[1], 1), "24.1": round(100 * (C[2] - B[2]) / C[2], 1), "11.4": round(286 / 25, 1),
    "1.29": round(52.4 / 40.5, 2), "56.9": round(5.9 + 10.3 + 5.4 + 4.4 + 6.5 + 3.8 + 5.2 + 6.3 + 9.1, 1), "143": 45 + 28 + 3 + 6 + 7 + 3 + 7 + 9 + 35,
}
IDENT = r"(?:\b(?:Tables?|Figures?|Sections?|Chapters?|Appendix|RQ|Gap|Gaps|H|P)\s?|HC-|UT-|REQ-|KU-[A-Z]{3}-|\b[SEHT](?=\d)|\[|, )"
STOCK = ["crucial", "robust", "leverage", "furthermore", "moreover", "additionally", "delve", "pivotal", "underscore", "showcase",
         "notably", "seamless", "comprehensive", "landscape", "intricate", "meticulous", "testament", "highlight", "valuable", "enhance",
         "key", "serves as", "stands as"]


def prose(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    return re.sub(r"\$[^$]*\$", " ", text)          # formulas and their indices


def main() -> int:
    for name, val in DERIVED.items():
        assert f"{val}" == name or float(name) == val, (name, val)
    source = " ".join(p.read_text(encoding="utf-8", errors="ignore") for p in SOURCES if p.exists())
    known = set(re.findall(r"\d+(?:\.\d+)?", source)) | set(DERIVED)
    known |= {m.replace(",", "") for m in re.findall(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", source)}   # 11,594 in the earlier thesis
    for csv_file in (ROOT / "data" / "ku_campus").glob("*.csv"):                                   # row counts of Table 3.1
        known.add(str(sum(1 for ln in csv_file.read_text(encoding="utf-8").splitlines() if ln.strip()) - 1))
    known.add(str(round(len((ROOT / "ku_scheduler.py").read_text(encoding="utf-8").splitlines()), -2)))   # "about 1,700 lines"
    known.add("116")                                                                                     # 125 preferences - 9 pending
    errors, warnings = [], []
    all_text = {p: p.read_text(encoding="utf-8") for p in TEXT}
    joined = "\n".join(all_text.values())
    refs = set(re.findall(r"^\[(\d+)\]", all_text[HERE / "src" / "references.md"], flags=re.M))
    targets = set(re.findall(r"\*\*(Table [A-Z0-9]+\.\d+)\.\*\*", joined)) | set(re.findall(r"\*\*(Figure \d+\.\d+)\.\*\*", joined))
    targets |= {f"Section {m}" for m in re.findall(r"^#{2,3} (\d+\.\d+(?:\.\d+)?) ", joined, flags=re.M)}
    targets |= {f"Appendix {m}" for m in re.findall(r"^# Appendix ([A-Z]):", joined, flags=re.M)}
    for p, text in all_text.items():
        if p.name in ("references.md", "front_matter.md"):
            continue
        body = prose(text)
        for m in re.finditer(r"(?<![\w.\-])(\d[\d,]*(?:\.\d+)?)", body):
            before = body[max(0, m.start() - 12):m.start()]
            num = m.group(1).replace(",", "").rstrip(".")
            if re.search(IDENT + r"$", before) or num in known or (num.isdigit() and int(num) <= 31):
                continue
            errors.append(f"E1 {p.name}: {m.group(1)!r} in '...{body[max(0, m.start() - 40):m.end() + 20]}...'".replace("\n", " "))
        for n in re.findall(r"\[(\d+)\]", body):
            if n not in refs:
                errors.append(f"E2 {p.name}: citation [{n}]")
        for r in re.findall(r"\b((?:Table|Figure) [A-Z0-9]+\.\d+|Section \d+\.\d+(?:\.\d+)?|Appendix [A-Z])\b", body):
            if r not in targets:
                errors.append(f"E3 {p.name}: {r} has no target")
        for line in body.splitlines():
            if line.startswith("|"):
                continue
            if "—" in line or " – " in line or " -- " in line:
                warnings.append(f"W1 {p.name}: dash in '{line[:70]}'")
            for w in STOCK:
                if re.search(rf"\b{w}\b", line, flags=re.I):
                    warnings.append(f"W1 {p.name}: stock word '{w}' in '{line[:70]}'")
    print("\n".join(errors + warnings) or "no findings")
    print(f"{len(errors)} error(s), {len(warnings)} warning(s); {sum(len(t.split()) for t in all_text.values())} words")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
