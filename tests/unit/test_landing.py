import json
import runpy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


NOTEBOOK = Path(__file__).resolve().parents[2] / "src" / "land_files.py"
LANDING = "/Volumes/catalog/bronze/landing"


class FakeFiles:
    def __init__(self):
        self.files = {}

    def mkdirs(self, directory):
        pass

    def ls(self, directory):
        return [
            SimpleNamespace(name=path.rsplit("/", 1)[1])
            for path in self.files
            if path.rsplit("/", 1)[0] == directory
        ]

    def put(self, path, payload, overwrite):
        assert not overwrite
        assert path not in self.files
        self.files[path] = [json.loads(line) for line in payload.splitlines()]


def run_batch(files, batch):
    widgets = Mock()
    widgets.get.side_effect = {"landing": LANDING, "batch": batch}.__getitem__
    runpy.run_path(str(NOTEBOOK), init_globals={"dbutils": SimpleNamespace(fs=files, widgets=widgets)})


def test_two_batches_and_retry(monkeypatch):
    from io import BytesIO

    files = FakeFiles()
    response = BytesIO(b'{"NfipResidentialPenetrationRates":[{"fipsCode":"48201"}]}')
    fetch = Mock(return_value=response)
    monkeypatch.setattr("urllib.request.urlopen", fetch)
    run_batch(files, "1")
    run_batch(files, "2")
    run_batch(files, "2")
    fetch.assert_called_once()
    assert len(files.files[f"{LANDING}/policies/001.jsonl"]) == 2
    events = files.files[f"{LANDING}/policies/002.jsonl"]
    assert len(events) == 5
    assert any(event["op"] == "DELETE" for event in events)
    assert any(not event["policy_id"].strip() for event in events)
    assert [event["sequence"] for event in events if event["policy_id"] == "P100"] == [30, 20]


def test_batch_two_requires_batch_one(monkeypatch):
    files = FakeFiles()
    files.files[f"{LANDING}/nfip/reference.jsonl"] = [{"fipsCode": "48201"}]
    fetch = Mock()
    monkeypatch.setattr("urllib.request.urlopen", fetch)
    with pytest.raises(ValueError, match="Run batch 1"):
        run_batch(files, "2")
    fetch.assert_not_called()
    assert f"{LANDING}/policies/002.jsonl" not in files.files
