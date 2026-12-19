build-Journey build-Check build-Notify:
	mkdir -p "$(ARTIFACTS_DIR)/backend"
	cp backend/*.py backend/shortfall.json "$(ARTIFACTS_DIR)/backend/"
