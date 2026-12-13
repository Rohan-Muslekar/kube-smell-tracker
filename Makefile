.PHONY: tools clones collect analyze test all

tools:
	./tools/install.sh

# Clone the studied systems into work/ without running anything else. Scripts that read git history
# (fix dates, deletion commits, check_rq3.py) need the clones; raw/ and out/ stay as committed.
clones:
	mkdir -p work
	python3 -c 'import json; [print(r["name"], r["url"]) for r in json.load(open("data/repos.json"))["included"]]' | \
	while read -r name url; do \
	  [ -d "work/$$name/.git" ] || git clone -q --filter=blob:none --no-checkout "$$url" "work/$$name"; \
	done

collect:
	RENDER=$${RENDER:-1} ./scripts/collect.sh

analyze:
	python3 -m kst

test:
	python3 -m pytest -q

all: collect analyze
