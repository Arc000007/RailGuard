build-Journey build-Check build-Notify:
	mkdir -p "$(ARTIFACTS_DIR)/backend"
	cp backend/__init__.py backend/api.py backend/risk.py backend/monitor.py backend/notify.py "$(ARTIFACTS_DIR)/backend/"

build-Inference:
	mkdir -p "$(ARTIFACTS_DIR)/backend"
	cp backend/__init__.py backend/inference.py backend/api.py backend/monitor.py backend/risk.py backend/live.py backend/shortfall.py backend/india.zip "$(ARTIFACTS_DIR)/backend/"
