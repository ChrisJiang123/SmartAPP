TASK ?= T01
PACK ?= gis
.PHONY: test-fast test say bench package run
test-fast test say bench package run:
	python tools/dev.py $@ $(TASK) $(PACK)
