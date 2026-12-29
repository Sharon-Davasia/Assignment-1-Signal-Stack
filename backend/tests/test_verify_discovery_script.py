"""Tests of isolated verification-script guards; no real network or company data."""
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / 'scripts' / 'verify_discovery.py'


def test_refuses_existing_unmarked_database(tmp_path):
    db = tmp_path / 'existing.db'
    db.write_bytes(b'TEST user data; do not touch')
    result = subprocess.run([sys.executable, str(SCRIPT), '--db', str(db), '--name', 'TEST',
                             '--website', 'https://public.test', '--run'], capture_output=True, text=True)
    assert result.returncode != 0
    assert 'without the dedicated verification marker' in result.stderr
    assert db.read_bytes() == b'TEST user data; do not touch'
    assert not (tmp_path / 'existing.db.discovery-verification').exists()


def test_help_does_not_require_network_or_database():
    result = subprocess.run([sys.executable, str(SCRIPT), '--help'], capture_output=True, text=True)
    assert result.returncode == 0
    assert '--db' in result.stdout and '--run' in result.stdout
