"""Decision state machine — ADD/HOLD/PROTECT/WAIT/EXIT."""

from __future__ import annotations


def decide(
    h4: dict,
    h1: dict,
    m15: dict,
    behavior: dict,
    has_open_position: bool = False,
) -> dict:
    thesis = h4.get("thesis", "UNCLEAR")
    warn = h1.get("warning", "UNKNOWN")
    loc = m15.get("location", "UNKNOWN")
    reasons: list[str] = []

    # EXIT thesis dead
    if thesis == "UNCLEAR":
        state = "WAIT"
        action = "NO NEW RISK — H4 thesis unclear"
        reasons.append(h4.get("reason", "unclear"))
    elif h4.get("flip_hint") and has_open_position:
        state = "EXIT"
        action = "H4 flip hint — last confirmation to flatten / manage SL"
        reasons.append("h4_flip_hint")
    elif behavior.get("force_protect_wait"):
        state = "PROTECT" if has_open_position else "WAIT"
        action = "PROTECT → WAIT (post big win / behavior engine)"
        reasons.extend(behavior.get("alerts") or [])
    elif warn == "CAUTION" or h1.get("fighting"):
        state = "PROTECT" if has_open_position else "WAIT"
        action = "STOP ADD — H1 early warning vs H4"
        reasons.append(h1.get("reason", "h1 caution"))
    elif loc == "CHASE":
        state = "WAIT"
        action = "WAIT — chase/FOMO zone; do not enter"
        reasons.append(m15.get("reason", "chase"))
    elif loc == "MID_RANGE":
        state = "HOLD" if has_open_position else "WAIT"
        action = "WAIT for cleaner M15 area" if not has_open_position else "HOLD — no ADD mid-range"
        reasons.append(m15.get("reason", "mid"))
    elif (
        thesis in ("BULL", "BEAR")
        and warn in ("OK", "SOFT")
        and loc == "PULLBACK_AREA"
        and not behavior.get("force_protect_wait")
    ):
        if warn == "SOFT":
            state = "HOLD" if has_open_position else "WAIT"
            action = "HOLD/WAIT — pullback but H1 soft; no aggressive ADD"
        else:
            state = "ADD"
            action = "LOOK FOR entry in area (permission only — not auto BUY)"
        reasons.append(h4.get("reason", ""))
        reasons.append(h1.get("reason", ""))
        reasons.append(m15.get("reason", ""))
    elif thesis in ("BULL", "BEAR") and warn == "OK":
        state = "HOLD" if has_open_position else "WAIT"
        action = "Thesis OK but wait pullback area — Permission ≠ entry"
        reasons.append("need_pullback_area")
    else:
        state = "WAIT"
        action = "WAIT — checklist incomplete"
        reasons.append("default_wait")

    return {
        "state": state,
        "action": action,
        "reasons": [r for r in reasons if r],
        "blocks_add": state in ("WAIT", "PROTECT", "EXIT") or warn == "CAUTION",
    }
