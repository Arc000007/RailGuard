build-Journey build-Check build-Notify:
	mkdir -p "$(ARTIFACTS_DIR)/backend"
	cp backend/*.py "$(ARTIFACTS_DIR)/backend/"
