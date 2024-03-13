"""Security posture report and shared-host setup checklist.

The default posture is attribution on a single-operator machine.
This module names, in plain terms, every gap between the current
settings and a posture safe for a shared host, so adopting strict
actors and credential-required mode is a checklist, not folklore.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypedDict


class PostureReport(TypedDict):
    actors: int
    active_actors: int
    active_admins: int
    actors_with_credential: int
    active_tokens: int
    strict_actors: bool
    require_credential: bool
    credential_policy: str
    gaps: list[str]
    ready_for_shared_host: bool


if TYPE_CHECKING:
    from creamline.store import Store


def posture(
    store: Store,
    *,
    strict_actors: bool = False,
    require_credential: bool = False,
    credential_policy: str = "",
) -> PostureReport:
    """Name the open gaps between current settings and a shared host."""
    actors = store.all_records("actor")
    active = [row for row in actors if row["status"] == "active"]
    admins = [row for row in active if row["role"] == "admin"]
    with_credential = [row for row in active if row["credential_hash"]]
    tokens = store.all_records("api_token")
    active_tokens = [row for row in tokens if row["status"] == "active"]
    gaps: list[str] = []
    if not admins:
        gaps.append("no active admin actor registered")
    if not strict_actors:
        gaps.append("strict actors off: unregistered names act as local owner")
    if not require_credential:
        gaps.append("credential-required mode off: actor names are attribution only")
    elif len(with_credential) < len(active):
        gaps.append("some active actors have no credential set")
    if credential_policy != "strict":
        gaps.append("credential policy is not strict")
    if any(not row["expires_on"] for row in active_tokens):
        gaps.append("an active api token has no expiry date")
    return {
        "actors": len(actors),
        "active_actors": len(active),
        "active_admins": len(admins),
        "actors_with_credential": len(with_credential),
        "active_tokens": len(active_tokens),
        "strict_actors": strict_actors,
        "require_credential": require_credential,
        "credential_policy": credential_policy or "standard",
        "gaps": gaps,
        "ready_for_shared_host": not gaps,
    }


def setup_checklist(
    store: Store,
    *,
    strict_actors: bool = False,
    require_credential: bool = False,
    credential_policy: str = "",
) -> list[dict[str, object]]:
    """Ordered steps to a shared-host posture, each marked done or not."""
    report = posture(
        store,
        strict_actors=strict_actors,
        require_credential=require_credential,
        credential_policy=credential_policy,
    )
    gaps = report["gaps"]
    steps = [
        ("register an admin actor", report["active_admins"] > 0),
        (
            "set credentials for every active actor",
            report["actors_with_credential"] >= report["active_actors"]
            and report["active_actors"] > 0,
        ),
        ("enable strict credential policy", credential_policy == "strict"),
        ("enable strict actors (CREAMLINE_STRICT_ACTORS=1)", strict_actors),
        ("enable credential-required mode (CREAMLINE_REQUIRE_CREDENTIAL=1)", require_credential),
        (
            "give every active api token an expiry date",
            not any("expiry" in gap for gap in gaps),
        ),  # type: ignore[union-attr]
    ]
    return [{"step": name, "done": done} for name, done in steps]
