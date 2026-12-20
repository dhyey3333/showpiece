import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "dev" / "fixtures"


@pytest.fixture
def deck_spec():
    """The test deck that uses every layout (fake company, fake people, generated pictures)."""
    return json.loads((FIX / "all-layouts.json").read_text(encoding="utf-8"))
