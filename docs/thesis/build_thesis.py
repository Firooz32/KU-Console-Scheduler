"""Build the Word file of the thesis from front_matter.md, abstract.md, abbreviations.md and src/*.md.

    python docs/thesis/build_thesis.py docs/thesis/dist/KU_Thesis_Console_Scheduler.docx
    powershell -File ..\\KU_Staff_Scheduling_Thesis\\docs\\thesis\\update_fields.ps1 -Docx <full path>.docx -Pdf <full path>.pdf

Uses the house format of the earlier thesis (its build_v11.py and build_v7.py, read only: they are imported, never changed) and
needs a Python with pypandoc_binary and python-docx. These are tools for the document only, not dependencies of ku_scheduler.py.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True                       # write no __pycache__ into the read-only earlier folder
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "KU_Staff_Scheduling_Thesis" / "docs" / "thesis" / "v11_final"))
import build_v11 as K  # noqa: E402

K.V11 = HERE                                         # pandoc resource path = HERE.parent (docs/), so images are thesis/figures/...
K.V.HERE = HERE
K.V.BUILD = HERE / "src"

if __name__ == "__main__":
    out = Path(sys.argv[1]).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    sys.exit(K.main(str(out)))
