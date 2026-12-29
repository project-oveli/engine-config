"""Tests of the assessment by the AI, without calling it."""

import json
from types import SimpleNamespace

import pytest
from oveli.testing import context

import inference

TV = {"kind": "High Upload", "key": "TV", "now": 90, "normal": 5, "unit": "MB/Hour"}
NAS = {**TV, "key": "NAS"}
GUEST = {"kind": "New Device", "key": "Guest", "random_mac": True}
INSIGHT = {"explanation": "Backup", "urgency": "low", "next_step": "Wait"}


@pytest.fixture(name="api")
def fixture_api(monkeypatch):
    """Replaces the API; `requests` holds the calls, `finish_reason` can be changed."""
    api = SimpleNamespace(requests=[], finish_reason="stop")

    def post(url, **options):
        api.requests.append((url, options))
        schema = options["json"]["response_format"]["json_schema"]["schema"]
        content = json.dumps({kind: INSIGHT for kind in schema["required"]})
        choice = {"finish_reason": api.finish_reason, "message": {"content": content}}
        return SimpleNamespace(
            raise_for_status=lambda: None, json=lambda: {"choices": [choice]}
        )

    monkeypatch.setattr(inference.requests, "post", post)
    return api


def call(findings, variables):
    """Runs the function after a check with these findings."""
    env = {"OVELI_HETZNER_INFERENCE_TOKEN": "test-token"}
    return inference.handle(variables, context(env=env, steps={"check_network": findings}))


def test_one_insight_per_kind(api):
    """Devices with the same finding share one assessment."""
    assert call([TV, GUEST, NAS], {"mode": "hour"}) == [
        {"kind": "High Upload", "devices": ["TV", "NAS"], **INSIGHT},
        {"kind": "New Device", "devices": ["Guest"], **INSIGHT},
    ]
    [(url, options)] = api.requests
    assert url == inference.API_URL
    assert options["headers"] == {"Authorization": "Bearer test-token"}
    assert options["json"]["model"] == inference.DEFAULT_MODEL


@pytest.mark.parametrize(
    "variables, period",
    [
        ({"mode": "hour"}, "Letzte Stunde"),
        ({"mode": "week"}, "Woche"),
        ({}, "Tag"),
        (None, "Tag"),
    ],
)
def test_the_ai_knows_the_period(api, variables, period):
    """The mode is passed on, a day is the default."""
    call([TV], variables)
    message = api.requests[0][1]["json"]["messages"][1]["content"]
    first, findings = message.split("\n")
    assert first == f"Zeitraum: {period}"
    assert json.loads(findings) == {"High Upload": [TV]}


@pytest.mark.parametrize("findings", [[], {}, None])
def test_nothing_found(api, findings):
    """Without findings the API is not called."""
    assert not call(findings, {"mode": "hour"})
    assert not api.requests


def test_truncated_answers_fail(api):
    """Half an answer is not used."""
    api.finish_reason = "length"
    with pytest.raises(ValueError, match="truncated"):
        call([TV], {"mode": "hour"})


def test_schema_requires_every_kind():
    """The AI has to answer for each kind and nothing else."""
    schema = inference.Inference("key").build_schema(["A", "B"])
    assert schema["required"] == list(schema["properties"]) == ["A", "B"]
    assert schema["additionalProperties"] is False


def test_other_model():
    """The model can be chosen."""
    assert inference.Inference("key", "other").api_model == "other"
