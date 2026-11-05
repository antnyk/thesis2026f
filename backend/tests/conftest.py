import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# backend/ on the path, so "from app.main import app" works wherever pytest is started
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import app
from app.predictor import latest_model

@pytest.fixture(scope="session")
def client():
    # The model is not in git (125 MB), without one the API tests are skipped instead of failing
    if not os.environ.get("MODEL_PATH"):
        try:
            latest_model()
        except FileNotFoundError:
            pytest.skip("no trained model in models/ and no MODEL_PATH")
    # "with" runs the lifespan, so the model is loaded once for all tests
    with TestClient(app) as c:
        yield c
