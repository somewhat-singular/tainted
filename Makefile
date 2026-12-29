# Tainted: trajectory viewer. "make" lists the commands. Needs uv; "check" and "figures" also need Google Chrome on macOS.
SITE ?= ../somewhat-singular.github.io

.PHONY: help data run examples figures frozen preview check site clean

help:
	@echo "make data      download the example sessions (about 60 MB)"
	@echo "make run       start the viewer at http://127.0.0.1:8765"
	@echo "make figures   rebuild the article figures"
	@echo "make examples  choose the most and least tainted sessions again (rewrites examples.json)"
	@echo "make frozen    build the static version in build/frozen"
	@echo "make preview   build it, then serve it at http://127.0.0.1:8766"
	@echo "make check     build it, then test it"
	@echo "make site      test it, then copy it to $(SITE)/tainted (no commit, no push)"
	@echo "make clean     delete build/"

data:
	sh data/fetch_data.sh

run:
	uv run app/server.py

figures: data
	uv run make_figures.py

examples: data
	uv run freeze.py examples

frozen: data
	uv run freeze.py build

preview: frozen
	uv run python -m http.server 8766 --bind 127.0.0.1 --directory build/frozen

check: frozen
	uv run freeze.py check

site: check
	@test -d "$(SITE)/.git" || { echo "Not a Git repository: $(SITE)"; exit 1; }
	mkdir -p "$(SITE)/tainted"
	rsync -a --delete build/frozen/ "$(SITE)/tainted/"
	@echo "Copied to $(SITE)/tainted. Review it, then commit and push by hand."

clean:
	rm -rf build
