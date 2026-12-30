PORT ?= 8000

.PHONY: build start clean

build:
	python3 scripts/build.py

start: build
	python3 -m http.server $(PORT) -d _site

clean:
	rm -rf _site
