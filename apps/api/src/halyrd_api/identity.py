"""ERC-8004 on-chain identity registration — a thin seam around the `bnbagent` SDK.

Off the money path (AGENTS.md, design.md): this module is never imported by the
scheduler loop. Registration is a one-shot, out-of-band action (CLI script or
admin-only HTTP call); any SDK/RPC failure is caught here and returned as a
typed result, never raised into a caller that touches trading.

The real `bnbagent` package is an optional dependency — it is imported lazily
inside `_build_default_client()` so the module (and the rest of the backend)
imports cleanly without it installed. Tests inject a fake `BnbAgentClient` and
never exercise the real-SDK path, so no real network/chain call is made.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Protocol

logger = logging.getLogger(__name__)


class BnbAgentClient(Protocol):
    """Seam for the `bnbagent` SDK's ERC-8004 registration call.

    Any object satisfying this shape (the real SDK client or a test fake) can
    be passed to `register_agent()`.
    """

    def register_erc8004(self, *, name: str, rpc_url: str, signer_key: str) -> tuple[str, str]:
        """Register the agent on-chain and return (token_id, profile_uri)."""
        ...


@dataclass(frozen=True)
class RegistrationResult:
    """Outcome of a registration attempt — never raises, always returned."""

    ok: bool
    token_id: str | None = None
    profile_uri: str | None = None
    error: str | None = None


class BnbAgentConfigError(RuntimeError):
    """Raised when required registration configuration (RPC/signer key) is missing."""


def _build_default_client() -> BnbAgentClient:
    """Lazily import and construct the real `bnbagent` SDK client.

    Only called from `register_agent()`'s real (non-test) path. Importing here
    — rather than at module scope — keeps `bnbagent` an optional dependency:
    the rest of the backend, and the whole test suite, never needs it installed.
    """
    import bnbagent  # type: ignore[import-not-found]

    return bnbagent.Client()  # type: ignore[no-any-return]


def register_agent(
    name: str,
    *,
    client: BnbAgentClient | None = None,
    rpc_url: str | None = None,
    signer_key: str | None = None,
) -> RegistrationResult:
    """Run a one-shot ERC-8004 registration for the named agent on BSC testnet.

    Reads `BSC_RPC_URL` / `AGENT_SIGNER_KEY` from the environment (apps/api/.env)
    when not passed explicitly — never hardcoded. Any failure (missing config,
    SDK error, RPC timeout) is caught and logged here and surfaced as a
    `RegistrationResult(ok=False, error=...)` rather than propagating, so a
    caller on or near the trading loop can never be broken by this call.
    """
    try:
        resolved_rpc_url = rpc_url if rpc_url is not None else os.environ.get("BSC_RPC_URL")
        resolved_signer_key = (
            signer_key if signer_key is not None else os.environ.get("AGENT_SIGNER_KEY")
        )
        if not resolved_rpc_url or not resolved_signer_key:
            raise BnbAgentConfigError(
                "Missing BSC_RPC_URL or AGENT_SIGNER_KEY — set them in apps/api/.env"
            )

        sdk_client = client if client is not None else _build_default_client()
        token_id, profile_uri = sdk_client.register_erc8004(
            name=name, rpc_url=resolved_rpc_url, signer_key=resolved_signer_key
        )
        return RegistrationResult(ok=True, token_id=token_id, profile_uri=profile_uri)
    except Exception as exc:  # noqa: BLE001 - identity failures must never propagate
        logger.warning("ERC-8004 registration failed: %s", exc)
        return RegistrationResult(ok=False, error=str(exc))
