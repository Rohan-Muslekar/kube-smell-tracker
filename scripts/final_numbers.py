#!/usr/bin/env python3
"""Generate every number, table and figure in the final report from the committed outputs.

Usage: python3 scripts/final_numbers.py --out DIR [--skip-tests]

Runs scripts/report_numbers.py --out DIR first (DIR/numbers.tex, DIR/tables/, DIR/survival.pdf),
then adds what the final report needs on top of it:
  DIR/final.tex          one \\newcommand per extra number (names start with \\f)
  DIR/final-tables/*.tex table bodies (systems, category map, RQ1, RQ2, fix commits)
  DIR/km_category.pdf    Kaplan-Meier survival per category (removal as the event)
  DIR/survival_systems.pdf  share of each system's first-tag instances present at every tag
Reads out/, data/, results/ and runs scripts/check_rq3.py, scripts/deletion_commits.py and pytest.
The report's LaTeX only \\input's these files, so no number in the report is typed by hand.
"""
import argparse
import csv
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATS = ("security", "resource", "image", "hygiene")
CAT_LABEL = {"security": "Security", "resource": "Resource", "image": "Image", "hygiene": "Hygiene"}
# One display name per system, used in every table and figure (data files keep the repository name).
SYSTEM_LABEL = {"argo-cd": "Argo CD", "flux2": "Flux", "istio": "Bookinfo",
                "kube-prometheus": "kube-prometheus", "microservices-demo": "Online Boutique",
                "pipeline": "Tekton Pipelines", "serving": "Knative Serving"}
ARTIFACT_CHECKS = {("kube-score", "pod-probes-identical")}  # same rule as report_numbers.py
# Plain-words name of the smell a check reports, for the fix-commit table (both tools' names map here).
SMELL_LABEL = {"default-service-account": "default service account",
               "no-read-only-root-fs": "writable root file system",
               "container-security-context-readonlyrootfilesystem": "writable root file system",
               "no-liveness-probe": "missing probes", "no-readiness-probe": "missing probes",
               "pod-probes": "missing probes",
               "deployment-has-host-podantiaffinity": "no pod anti-affinity",
               "container-security-context-user-group-id": "no explicit user or group ID",
               "run-as-non-root": "may run as root", "wildcard-in-rules": "wildcard RBAC rules"}


def rows(path):
    with open(ROOT / path, newline="") as f:
        return list(csv.DictReader(f))


def pct(a, b, digits=1):
    return f"{100 * a / b:.{digits}f}\\%"


def macro_name(key):
    if not re.fullmatch(r"[A-Za-z]+", key):
        raise ValueError(f"bad macro name {key!r}")
    return "\\f" + key


def instance_key(r):
    return (r["repo"], r["kind"], r["namespace"], r["name"], r["check"])


def trace_key(r):
    return (r["repo"], r["object_kind"], r["namespace"], r["object_name"], r["check"])


def short_sha(url):
    return url.rstrip("/").split("/")[-1][:7]


def years(d1, d2):
    return (d2 - d1).days / 365.25


def run(cmd):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True).stdout


def kappa(path):
    with open(ROOT / path) as f:
        d = json.load(f)
    return d["agreements"], d["checks"], f"{d['cohens_kappa']:.2f}"


def km_end(path, group):
    last = [r for r in rows(path) if r["group"] == group]
    return float(last[-1]["survival"]) if last else 1.0


def lifecycle(rs):
    """Survival, removal causes and object-category pairs for one instances.csv (other left out)."""
    rs = [r for r in rs if r["category"] != "other"]
    first = [r for r in rs if r["presence"][0] == "1"]
    surv = sum(r["presence"][-1] == "1" for r in first)
    rem = sum(int(r["removed"]) for r in rs)
    gone = sum(int(r["removed_object_gone"]) for r in rs)
    gone_p, fix_p = set(), set()
    art = 0
    for r in rs:
        obj = (r["repo"], r["kind"], r["namespace"], r["name"], r["category"])
        for i in range(1, len(r["presence"])):
            if r["presence"][i - 1:i + 1] == "10":
                if int(r["removed_object_gone"]):
                    gone_p.add(obj)
                elif (r["tool"], r["check"]) in ARTIFACT_CHECKS:
                    art += 1
                else:
                    fix_p.add(obj)
    return dict(inst=len(rs), base=len(first), surv=surv, rem=rem, gone=gone, fix=rem - gone - art,
                gone_pairs=len(gone_p), fix_pairs=len(fix_p))


