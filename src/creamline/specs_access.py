"""Access declarations: actors and scoped API tokens."""

from creamline.declarations import (
    boolean,
    choice,
    count,
    date_field,
    ref,
    text,
)
from creamline.registry import REGISTRY, entity

area = REGISTRY.area("access", "actors, credentials, scoped api tokens, posture")

area.add(
    entity(
        "actor",
        summary="A person or service identity that acts in the creamery. "
        "Role maps to command categories; credential fields support "
        "opt-in credential-required mode.",
        flow="active>suspended|archived; suspended>active|archived",
        fields=(
            text("display_name", required=True),
            choice("role", ("admin", "manager", "maker", "qa", "viewer"), required=True),
            text("email"),
            text("credential_hash", secret=True),
            date_field("credential_set_on"),
            count("failed_attempts", minimum=0, default=0),
            date_field("locked_until"),
            boolean("must_rotate", default=0),
        ),
    )
)

area.add(
    entity(
        "api_token",
        summary="A scoped integration token. Only the SHA-256 digest is "
        "stored, in a secret field; the secret itself is shown once "
        "at issue. Allowance 0 means unlimited use.",
        flow="active>revoked|expired; revoked>archived; expired>archived",
        fields=(
            ref("owner", "actor", required=True),
            text("token_hash", required=True, secret=True),
            choice("scope", ("read", "write", "admin"), required=True),
            date_field("expires_on"),
            count("allowance", minimum=0, default=0),
            count("use_count", minimum=0, default=0),
            date_field("last_used_on"),
            text("purpose"),
        ),
    )
)
