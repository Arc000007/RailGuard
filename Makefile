build-Journey build-Check build-Notify:
	mkdir -p "$(ARTIFACTS_DIR)/backend"
	cp backend/__init__.py backend/api.py backend/mongo.py backend/risk.py backend/monitor.py backend/notify.py "$(ARTIFACTS_DIR)/backend/"

	python3 -m pip install --disable-pip-version-check --only-binary=:all: --platform manylinux2014_x86_64 --python-version 313 --implementation cp --abi cp313 --target "$(ARTIFACTS_DIR)" -r requirements.txt

build-Inference:
	mkdir -p "$(ARTIFACTS_DIR)/backend"
	cp backend/__init__.py backend/inference.py backend/winter.py backend/locations.json backend/api.py backend/mongo.py backend/monitor.py backend/risk.py backend/live.py backend/shortfall.py backend/india.zip "$(ARTIFACTS_DIR)/backend/"