def compute(skip_tests=False):
    m = {}
    tables = {}
    inst = [r for r in rows("out/instances.csv") if r["category"] != "other"]
    versions = rows("data/versions.csv")
    minor = {(r["repo"], r["tag"]): date.fromisoformat(r["minor_first_date"]) for r in rows("data/minor_dates.csv")}
    repos = json.loads((ROOT / "data/repos.json").read_text())["included"]
    tags = {r["name"]: r["tags"] for r in repos}
    systems = sorted(tags)

    # --- Table I: systems ------------------------------------------------------------------
    kustomize = set()
    # Only flux2 and microservices-demo ship kustomizations; results/render_comparison.csv (PR #30)
    # holds stored and rendered totals per system, and exactly those two differ.
    changed = defaultdict(dict)
    for r in rows("results/render_comparison.csv"):
        changed[r["system"]][r["source"]] = r
    for s in systems:
        if changed[s]["stored"]["instances"] != changed[s]["rendered"]["instances"]:
            kustomize.add(s)
    span_all = []
    body = []
    for s in systems:
        t = tags[s]
        d0, d1 = minor[(s, t[0])], minor[(s, t[-1])]
        span_all.append(years(d0, d1))
        si = [r for r in inst if r["repo"] == s]
        base = [r for r in si if r["at_baseline"] == "1"]
        body.append(f"{SYSTEM_LABEL[s]} & {'kustomize' if s in kustomize else 'plain'} & {len(t)} & "
                    f"\\texttt{{{t[0]}}}--\\texttt{{{t[-1]}}} & {d0.year}--{d1.year} & {len(base)} & {len(si)}\\\\")
    total_base = sum(r["at_baseline"] == "1" for r in inst)
    body.append("\\midrule")
    body.append(f"Total & & {sum(len(t) for t in tags.values())} & & & {total_base} & {len(inst)}\\\\")
    tables["systems"] = body
    m["SpanMaxYears"] = f"{max(span_all):.1f}"
    m["SpanMinYears"] = f"{min(span_all):.1f}"
    m["NKustomize"] = str(len(kustomize))
    m["FirstStudyYear"] = str(min(minor[(s, tags[s][0])] for s in systems).year)
    m["NTagsMax"] = str(max(len(t) for t in tags.values()))
    m["NTagsMin"] = str(min(len(t) for t in tags.values()))
    m["NValidTags"] = str(sum(r["valid"] in ("1", "true", "True", "yes") for r in versions))

    # --- Table II: category map ------------------------------------------------------------
    cmap = rows("data/check_categories.csv")
    body = []
    examples = {"security": "privileged containers, writable root file system, secrets in env",
                "resource": "missing limits/requests, missing probes, replicas",
                "image": "\\texttt{latest} or untagged image, pull policy",
                "hygiene": "default namespace, missing labels or annotations"}
    for c in CATS + ("other",):
        kl = sum(r["tool"] == "kube-linter" and r["category"] == c for r in cmap)
        ks = sum(r["tool"] == "kube-score" and r["category"] == c for r in cmap)
        ex = examples.get(c, "left out of all results")
        body.append(f"{CAT_LABEL.get(c, 'Other')} & {kl} & {ks} & {ex}\\\\")
        m[f"Checks{c.capitalize()}"] = str(kl + ks)
    m["ChecksKL"] = str(sum(r["tool"] == "kube-linter" for r in cmap))
    m["ChecksKS"] = str(sum(r["tool"] == "kube-score" for r in cmap))
    tables["catmap"] = body

    # --- Table III: RQ1 by category and tool -----------------------------------------------
    ov = {r["category"]: r for r in rows("out/overlap_summary.csv")}
    body = []
    for c in CATS:
        ci = [r for r in inst if r["category"] == c]
        kl = sum(r["tool"] == "kube-linter" for r in ci)
        ks = sum(r["tool"] == "kube-score" for r in ci)
        o = ov[c]
        both, lo, so = int(o["both"]), int(o["linter_only"]), int(o["score_only"])
        body.append(f"{CAT_LABEL[c]} & {kl} & {ks} & {len(ci)} & {pct(len(ci), len(inst))} & "
                    f"{lo} & {both} & {so} & {pct(both, both + lo + so, 0)}\\\\")
    tables["rq1"] = body
    # largest category per system, for "resource is the largest category in every system"
    largest = Counter()
    for s in systems:
        cnt = Counter(r["category"] for r in inst if r["repo"] == s)
        largest[cnt.most_common(1)[0][0]] += 1
    m["NSysResourceLargest"] = str(largest["resource"])
    no_hyg = [s for s in systems if not any(r["repo"] == s and r["category"] == "hygiene" for r in inst)]
    m["NSysNoHygiene"] = str(len(no_hyg))
    top_checks = Counter((r["tool"], r["check"]) for r in inst).most_common(3)
    for i, ((tool, chk), n) in enumerate(top_checks, 1):
        roman = "ABC"[i - 1]
        m[f"TopCheck{roman}"] = f"\\path{{{chk}}}"
        m[f"TopCheck{roman}Tool"] = tool
        m[f"TopCheck{roman}N"] = str(n)

    # --- Table IV: RQ2 by system -----------------------------------------------------------
    trace = rows("data/rq3_investigations.csv")
    fixed_trace = defaultdict(list)
    for t in trace:
        if t["transition"] == "fixed":
            fixed_trace[trace_key(t)].append(t)
    body = []
    totals = Counter()
    for s in systems:
        si = [r for r in inst if r["repo"] == s]
        base = [r for r in si if r["at_baseline"] == "1"]
        surv = sum(r["presence"][-1] == "1" for r in base)
        rem = [r for r in si if r["removed"] != "0"]
        dele = sum(int(r["removed"]) for r in rem if r["removed_object_gone"] != "0")
        art = sum(int(r["removed"]) for r in rem if r["removed_object_gone"] == "0"
                  and (r["tool"], r["check"]) in ARTIFACT_CHECKS)
        fix = sum(int(r["removed"]) for r in rem if r["removed_object_gone"] == "0") - art
        intro = sum(int(r["introduced"]) for r in si)
        intro_new = sum(int(r["introduced"]) for r in si if r["introduced_new_object"] != "0")
        n_rem = sum(int(r["removed"]) for r in rem)
        totals.update(base=len(base), surv=surv, rem=n_rem, dele=dele, fix=fix, art=art, intro=intro,
                      intro_new=intro_new)
        body.append(f"{SYSTEM_LABEL[s]} & {len(base)} & {pct(surv, len(base))} & {n_rem} & {dele} & {fix} & "
                    f"{art} & {intro} ({intro_new})\\\\")
    body.append("\\midrule")
    body.append(f"All & {totals['base']} & {pct(totals['surv'], totals['base'])} & {totals['rem']} & "
                f"{totals['dele']} & {totals['fix']} & {totals['art']} & {totals['intro']} ({totals['intro_new']})\\\\")
    tables["rq2"] = body
    m["NSysFullSurvival"] = str(sum(1 for s in systems if all(
        r["presence"][-1] == "1" for r in inst if r["repo"] == s and r["at_baseline"] == "1")))
    m["NSysAbove"] = str(sum(1 for s in systems if (lambda b: b and 100 * sum(r["presence"][-1] == "1" for r in b) / len(b) >= 85)(
        [r for r in inst if r["repo"] == s and r["at_baseline"] == "1"])))
    m["NSysWithFix"] = str(sum(1 for s in systems if any(
        r["repo"] == s and r["removed"] != "0" and r["removed_object_gone"] == "0"
        and (r["tool"], r["check"]) not in ARTIFACT_CHECKS for r in inst)))

    # Kaplan-Meier and cumulative incidence ends (3.9 years is the longest follow-up)
    for c in CATS:
        m[f"KmEnd{c.capitalize()}"] = f"{km_end('out/km_by_category.csv', c):.2f}"
    for c in ("security", "resource"):
        m[f"KmFixEnd{c.capitalize()}"] = f"{km_end('out/km_fix_by_category.csv', c):.2f}"
    cif = defaultdict(list)
    for r in rows("out/cif_by_category.csv"):
        cif[r["group"]].append(r)
    for c in CATS:
        m[f"CifFix{c.capitalize()}"] = f"{100 * float(cif[c][-1]['cif_fix']):.1f}\\%"
        m[f"CifDel{c.capitalize()}"] = f"{100 * float(cif[c][-1]['cif_deletion']):.1f}\\%"
    max_days = max(float(r["time_days"]) for r in rows("out/km_by_category.csv"))
    m["KmYears"] = f"{max_days / 365.25:.1f}"

    # --- Table V and RQ3: fixes per commit ---------------------------------------------------
    cand = [r for r in inst if r["removed"] != "0" and r["removed_object_gone"] == "0"]
    per_commit = defaultdict(lambda: {"n": 0, "checks": Counter(), "cats": Counter(), "repo": "", "class": ""})
    untraced = 0
    for r in cand:
        ts = fixed_trace.get(instance_key(r))
        if not ts:
            untraced += 1
            continue
        t = ts[0]
        sha = short_sha(t["commit_url"])
        pc = per_commit[(r["repo"], sha, t["classification"])]
        pc["n"] += int(r["removed"])
        pc["checks"][r["check"]] += 1
        pc["cats"][r["category"]] += int(r["removed"])
        pc["repo"] = r["repo"]
        pc["change"] = t["configuration_change"]
    m["NCandidateFixes"] = str(sum(int(r["removed"]) for r in cand))
    m["NUntracedFixes"] = str(untraced)
    real = {k: v for k, v in per_commit.items() if k[2] == "real_fix"}
    m["NFixCommits"] = str(len(real))
    ranked = sorted(real.items(), key=lambda kv: (-kv[1]["n"], kv[0]))
    m["NTopFourFixes"] = str(sum(v["n"] for _, v in ranked[:4]))
    m["NKpFixCommits"] = str(sum(1 for k in real if k[0] == "kube-prometheus"))
    m["NKpFixes"] = str(sum(v["n"] for k, v in real.items() if k[0] == "kube-prometheus"))
    m["NSingleFixCommits"] = str(sum(1 for v in real.values() if v["n"] == 1))
    m["NArtifactCommits"] = str(len({k[1] for k in per_commit if k[2] == "analyzer_artifact"}))
    body = []
    kp = [kv for kv in ranked if kv[0][0] == "kube-prometheus"]
    shown = [kv for kv in ranked if kv[0][0] != "kube-prometheus"]
    for (repo, sha, _), v in shown:
        chk = ", ".join(sorted({SMELL_LABEL.get(c, c) for c in v["checks"]}))
        cat = "/".join(sorted(v["cats"]))
        body.append(f"{SYSTEM_LABEL[repo]} & \\texttt{{{sha}}} & {v['n']} & {cat} & {chk}\\\\")
    if kp:
        n = sum(v["n"] for _, v in kp)
        chk = Counter()
        for _, v in kp:
            chk.update(v["checks"])
        cat = "/".join(sorted({c for _, v in kp for c in v["cats"]}))
        body.append(f"kube-prometheus & {len(kp)} commits & {n} & {cat} & "
                    + ", ".join(sorted({SMELL_LABEL.get(c, c) for c in chk})) + "\\\\")
    body.append("\\midrule")
    body.append(f"All & {len(real)} commits & {sum(v['n'] for v in real.values())} & & \\\\")
    tables["fixcommits"] = body

    # introductions on existing objects: traced?
    intro_trace = {trace_key(t): t for t in trace if t["transition"] == "introduced"}
    intro_exist = [r for r in inst if r["introduced"] != "0" and r["introduced_new_object"] == "0"]
    m["NIntroExisting"] = str(sum(int(r["introduced"]) for r in intro_exist))
    m["NIntroExistingTraced"] = str(sum(int(r["introduced"]) for r in intro_exist if instance_key(r) in intro_trace))
    side = Counter(short_sha(intro_trace[instance_key(r)]["commit_url"]) for r in intro_exist
                   if instance_key(r) in intro_trace
                   and intro_trace[instance_key(r)]["classification"] == "side_effect_of_fix")
    m["NIntroSideEffect"] = str(sum(side.values()))
    m["NIntroSideEffectCommits"] = str(len(side))
    m["NTraceRows"] = str(len(trace))
    m["NTracePersist"] = str(sum(t["transition"] == "persisted" for t in trace))
    n_fix = sum(int(r["removed"]) for r in cand if (r["tool"], r["check"]) not in ARTIFACT_CHECKS)
    m["PFixOfRemovals"] = pct(n_fix, sum(int(r["removed"]) for r in inst))

    # RQ1 overlap over every object kind. out/overlap_summary.csv (Table III) keeps only kinds that
    # kube-score analyzes; the pairs it drops (RBAC objects, ServiceMonitors) are kube-linter only.
    smell = [r for r in inst if r["category"] != "other"]
    tools = defaultdict(set)
    for r in smell:
        tools[(r["repo"], r["kind"], r["namespace"], r["name"], r["category"])].add(r["tool"])
    shown = sum(int(r["linter_only"]) + int(r["score_only"]) + int(r["both"]) for r in rows("out/overlap_summary.csv"))
    both = sum(len(t) == 2 for t in tools.values())
    m["OvAllKinds"], m["OvAllKindsDropped"] = str(len(tools)), str(len(tools) - shown)
    m["POvAllKinds"] = pct(both, len(tools))

    # Category test on object-category pairs without Flux (its one deletion drives the curves)
    sys.path.insert(0, str(ROOT / "scripts"))
    from report_numbers import chi_square, fmt_p
    for rule, label in (("any", "Any"), ("all", "All")):
        pairs = {}
        for r in smell:
            if r["presence"][0] == "1" and r["repo"] != "flux2":
                k = (r["repo"], r["kind"], r["namespace"], r["name"], r["category"])
                alive = r["presence"][-1] == "1"
                pairs[k] = (pairs.get(k, False) or alive) if rule == "any" else (pairs.get(k, True) and alive)
        x, pv, v, n = chi_square([(k[4], a) for k, a in pairs.items()])
        m[f"ChiNoFlux{label}"], m[f"ChiNoFlux{label}P"], m[f"ChiNoFlux{label}V"] = f"{x:.1f}", fmt_p(pv), f"{v:.2f}"
        m["ChiNoFluxN"] = str(n)
    draft = rows("results/rq3_rendered_traces_draft.csv")
    m["NDraftRows"] = str(len(draft))
    m["NDraftCommits"] = str(len({short_sha(r["commit_url"]) for r in draft}))
    recode = rows("data/rq3_recode_sheet.csv")
    m["NRecodeRows"] = str(len(recode))
    m["NRecodeFilled"] = str(sum(1 for r in recode if r["classification"].strip()))

    # check_rq3.py and deletion_commits.py
    out = run([sys.executable, "scripts/check_rq3.py"])
    mm = re.search(r"(\d+) transitions checked, (\d+) problems, (\d+) not in this out/", out)
    checked, problems, stored_only = map(int, mm.groups())
    m["RqChecked"], m["RqProblems"], m["RqStoredOnly"] = str(checked), str(problems), str(stored_only)
    m["RqPass"] = str(checked - stored_only - problems)
    out = run([sys.executable, "scripts/deletion_commits.py"])
    shas = re.findall(r"^\s+([0-9a-f]{7,})\s", out, re.M)
    m["NDeletionCommits"] = str(len(shas))
    m["DeletionCommitFlux"] = f"\\texttt{{{shas[0][:7]}}}"
    m["DeletionCommitServing"] = f"\\texttt{{{shas[1][:7]}}}"

    # render comparison
    for s, key in (("flux2", "Flux"), ("microservices-demo", "Msd")):
        m[f"Rc{key}Stored"] = changed[s]["stored"]["instances"]
        m[f"Rc{key}Rendered"] = changed[s]["rendered"]["instances"]
    m["RcSame"] = str(len(systems) - len(kustomize))

    # stored manifests (Milestone 3 data, tag milestone-3-data) against rendered (this commit)
    import io
    stored = list(csv.DictReader(io.StringIO(run(["git", "show", "milestone-3-data:out/instances.csv"]))))
    for name, data in (("Stored", lifecycle(stored)), ("Rendered", lifecycle(rows("out/instances.csv")))):
        m[f"{name}Inst"] = str(data["inst"])
        m[f"{name}Surv"] = pct(data["surv"], data["base"])
        m[f"{name}Gone"] = pct(data["gone"], data["rem"])
        m[f"{name}Fix"] = str(data["fix"])
        m[f"{name}GonePairs"] = str(data["gone_pairs"])
        m[f"{name}FixPairs"] = str(data["fix_pairs"])

    # category validation: every sheet against the map
    sheets = {"Llm": "results/category_validation_llm/category_agreement.json",
              "RaterOne": "results/category_validation_rater1/category_agreement.json",
              "MfRaterOne": "results/category_validation_m4/rater1_vs_map/category_agreement.json",
              "MfRaterTwo": "results/category_validation_m4/rater2_vs_map/category_agreement.json",
              "MfRaterThree": "results/category_validation_m4/rater3_vs_map/category_agreement.json"}
    kappas = []
    for key, path in sheets.items():
        agree, n, k = kappa(path)
        m[f"Kappa{key}"], m[f"Agree{key}"] = k, str(agree)
        kappas.append(float(k))
    m["KappaMin"], m["KappaMax"] = f"{min(kappas):.2f}", f"{max(kappas):.2f}"
    m["NSheets"] = str(len(sheets))
    # The AI-assisted sheets are not independent of the LLM rating: the closest agrees at this kappa.
    m["KappaSheetLlmMax"] = max(kappa(f"results/category_validation_m4/{r}_vs_llm/category_agreement.json")[2]
                                for r in ("rater1", "rater2", "rater3"))

    # category sensitivity: security fix rate under every sheet vs the best other category
    sens = rows("results/category_sensitivity.csv")
    by_sheet = defaultdict(dict)
    for r in sens:
        by_sheet[r["sheet"]][r["category"]] = (int(r["baseline"]), int(r["fixes"]))
    groups = {"Sheet": lambda n: not n.startswith("map_") and n != "current_map", "Move": lambda n: n.startswith("map_move_"),
              "Drop": lambda n: n.startswith("map_without_")}
    for gname, member in groups.items():
        sec_rates, other_rates = [], []
        names = [n for n in by_sheet if member(n) and "security" in by_sheet[n]]
        for n in names:
            b, f = by_sheet[n]["security"]
            sec_rates.append(f / b)
            other_rates += [by_sheet[n][c][1] / by_sheet[n][c][0]
                            for c in ("resource", "image", "hygiene") if c in by_sheet[n] and by_sheet[n][c][0]]
        m[f"Sens{gname}N"] = str(len(names))
        m[f"Sens{gname}SecMin"] = f"{100 * min(sec_rates):.1f}\\%"
        m[f"Sens{gname}OtherMax"] = f"{100 * max(other_rates):.1f}\\%"
    cur = by_sheet["current_map"]["security"]
    m["SensSecBase"], m["SensSecFix"] = str(cur[0]), str(cur[1])
    m["SensSecRate"] = f"{100 * cur[1] / cur[0]:.1f}\\%"

    # spot check
    spot = rows("data/spot_check.csv")
    m["NSpot"] = str(len(spot))
    m["NSpotConfirmed"] = str(sum(r["confirmed"].strip().lower() in ("yes", "1", "true", "y") for r in spot))

    if not skip_tests:
        # run() raises if any test fails. The count is not a report number: it depends on whether
        # the analyzers are installed (three tests skip without them).
        run([sys.executable, "-m", "pytest", "-q"])
    return m, tables


