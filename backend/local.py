"""Local dashboard with MongoDB watches. Requires the integration environment."""

import os
import runpy
import ssl

if __name__ == "__main__":
    if not ssl.get_default_verify_paths().cafile:
        import certifi

        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    os.environ["RAILGUARD_WATCH"] = "1"
    os.environ.setdefault("RAILGUARD_SAM", "winter")
    runpy.run_module("backend.dashboard", run_name="__main__")
