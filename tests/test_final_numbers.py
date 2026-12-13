import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import final_numbers as fn  # noqa: E402


def inst(presence, gone="0", check="run-as-non-root", tool="kube-linter", category="security", name="a"):
    removed = sum(presence[i - 1:i + 1] == "10" for i in range(1, len(presence)))
    return {"repo": "r", "tool": tool, "check": check, "category": category, "kind": "Deployment",
            "namespace": "", "name": name, "presence": presence, "removed": str(removed),
            "removed_object_gone": gone if removed else "0"}


def test_lifecycle_separates_fixes_deletions_and_artifacts():
    rows = [
        inst("111"),                                   # survives
        inst("110", name="b"),                         # fixed
        inst("100", gone="1", name="c"),               # deleted with its object
        inst("110", tool="kube-score", check="pod-probes-identical", category="resource", name="d"),
        inst("011", name="e"),                         # introduced later, not at the first tag
        inst("110", category="other", name="f"),       # other category is left out
    ]
    got = fn.lifecycle(rows)
    assert got["inst"] == 5
    assert got["base"] == 4
    assert got["surv"] == 1
    assert got["rem"] == 3
    assert got["gone"] == 1
    assert got["fix"] == 1          # the probe artifact is not a fix
    assert got["gone_pairs"] == 1
    assert got["fix_pairs"] == 1


def test_macro_names_are_letters_only():
    assert fn.macro_name("NFixCommits") == "\\fNFixCommits"
    with pytest.raises(ValueError):
        fn.macro_name("N2")


def test_every_fixed_check_has_a_plain_label():
    with open(ROOT / "out/instances.csv", newline="") as f:
        fixed = {r["check"] for r in csv.DictReader(f)
                 if r["category"] != "other" and r["removed"] != "0" and r["removed_object_gone"] == "0"
                 and (r["tool"], r["check"]) not in fn.ARTIFACT_CHECKS}
    assert fixed and fixed <= set(fn.SMELL_LABEL)
