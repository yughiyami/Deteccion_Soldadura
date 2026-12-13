"""The api image is built without `.git`, so compose must pass the commit in."""
from pathlib import Path

import yaml

COMPOSE = Path(__file__).resolve().parents[2] / "docker-compose.yml"


def test_api_service_forwards_the_git_commit_for_provenance() -> None:
    env = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]["api"]["environment"]
    assert any(str(e).startswith("APP_GIT_COMMIT=${APP_GIT_COMMIT") for e in env), env
