"""Tests use a dummy database configuration and never require a live MySQL server."""
import os

os.environ["DB_NAME"] = "test"
os.environ["DB_USER"] = "test"
os.environ["DB_PASSWORD"] = "test"
