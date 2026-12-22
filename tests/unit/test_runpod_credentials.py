"""E03-REQ-31: the RunPod key comes only from RUNPOD_API_KEY (env or git-ignored .env)."""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pytest

from substituterank.compute import runpod
from substituterank.compute.guard import GuardError, load_runpod_config, load_runpod_key
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.unit
KEY = "rp_test_FAKE0000"


def test_key_from_env_only(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("RUNPOD_API_KEY", KEY)
    assert load_runpod_key(tmp_path / "missing.env") == KEY                         # (a)
    monkeypatch.delenv("RUNPOD_API_KEY")
    with pytest.raises(GuardError, match="RUNPOD_API_KEY not set"):                # (b)
        load_runpod_key(tmp_path / "missing.env")
    config = tmp_path / "runpod.yaml"
    config.write_text("runpod:\n  account_confirmed: D-022\n  api_key: x\n")
    with pytest.raises(GuardError, match="api_key"):
        load_runpod_config(config)
    done = subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=REPO_ROOT, check=False)
    assert done.returncode == 0
    load_runpod_config(REPO_ROOT / "configs" / "runpod.yaml")                       # the tracked config holds no key


def test_key_read_from_dotenv_when_env_unset(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("RUNPOD_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text(f"# comment\nKAGGLE_API_KEY=other\nexport RUNPOD_API_KEY='{KEY}'\n")
    assert load_runpod_key(env) == KEY


def test_graphql_sends_bearer_header_and_hides_key(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["auth"], seen["body"] = request.get_header("Authorization"), json.loads(request.data)
        return io.BytesIO(json.dumps({"data": {"myself": {"clientBalance": 1}}}).encode())

    monkeypatch.setattr(runpod.urllib.request, "urlopen", fake_urlopen)
    gql = runpod.GraphQL(KEY)
    assert gql("query { myself { clientBalance } }") == {"myself": {"clientBalance": 1}}
    assert seen["auth"] == f"Bearer {KEY}" and KEY not in repr(gql)
    monkeypatch.setattr(runpod.urllib.request, "urlopen",
                        lambda r, timeout: io.BytesIO(b'{"errors": [{"message": "bad input"}]}'))
    with pytest.raises(runpod.RunPodError, match="bad input"):
        gql("query { x }")


def test_graphql_literal_renders_enums_and_strings():
    spec = {"cloudType": runpod.Enum("COMMUNITY"), "gpuCount": 1, "startSsh": True,
            "env": [{"key": "PUBLIC_KEY", "value": 'ssh-ed25519 A"B'}]}
    assert runpod.literal(spec) == ('{cloudType: COMMUNITY, gpuCount: 1, startSsh: true, '
                                    'env: [{key: "PUBLIC_KEY", value: "ssh-ed25519 A\\"B"}]}')
