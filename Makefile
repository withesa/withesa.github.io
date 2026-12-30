PORT ?= 8000

.PHONY: build start clean new

build:
	python3 scripts/build.py

start: build
	python3 -m http.server $(PORT) -d _site

clean:
	rm -rf _site

# make new CAT=python/django NAME=orm-tips [TITLE="ORM tips"] [DESC="..."]
new:
	@python3 scripts/new.py "$(CAT)" "$(NAME)" "$(TITLE)" "$(DESC)"
