PYTHON ?= python3
.NOTPARALLEL:
.PHONY: check audit reproduce verify source

check:
	$(PYTHON) -m unittest discover -s tests -v
audit:
	$(PYTHON) -m src.audit_derived
reproduce:
	$(PYTHON) -m src.reproduce
verify:
	$(PYTHON) -c "from src.audit_derived import audit; from src.reproduce import verify_results; audit(); verify_results()"
source:
	$(PYTHON) -m src.acquire $(if $(SOURCE_ARCHIVE),--archive "$(SOURCE_ARCHIVE)",)
	$(PYTHON) -m src.build_frame
	$(PYTHON) -m src.draw_sample
	$(PYTHON) -m src.audit_derived