def km_figure(path_out):
    import matplotlib
    matplotlib.use("pdf")
    import matplotlib.pyplot as plt
    colour = {"security": "#C2410C", "resource": "#0369A1", "image": "#047857", "hygiene": "#7E22CE"}
    style = {"security": "-", "resource": "--", "image": "-.", "hygiene": ":"}
    plt.rcParams.update({"font.family": "serif", "font.size": 7, "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(3.45, 1.85))
    data = defaultdict(list)
    for r in rows("out/km_by_category.csv"):
        data[r["group"]].append((float(r["time_days"]) / 365.25, float(r["survival"])))
    for c in CATS:
        xs, ys = [0.0], [1.0]
        for x, y in data[c]:
            xs += [x, x]
            ys += [ys[-1], y]
        ax.plot(xs, ys, style[c], color=colour[c], linewidth=1.1, label=CAT_LABEL[c])
        ax.annotate(f"{ys[-1]:.2f}", (xs[-1], ys[-1]), xytext=(3, 0), textcoords="offset points",
                    va="center", fontsize=6, color="#333333")
    ax.set_xlabel("Years since the smell instance first appeared")
    ax.set_ylabel("Share still present")
    ax.set_ylim(0.5, 1.02)
    ax.set_xlim(0, max(x for c in CATS for x, _ in data[c]) + 0.45)
    ax.grid(axis="y", color="#DDDDDD", linewidth=0.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(frameon=False, fontsize=6, loc="lower left", ncol=2, handlelength=2.2)
    fig.tight_layout(pad=0.2)
    fig.savefig(path_out)
    plt.close(fig)


def systems_figure(path_out):
    """Fig. 2: share of each system's first-tag instances present at every tag, in two panels so the
    five systems that keep most of their smells do not overlap the two that lose many."""
    import matplotlib
    matplotlib.use("pdf")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    import matplotlib.ticker
    sys.path.insert(0, str(ROOT / "scripts"))
    from survival import series
    tags = defaultdict(list)
    for v in rows("data/versions.csv"):
        if v["valid"] == "1":
            tags[v["repo"]].append(v["tag"])
    when = {(r["repo"], r["tag"]): date.fromisoformat(r["minor_first_date"]) for r in rows("data/minor_dates.csv")}
    inst = rows("out/instances.csv")
    data = series(inst, tags)
    n_first = Counter(r["repo"] for r in inst if r["category"] != "other" and r["presence"][0] == "1")
    order = [r["name"] for r in json.loads((ROOT / "data/repos.json").read_text())["included"]]
    low = [s for s in order if s in data and min(v for _, v in data[s]) < 85]
    high = [s for s in order if s in data and s not in low]
    # Okabe-Ito colours (colour-blind safe), plus a distinct marker per system for print.
    colour = dict(zip(order, ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000"]))
    marker = dict(zip(order, ["o", "s", "^", "D", "v", "P", "X"]))
    plt.rcParams.update({"font.family": "serif", "font.size": 7, "pdf.fonttype": 42})
    fig, axes = plt.subplots(2, 1, figsize=(3.45, 2.9), sharex=True, gridspec_kw={"height_ratios": [1.15, 1]})
    for ax, group, ylim in ((axes[0], high, (70, 101)), (axes[1], low, (0, 105))):
        for s in group:
            xs = [when[(s, tags[s][i])] for i, _ in data[s]]
            ax.plot(xs, [v for _, v in data[s]], "-", color=colour[s], marker=marker[s], markersize=2.6,
                    linewidth=0.9, label=f"{SYSTEM_LABEL[s]} ({n_first[s]})")
        ax.set_ylim(*ylim)
        ax.grid(axis="y", color="#DDDDDD", linewidth=0.5)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.yaxis.set_major_formatter(matplotlib.ticker.FormatStrFormatter("%d"))
        ax.legend(frameon=False, fontsize=5.8, loc="lower left", ncol=2 if len(group) > 2 else 1,
                  handlelength=1.6, columnspacing=0.8, labelspacing=0.25, borderaxespad=0.2)
    axes[0].set_ylabel("Present (%)")
    axes[1].set_ylabel("Present (%)")
    axes[1].xaxis.set_major_locator(mdates.YearLocator())
    axes[1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    fig.tight_layout(pad=0.2, h_pad=0.4)
    fig.savefig(path_out)
    plt.close(fig)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--skip-tests", action="store_true", help="do not run the test suite first")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "scripts/report_numbers.py", "--out", str(args.out.resolve())],
                   cwd=ROOT, check=True, capture_output=True)
    m, tables = compute(skip_tests=args.skip_tests)
    lines = ["% Generated by scripts/final_numbers.py from the committed outputs. Do not edit."]
    lines += [f"\\newcommand{{{macro_name(k)}}}{{{v}}}" for k, v in m.items()]
    (args.out / "final.tex").write_text("\n".join(lines) + "\n")
    tdir = args.out / "final-tables"
    tdir.mkdir(exist_ok=True)
    for name, body in tables.items():
        (tdir / f"{name}.tex").write_text("% Generated by scripts/final_numbers.py. Do not edit.\n"
                                          + "\n".join(body) + "\n")
    km_figure(args.out / "km_category.pdf")
    systems_figure(args.out / "survival_systems.pdf")
    print(f"wrote final.tex ({len(m)} values), {len(tables)} tables, km_category.pdf and "
          f"survival_systems.pdf to {args.out}")


if __name__ == "__main__":
    main()
