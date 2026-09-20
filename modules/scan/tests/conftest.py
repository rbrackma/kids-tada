from pathlib import Path

import pytest

from app.config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    out = tmp_path / "scans"
    out.mkdir()
    return Settings.from_env(
        {
            "SCAN_OUTPUT_DIR": str(out),
            "SCAN_HEARTBEAT_FILE": str(tmp_path / "heartbeat"),
            "SCAN_OCR": "false",
        }
    )
