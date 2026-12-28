"""Run the managed blocks in the pinned live adapter's text path."""
import runpy
from types import SimpleNamespace

import pytest
from jinja2 import Environment

from conftest import ROLE_ROOT, _task

VERIFIER = runpy.run_path(str(ROLE_ROOT.parents[1] / "scripts/verify-pinned-patches.py"))
DELIVERY = "cron/scheduler_delivery.py"
LIVE = """\
def _deliver_via_live_adapter(
    t, cleaned_text, *, target_errors, delivery_errors, unverified_targets,
):
    route_thread_id, route_metadata = t.thread_id, {}
    delivered = False
    try:
        text_to_send = cleaned_text.strip()
        adapter_ok, timed_out, delivered_message_id = True, False, None
        if text_to_send:
            adapter_ok, timed_out, delivered_message_id = _live_send_text(
                t, text_to_send, route_thread_id, route_metadata,
                target_errors=target_errors, delivery_errors=delivery_errors,
                unverified_targets=unverified_targets,
            )
        if adapter_ok:
            delivered = True
            _seed_live_delivery_sessions(t, delivered_message_id)
    except Exception as e:
        target_errors.append(str(e))
    return delivered
"""
POST = "Headline\n  [DETAILS]  \nmore text"
THREADED = [("Headline", None), ("more text", "123.45")]


@pytest.mark.parametrize("platform, text, fails, expected", [
    ("slack", POST, False, THREADED),
    ("slack", "Headline", False, [("Headline", None)]),
    ("telegram", POST, False, [("Headline\n\nmore text", None)]),
    ("slack", POST, True, THREADED),
])
def test_cron_post_details(platform, text, fails, expected):
    sources = {DELIVERY: LIVE}
    for name in (
        "Match only a whole details marker line",
        "Split the validated and redacted text only for a new Slack thread",
        "Reply with the details once the headline counts as delivered",
    ):
        VERIFIER["_apply_block"](_task(name), sources, Environment())

    sends, errors, target_errors = [], [], []

    def send(t, text, thread_id, metadata, *, target_errors, **kwargs):
        sends.append((text, thread_id))
        if fails and thread_id:
            target_errors.append("reply failed")
            return False, False, None
        return True, False, "123.45"

    namespace = {"_live_send_text": send, "_seed_live_delivery_sessions": lambda t, message_id: None}
    exec(sources[DELIVERY], namespace)
    target = SimpleNamespace(platform_name=platform, thread_id=None, where=platform)
    assert namespace["_deliver_via_live_adapter"](
        target, text, target_errors=target_errors, delivery_errors=errors, unverified_targets=[],
    )
    assert sends == expected
    assert not target_errors
    assert errors == (["reply failed"] if fails else [])
