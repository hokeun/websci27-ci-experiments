PYTHON ?= python3
OUTPUT ?= build/reviewer

.PHONY: reproduce replay-rmnp replay-neon
reproduce:
	$(PYTHON) scripts/reproduce.py --output "$(OUTPUT)"

replay-rmnp:
	@test -n "$(RMNP_ZIP)" || { echo "Set RMNP_ZIP to the expanded July 2020 RMNP portal ZIP."; exit 2; }
	$(PYTHON) experiments/v2-source-checks/rmnp-portal/check.py --zip "$(RMNP_ZIP)"

replay-neon:
	@test -n "$(DATA_DIR)" || { echo "Set DATA_DIR to the directory containing both authenticated portal ZIPs."; exit 2; }
	$(PYTHON) experiments/v3-portal-replay/neon-portal/check.py --data-dir "$(DATA_DIR)" --output "build/neon-portal/verified.json"
