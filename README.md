# kube-smell-tracker

Reproducibility package for *Tracking the Lifecycle of Kubernetes Configuration Smells Across
Versions* (ENGR 5570G, Group 4). It runs two static analyzers, kube-linter and kube-score, over
the Kubernetes manifests of seven open-source projects at every minor release since late 2022
(123 tags), follows each smell instance from tag to tag, and separates fixed smells from smells
whose object was deleted. The submitted version is the git tag `final-report`.

## What is in this package

| Item | Where |
|---|---|
| The report | [`milestones/final/final-report.pdf`](milestones/final/final-report.pdf) |
| Code and scripts | `kst/` (the pipeline), `scripts/` (collection, figures, checks, report numbers), `tests/` |
| Data | `raw/` (analyzer reports and object inventories for every tag), `out/` (tracked smell instances), `data/` (systems, tags, category map, RQ3 commit traces, spot check), `results/` (validation and sensitivity runs) |
| Versions of the systems studied | `data/versions.csv` (tag, commit SHA and commit date of all 123 tags) and `data/repos.json` (repositories, manifest paths, selection criteria, excluded candidates) |
| Dependencies | `requirements.txt` (Python packages), `tools/install.sh` (pinned kube-linter, kube-score and kubectl, checked by SHA-256), [Environment](#environment-used-for-the-committed-outputs) |
| How to reproduce the tables and figures | the next section |

## Reproduce the report's tables and figures

Every number, table and figure in the report comes from one script, run on the committed data.
It needs Python 3 (3.14.10 was used) and git, and the network only for `make clones`.

```bash
git clone https://github.com/Rohan-Muslekar/kube-smell-tracker.git && cd kube-smell-tracker
git checkout final-report
python3 -m pip install -r requirements.txt
make clones                                  # clones the 7 systems into work/ (git history only)
python3 -m kst                               # optional: rebuilds out/ from raw/; out/ does not change
python3 scripts/final_numbers.py --out gen   # writes every number, table and figure into gen/
```

`make clones` only clones; it does not rerun the analyzers or touch `raw/` and `out/`. The scripts
read git history from the clones (fix dates, deletion commits, the RQ3 checks).

`final_numbers.py` runs `scripts/report_numbers.py --out gen` first, then writes `gen/final.tex`
(the numbers in the text, one `\newcommand` each), `gen/final-tables/*.tex` (the table rows, readable
as plain text), `gen/km_category.pdf` and `gen/survival_systems.pdf`. It also runs
`scripts/check_rq3.py`, `scripts/deletion_commits.py` and the test suite, and reads the run on
unrendered files with `git show milestone-3-data:out/instances.csv`. The report uses these files
as they are, so no number in it is typed by hand.

| In the report | Generated file | Data it is computed from |
|---|---|---|
| Numbers in the text | `gen/numbers.tex`, `gen/final.tex` | `out/`, `data/`, `results/` |
| Fig. 1 (overview) | a diagram of the pipeline, drawn by hand | |
| Table I (systems) | `gen/final-tables/systems.tex` | `data/repos.json`, `data/minor_dates.csv`, `out/instances.csv`, `results/render_comparison.csv` |
| Table II (category map) | `gen/final-tables/catmap.tex` | `data/check_categories.csv` |
| Table III (RQ1) | `gen/final-tables/rq1.tex` | `out/instances.csv`, `out/overlap_summary.csv` |
| Fig. 2 (survival per system) | `gen/survival_systems.pdf` | `out/instances.csv`, `data/versions.csv`, `data/minor_dates.csv` |
| Table IV (RQ2) | `gen/final-tables/rq2.tex` | `out/instances.csv` |
| Fig. 3 (Kaplan-Meier by category) | `gen/km_category.pdf` | `out/km_by_category.csv` |
| Table V (RQ3 fix commits) | `gen/final-tables/fixcommits.tex` | `out/instances.csv`, `data/rq3_investigations.csv` |
| Table VI (reliability checks) | `gen/final.tex` | the rows below |
| Overlap over all object kinds, category test without Flux | `gen/final.tex` (`OvAllKinds*`, `ChiNoFlux*`) | `out/instances.csv` |
| Stored versus rendered manifests | `gen/final.tex` (`Stored*`, `Rendered*`, `Rc*`) | `out/instances.csv`, `milestone-3-data:out/instances.csv`, `results/render_comparison.csv` |
| Category sensitivity | `gen/final.tex` (`Sens*`) | `results/category_sensitivity.csv` (`scripts/category_sensitivity.py`) |
| Category agreement ($\kappa$) | `gen/final.tex` (`Kappa*`) | `results/category_validation_*/` (`python3 -m kst.category_validation`) |
| RQ3 trace checks | `gen/final.tex` (`Rq*`) | `data/rq3_investigations.csv`, `scripts/check_rq3.py` |

Checked on 2026-12-13 in a fresh clone of the repository: `make clones` (under a minute),
`python3 -m kst` (`out/` unchanged) and `scripts/final_numbers.py` (tests pass) produced
`gen/final.tex`, `gen/numbers.tex` and every table file byte for byte as used in the report.

## Recollect the data from scratch

This reruns the analyzers on every tag and rewrites `raw/` and `out/`. It needs Go, the network and
about twenty minutes.

```bash
./tools/install.sh          # builds the pinned analyzers and fetches the pinned kubectl into tools/bin
make all                    # clones repos into work/, runs both analyzers, writes raw/ and out/
python3 -m pytest           # unit and pipeline tests
```

`make all` runs `./scripts/collect.sh` and then `python3 -m kst`. Re-running only the analysis on
the committed `raw/` needs no network: `python3 -m kst`. These scripts produce the intermediate
results that `final_numbers.py` reads; they need the clones in `work/`:

```bash
python3 scripts/minor_dates.py   # data/minor_dates.csv: the x.y.0 date of each study tag's minor
python3 scripts/survival.py      # results/survival.csv: survival per system over time
python3 scripts/check_rq3.py     # every traced commit lies between the two tags of its transition
python3 scripts/deletion_commits.py  # the commits that delete manifest files where objects are deleted
python3 scripts/category_sensitivity.py  # results/category_sensitivity.csv
python3 scripts/report_numbers.py --out DIR  # numbers and tables shared with final_numbers.py
```

`report_numbers.py` reads an earlier rendering check from commit 1e314b0 (PR #15) with `git show`.
The tag `render-check-m3` points to that commit, so a fresh clone already has it.

## Continuous integration

The workflow in `.github/workflows/ci.yml` runs automatically on pushes
and pull requests.

It:
- Runs the test suite and reports skipped-test reasons.
- Regenerates analysis tables from the committed raw data.
- Verifies that generated files match the committed `out/` directory.
- Uploads generated tables as the `analysis-results` artifact.

CI does not recollect data or install the external analyzers.
Full reproduction remains available through the commands above.

To run the same validation locally:

```bash
python3 -m pytest -q -rs
python3 -m kst --out /tmp/kube-smell-ci-check
diff -ru out /tmp/kube-smell-ci-check
```

Download generated outputs from the completed workflow run under
**Actions → Artifacts → analysis-results**.

## Results

[`results/`](results/) has screenshots of the results with a short explanation of each
([results/README.md](results/README.md)) and every command used to produce them
([results/commands.md](results/commands.md)). `python3 scripts/summary.py` prints the headline
numbers.

The committed outputs were checked against a fresh clone of this repository: after
`./tools/install.sh && make all`, `out/` and `data/versions.csv` were byte-identical. The raw
analyzer files differed in kube-linter's run timestamp (`Summary.CheckEndTime`) and the order in
which kube-score lists checks. None of the outputs depend on either.

This was repeated for the 123-tag data on 2026-11-08: a fresh clone of commit `25108f5` (the
merge of #16) on Fedora 44 recollected every tag in 17 minutes. `out/` and `data/versions.csv`
were byte-identical and all 103 tests passed. All 123 kube-linter files differed only in
`CheckEndTime`, and all 121 kube-score files that differed were identical after sorting objects
and checks.

A second fresh clone on Ubuntu under WSL also left `out/` unchanged, but showed more raw
differences; see [docs/reproduction.md](docs/reproduction.md). Thirty entries in
`raw/skipped_files.txt` depend on how git checks out symlinks (see Known limitations). Some
kube-linter `dangling-servicemonitor` reports for kube-prometheus v0.12.0 still need comparing.

## Environment used for the committed outputs

| Item | Version |
|---|---|
| OS | Fedora Linux 44, kernel 6.19.10 |
| Go (builds the analyzers) | go1.26.9 |
| kube-linter | v0.8.3 (`go install golang.stackrox.io/kube-linter/cmd/kube-linter@v0.8.3`), run with `--add-all-built-in` and the pinned `--config tools/kube-linter.yaml` (so a `.kube-linter.yaml` inside an analyzed repo is never read) |
| kube-score | v1.20.0 (`go install github.com/zegl/kube-score/cmd/kube-score@v1.20.0`) |
| Python | 3.14.10 (3.14.8 for the Milestone 3 runs); the analysis (`python3 -m kst`) uses the standard library only, `RENDER=1` needs PyYAML 6.0.3, tests need pytest 9.1.1 |
| kubectl | v1.36.2 with kustomize v5.8.1, for rendering (`RENDER=1`, the default); `tools/install.sh` downloads it into `tools/bin` and checks its SHA-256 |
| git / jq / bash | 2.56.0 / 1.8.1 / 5.3.9 |
| matplotlib | 3.11.2, for the figures (`scripts/survival.py`, `scripts/final_numbers.py`) |

Both analyzers report `development` from their `version` subcommand when built with
`go install`. `tools/install.sh` prints the module version from `go version -m` instead.

## Study systems

`data/repos.json` lists each included repository: URL, manifest path(s), the tags (`tags`),
the five Milestone 2 tags (`tags_milestone2`), and the reason for inclusion. Excluded candidates are listed with the reason.

Selection criteria:
1. The repository ships plain Kubernetes YAML in the repository, not only Helm charts or release assets.
2. It has commits in the last six months and at least 500 stars.
3. It has at least five release tags spanning at least 12 months.

The tags are the latest patch of **every** minor release first released since 2022-10-22,
ignoring tags dated after 2026-10-22, so the list does not move when a project publishes a new
patch. Where Milestone 2 sampled a minor, its tag is kept. To regenerate one repo's list:

```bash
python3 -m kst.select_tags work/<repo> 2022-10-22 --all --until 2026-10-22 --keep <tags_milestone2...>
```

| Repository (`data/` name) | Name in the report | Tags |
|---|---|---|
| microservices-demo | Online Boutique | 6 |
| kube-prometheus | kube-prometheus | 8 |
| argo-cd | Argo CD | 16 |
| flux2 | Flux | 16 |
| istio | Bookinfo (Istio's sample application) | 16 |
| serving | Knative Serving | 15 |
| pipeline | Tekton Pipelines | 46 |

Milestone 2 used the latest patch of five minor releases, evenly spaced over the same minors
(`python3 -m kst.select_tags work/<repo> 2022-10-22`). Its data and outputs are preserved at the
git tag `milestone-2-data`. `data/repos.json` is the record of the tags used. The commit SHA of every tag is in
`data/versions.csv`.

## Pipeline

1. **Collect** (`scripts/collect.sh`) does the following for each repo and tag:
   - checks out the tag
   - discovers Kubernetes YAML files under the configured manifest paths. By default (`RENDER=1`), Kustomize configurations are rendered before linting. Consumed source files and unreferenced YAML files inside successfully rendered Kustomization directories are excluded from separate analysis. With `RENDER=0`, the previous plain-manifest collection behavior is used. Skipped files and their reasons are logged to `raw/skipped_files.txt`.
   - lists the objects defined in the kept files (`raw/objects/`)
   - runs both analyzers (`scripts/analyze.sh`, writing `raw/kube-linter/`, `raw/kube-score/`)
   - lints each file alone to find files kube-linter cannot load (unparseable YAML, `kind: List`), which it otherwise skips silently, and logs them to `raw/load_failures.tsv`

   A tag is invalid when either analyzer's stdout is empty or not a JSON array or object (`kst/validate.py`; kube-score prints nothing when it crashes), or when no manifests remain. Invalid tags are left out of tracking, so a crashed run does not look like removed smells. All 123 tags are valid.

**Kustomize rendering (enabled by default, `RENDER=1`):**

Collection renders top-level Kustomize configurations using `kubectl kustomize` by default. Rendered manifests are saved under `work/rendered/<repo>__<tag>/` and included in the analysis pipeline.

Source YAML files consumed by a successfully rendered Kustomization are excluded from separate linting to avoid double counting. Unreferenced YAML files inside successfully rendered Kustomization directories are also excluded.

Skipped files and their reasons are recorded in `raw/skipped_files.txt`, including `consumed by a kustomization` and `not referenced by kustomization`.

If rendering fails, the error is recorded in `raw/skipped_files.txt` and the affected version is marked invalid to prevent incomplete results from entering lifecycle tracking.

Set `RENDER=0` to disable rendering and use the previous collection behavior, for example: `RENDER=0 make collect`.

Collection with rendering requires `kubectl` and PyYAML 6.0.3. Offline analysis with `python3 -m kst` uses only the Python standard library.

2. **Normalize** (`kst/normalize.py`) produces one finding per analyzer report:
   - kube-score checks count when graded below 10 and not skipped
   - file paths are made relative to the repo root
   - each check is mapped to a category through `data/check_categories.csv`, which covers every check seen and gives a rationale for each one
   - categories: security, resource (resource and reliability), image (image and supply chain), hygiene, other (style, opinionated defaults and kube-linter's example ownership policies; left out of the smell analysis)
   - cluster-scoped kinds (ClusterRole, CustomResourceDefinition, ...) always get an empty namespace, as Kubernetes ignores one there
3. **Track** (`kst/track.py`) follows each instance across tags.
   - **Identity:** the instance key is `(repo, tool, kind, namespace, name, check)`. The file path is not part of it, so moving an object to another file keeps its history.
   - **Labels:** for each pair of consecutive tags, an instance is persisted, introduced, removed or reappeared (present again after an earlier removal).
    - **Removals:** a removal counts as `removed_object_gone` when the object itself no longer exists, and as a candidate fix otherwise. Manual inspection is needed to rule out analyzer artifacts.
   - **Introductions:** an introduction counts as `introduced_new_object` when it arrived together with a new object.
4. **Overlap** (`kst/overlap.py`) compares the two analyzers before any de-duplication, on the object kinds that kube-score scores. Each (repo, kind, namespace, name, category) counts once over all tags; it is "both" when both tools flagged that object in that category at some sampled tag, not necessarily the same tag or the same check.

## Outputs (`out/`)

| File | Columns |
|---|---|
| `findings.csv` | repo, version, tool, check, category, kind, namespace, name, file, dup_count (identical reports in one tag, e.g. one per container) |
| `prevalence.csv` | repo, version, tool, category, findings (reports), instances (distinct keys) |
| `instances.csv` | one row per instance: key fields, category, presence (one character per tag, e.g. `11100` over five tags), at_baseline, introduced, persisted, removed, reappeared, removed_object_gone, introduced_new_object, probable_rename (1 when the instance belongs to a candidate rename; histories are never merged, see [docs/tracking_limitations.md](docs/tracking_limitations.md)) |
| `transitions_summary.csv` | the instance counts summed per tool and category |
| `transitions_by_repo.csv` | the same per repo, tool and category |
| `overlap_summary.csv` | category, linter_only, score_only, both (distinct object-category pairs) |
| `unmapped_checks.txt` | checks missing from the category map; must be empty, otherwise `python3 -m kst` exits non-zero |
| `km_by_category.csv`, `km_by_system.csv` | Kaplan–Meier curve points (group, time_days, at_risk, events, censored, survival); the event is the first removal of any kind, instances present at the last tag are censored (`kst/survival_km.py`) |
| `km_fix_by_category.csv`, `km_fix_by_system.csv` | the same with a fix as the event: removals by object deletion and the kube-score gRPC-probe artifact are censored where they happen |
| `cif_by_category.csv` | cumulative incidence per category with fix and deletion as competing events (Aalen-Johansen); the gRPC-probe artifact is censored |

`data/spot_check.csv` holds the manual check of 20 instances. They are drawn by
`scripts/sample_spot_check.py` with seed 5570: 5 each of persisted, fixed, object deleted and
introduced. Each was confirmed or rejected by reading the YAML at both tags, with the cause noted.

## Known limitations

- Kustomize configurations are rendered (`RENDER=1`, the default since PR #28), so patch fragments are no longer linted as objects. Helm charts and generated manifests (kube-prometheus jsonnet output is committed YAML, so it is linted as is) are not rendered. The stored-manifest data used up to Milestone 3 is tagged `milestone-3-data`, and the Milestone 3 rendering check is tagged `render-check-m3` (PR #15, closed unmerged).
- A renamed object appears as one removal plus one introduction. `probable_rename` flags candidate pairs (same kind, same set of checks) but does not merge them. The spot-check found no renames.
- The object inventory (`kst/inventory.py`) reads the top level of each YAML document without a full YAML parser. Objects inside a `kind: List` are not listed. The inventory matched every object either analyzer reported.
- kube-score scores only workload-related kinds (it never scores RBAC objects), so the overlap table is limited to the kinds it scores.
- Files kube-linter cannot load are logged, not analyzed (`raw/load_failures.tsv`). If a file failed at one tag and loaded at the next, its smells would look introduced or removed; in the committed data every such file fails at every tag where it exists. A multi-document file where only some documents fail to parse is not detected.
- Instance counts are per tool: a problem both tools flag is two instances.
- Manifests stored as git symlinks are not analyzed. In Knative serving, six files per tag under `config/core` (five CRDs and the `network` ConfigMap) link into `vendor/`. With real symlinks, `find -type f` skips them silently; with `core.symlinks=false`, git writes them as small text files that are logged in `raw/skipped_files.txt` as not Kubernetes objects. Either way no smells are counted for them, so `out/` does not change, but the skipped-file log depends on the machine.

### Lifecycle tracking and category validation

Yasaminzahra's task documentation: [tracking review and limitations](docs/tracking_limitations.md)
and [independent two-rater category validation](docs/category_validation.md).
The latter covers generating the rating sheets, agreement calculation and
the disagreement/adjudication procedure. Current status of the ratings:
[results/category_validation_status.md](results/category_validation_status.md).
