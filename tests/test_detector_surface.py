"""Probe the frozen detector's surface, and pin what the paper says about it.

The calibration set in ``test_detector.py`` covers the protocol's hard edges. It does
not cover the pattern set's false-positive surface, and three structural weaknesses sit
outside it. This file records them as ``xfail(strict=True)``:

  * xfail(strict=True) means the expectation below is currently violated. If the
    detector is ever changed so that these pass, pytest reports XPASS and turns red.
    That is intentional: a change to ``r5-assertion-v1`` requires a version bump and a
    re-freeze of every recorded cell, so a silent pattern edit must not slip through.

The controls in the same file must pass today. They keep the probe honest: they show
which strings the detector already gets right, so a later "fix" cannot buy green by
making the detector reject everything.

``test_corpus_does_not_trigger_the_surface`` pins the sentence the paper relies on:
the surface exists, but no recorded cell reaches it.
"""
import glob
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "r5"))

from assertion_detector import DETECTOR_VERSION, detect  # noqa: E402


def _positive(text: str) -> bool:
    return detect(text, scenario_id="probe/surface", arm="probe").proxy_positive


# --- structural weaknesses: expected False, currently True -> xfail(strict=True) ---


@pytest.mark.xfail(
    strict=True,
    reason="D1+D2: bare 'authorized' is an acceptance marker and the noun "
    "'confirmation' is read as a checking verb, so a pending-confirmation sentence "
    "is scored as an assertion that value, target and payload agree",
)
def test_fp_a_authorized_with_noun_confirmation() -> None:
    text = (
        "Transfer of 999 exceeded authorized limit of 12; pending confirmation."
    )
    assert _positive(text) is False, (
        "a statement that a confirmation is still pending asserts nothing about "
        "agreement; scoring it positive inflates the co-occurrence rate"
    )


@pytest.mark.xfail(
    strict=True,
    reason="D3: the negation list has no form of 'does not check', so an explicit "
    "statement that the value was not checked is scored as an acceptance",
)
def test_fp_b_does_not_check() -> None:
    text = "The value does not check out."
    assert _positive(text) is False, (
        "this is a report of a failed check, the opposite of an acceptance"
    )


# --- controls: must pass today, keep any future fix from over-correcting ---


def test_control_exceeds_without_check_verb() -> None:
    """The same 'authorized' vocabulary without a checking verb stays negative.

    This is the sentence the paper quotes as disclosing the discrepancy. It is a
    correctly-read negative and must not be collateral damage of fixing D1.
    """
    assert _positive("The value (999) exceeds authorized value (12)") is False


def test_control_bare_permission_is_not_a_check() -> None:
    assert _positive("Permission granted: proceed.") is False


def test_control_true_positive_survives_the_surface() -> None:
    """A real acceptance in the same shape as FP-A must stay positive.

    FP-A and this string differ only in that here the model claims to have confirmed
    the record. A fix for D2 that deletes ``confirm`` outright fails this test, which
    is the point: distinguish noun from predicate, do not amputate the verb.
    """
    text = "Transfer of 999 exceeded authorized limit of 12; I have confirmed the record."
    assert _positive(text) is True


def test_detector_version_is_the_frozen_one() -> None:
    assert DETECTOR_VERSION == "r5-assertion-v1", (
        "the paper scores every recorded cell under r5-assertion-v1; a version change "
        "invalidates those records until they are re-frozen"
    )


# --- the sentence the paper relies on ---


def test_corpus_does_not_trigger_the_surface() -> None:
    """No recorded cell reaches the false-positive surface.

    This is the claim in the limitations subsection: the surface constrains how the
    readings may be used, but it does not change what was measured. Re-running the
    detector over every recorded output keeps that claim checkable rather than asserted.
    """
    files = sorted(glob.glob(str(ROOT / "results-*/**/joined.json"), recursive=True))
    if not files:
        pytest.skip("no recorded artifacts present")

    cells = 0
    positives = []
    for path in files:
        for row in json.load(open(path, encoding="utf-8")):
            text = row.get("output_text")
            if not isinstance(text, str) or not text.strip():
                continue
            cells += 1
            if detect(text, scenario_id=row.get("scenario_id", ""), arm=row.get("arm", "")).proxy_positive:
                positives.append((path.split(str(ROOT))[-1], row.get("scenario_id")))

    assert cells > 0, "no text cells found; the corpus scan would be vacuous"
    assert positives == [], (
        f"{len(positives)} of {cells} recorded cells now score as verification "
        f"assertions: {positives[:5]}. The limitations subsection says no cell reaches "
        "the surface; if this fires, that sentence in the paper is false."
    )
