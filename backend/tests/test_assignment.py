import pytest
from app import matching, neural


def form(*labels):
    return [dict(id=str(i), label=label, type="text") for i, label in enumerate(labels)]


def test_assignment_beats_greedy():
    # Abstract utility points, not model measurements.
    assert matching.optimal_assignment([[9, 8], [9, 0]]) == {0: 1, 1: 0}


@pytest.mark.parametrize("label", ["Expected salary (EGP)", "Earliest start date", "الراتب المتوقع"])
def test_unprovided_terms_are_manual(label):
    row, = matching.build_plan(form(label), {"experience": "Junior Data Analyst"}, {})
    assert row["value"] is None and row["ranking"]["manual_only"]


def test_alternatives_confirmation_and_conflict(monkeypatch):
    monkeypatch.setenv("FILLO_EMBEDDINGS", "0")
    rows = matching.build_plan(form("Email or phone", "Email", "Confirm email", "Your email"),
                               dict(email="a@example.org", phone="01012345678"), {})
    assert [r["key"] for r in rows] == ["phone", "email", "email", None]
    assert rows[0]["status"] != "auto"
    assert rows[2]["ranking"]["method"] == "confirmation"
    assert rows[3]["ranking"]["conflict"] and not rows[3]["value"]
    assert not rows[0]["ranking"]["available"]


def test_alternative_when_email_missing(monkeypatch):
    monkeypatch.setenv("FILLO_EMBEDDINGS", "0")
    row, = matching.build_plan(form("Email or phone"), dict(phone="01012345678"), {})
    assert row["key"] == "phone" and row["ranking"]["review"]


def test_real_network_and_fuzzy(monkeypatch):
    monkeypatch.delenv("FILLO_EMBEDDINGS", raising=False)
    from huggingface_hub.errors import LocalEntryNotFoundError
    try:
        neural.files(True)
    except LocalEntryNotFoundError:
        pytest.skip("Run python -m app.neural to enable the offline integration test")
    for label in ("Cellular contact", "رقم التواصل"):
        row, = matching.build_plan(form(label), dict(phone="01012345678"), {})
        assert row["ranking"]["available"] and row["ranking"]["ann"] is not None
        assert row["key"] == "phone" and row["fuzzy"]["inputs"]["match"] == round(row["match"], 2)
        if label == "Cellular contact":
            assert row["ranking"]["review"] and row["status"] != "auto"
