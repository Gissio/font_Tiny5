SOURCES=$(shell python3 scripts/read-config.py --sources )
FAMILY=$(shell python3 scripts/read-config.py --family )
DRAWBOT_SCRIPTS=$(shell ls documentation/*.py)
DRAWBOT_OUTPUT=$(shell ls documentation/*.py | sed 's/\.py/.png/g')

sources/Tiny5.bdf: venv sources/Tiny5.kbitx
	. venv/bin/activate; python3 scripts/kbitx2bdf.py "sources/Tiny5.kbitx" "sources/Tiny5.bdf"

sources/Tiny5Duo.bdf: venv sources/Tiny5Duo.kbitx
	. venv/bin/activate; python3 scripts/kbitx2bdf.py "sources/Tiny5Duo.kbitx" "sources/Tiny5Duo.bdf"

sources/Tiny5-anchors.yaml: venv sources/Tiny5.kbitx sources/Tiny5-anchor-overrides.yaml scripts/build-anchors.py
	. venv/bin/activate; python3 scripts/build-anchors.py "sources/Tiny5.kbitx" "sources/Tiny5-anchor-overrides.yaml" "sources/Tiny5-anchors.yaml" --test "tests/Tiny5-anchor-test.txt" --family "Tiny5"

sources/Tiny5.designspace: venv sources/Tiny5.bdf sources/Tiny5-build-config.yaml sources/Tiny5-anchors.yaml
	. venv/bin/activate; python3 -m scripts.bdf2ufo.cli -v -c "sources/Tiny5-build-config.yaml" -c "sources/Tiny5-anchors.yaml" "sources/Tiny5.bdf" "sources"

sources/Tiny5Duo-anchors.yaml: venv sources/Tiny5Duo.kbitx sources/Tiny5Duo-anchor-overrides.yaml scripts/build-anchors.py
	. venv/bin/activate; python3 scripts/build-anchors.py "sources/Tiny5Duo.kbitx" "sources/Tiny5Duo-anchor-overrides.yaml" "sources/Tiny5Duo-anchors.yaml" --test "tests/Tiny5Duo-anchor-test.txt" --family "Tiny5 Duo"

sources/Tiny5Duo.designspace: venv sources/Tiny5Duo.bdf sources/Tiny5Duo-build-config.yaml sources/Tiny5Duo-anchors.yaml
	. venv/bin/activate; python3 -m scripts.bdf2ufo.cli -v -c "sources/Tiny5Duo-build-config.yaml" -c "sources/Tiny5Duo-anchors.yaml" "sources/Tiny5Duo.bdf" "sources"

index.html: venv build.stamp scripts/update-index.py
	. venv/bin/activate; python3 scripts/update-index.py index.html --family "Tiny5" "fonts/variable/Tiny5[BLED,JITT,ROND,wdth,wght].ttf" "fonts/variable/Tiny5-Italic[BLED,JITT,ROND,wdth,wght].ttf" --family "Tiny5 Duo" "fonts/variable/Tiny5Duo[BLED,JITT,ROND,wdth,wght].ttf" "fonts/variable/Tiny5Duo-Italic[BLED,JITT,ROND,wdth,wght].ttf"

help:
	@echo "###"
	@echo "# Build targets for $(FAMILY)"
	@echo "###"
	@echo
	@echo "  make build:  Builds the fonts and places them in the fonts/ directory"
	@echo "  make test:   Tests the fonts with fontspector"
	@echo "  make proof:  Creates HTML proof documents in the proof/ directory"
	@echo "  make images: Creates PNG specimen images in the documentation/ directory"
	@echo

build: build.stamp index.html

venv: venv/touchfile

customize: venv
	. venv/bin/activate; python3 scripts/customize.py

build.stamp: venv sources/config.yaml sources/Tiny5.designspace sources/Tiny5Duo.designspace
	rm -rf fonts
	(for config in sources/config*.yaml; do . venv/bin/activate; gftools builder $$config; done)  && touch build.stamp
	mkdir -p fonts/bdf && cp sources/*.bdf fonts/bdf/

venv/touchfile: requirements.txt requirements.in
	test -d venv || python3 -m venv venv
	. venv/bin/activate; pip install -Ur requirements.txt
	touch venv/touchfile

test: build.stamp
	which fontspector || (echo "fontspector not found. Please install it with 'cargo install fontspector'." && exit 1)
	TOCHECK=$$(find fonts/variable -type f 2>/dev/null); if [ -z "$$TOCHECK" ]; then TOCHECK=$$(find fonts/ttf -type f 2>/dev/null); fi ; mkdir -p out/ out/fontspector; fontspector --profile googlefonts -l warn --full-lists --succinct --html out/fontspector/fontspector-report.html --ghmarkdown out/fontspector/fontspector-report.md --badges out/badges $$TOCHECK  || echo '::warning file=sources/config.yaml,title=fontspector failures::The fontspector QA check reported errors in your font. Please check the generated report.'

proof: venv build.stamp
	TOCHECK=$$(find fonts/variable -type f 2>/dev/null); if [ -z "$$TOCHECK" ]; then TOCHECK=$$(find fonts/ttf -type f 2>/dev/null); fi ; . venv/bin/activate; mkdir -p out/ out/proof; diffenator2 proof $$TOCHECK -o out/proof

images: venv $(DRAWBOT_OUTPUT)

%.png: %.py build.stamp
	. venv/bin/activate; python3 $< --output $@

clean:
	rm -rf venv
	rm -rf sources/*.ufo
	rm -rf sources/*.designspace
	rm -rf sources/instance_ufos
	rm -rf fonts
	find . -name "*.pyc" -delete

update-project-template:
	npx update-template https://github.com/googlefonts/googlefonts-project-template/

update: venv
	venv/bin/pip install --upgrade pip-tools
	# See https://pip-tools.readthedocs.io/en/latest/#a-note-on-resolvers for
	# the `--resolver` flag below.
	venv/bin/pip-compile --upgrade --verbose --resolver=backtracking requirements.in
	venv/bin/pip-sync requirements.txt

	git commit -m "Update requirements" requirements.txt
	git push
