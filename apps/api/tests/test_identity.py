"""Group 2 acceptance: bnbagent wrapper boundary — mocked, offline, deterministic."""

from __future__ import annotations

from halyrd_api.identity import RegistrationResult, register_agent


class _FakeBnbAgentClient:
    """Deterministic stand-in for the real `bnbagent` SDK client."""

    def __init__(self, *, token_id: str = "42", profile_uri: str | None = None) -> None:
        self.token_id = token_id
        self.profile_uri = profile_uri or f"https://bnbagent.example/profile/{token_id}"
        self.calls: list[dict[str, str]] = []

    def register_erc8004(self, *, name: str, rpc_url: str, signer_key: str) -> tuple[str, str]:
        self.calls.append({"name": name, "rpc_url": rpc_url, "signer_key": signer_key})
        return self.token_id, self.profile_uri


class _FailingBnbAgentClient:
    """Simulates an SDK/RPC failure — must never raise out of register_agent."""

    def __init__(self) -> None:
        self.calls = 0

    def register_erc8004(self, *, name: str, rpc_url: str, signer_key: str) -> tuple[str, str]:
        self.calls += 1
        raise ConnectionError("testnet RPC timed out")


def test_successful_registration_returns_token_and_profile_uri() -> None:
    fake = _FakeBnbAgentClient(token_id="42")

    result = register_agent(
        "Halyrd",
        client=fake,
        rpc_url="https://fake-testnet.example/rpc",
        signer_key="0xfakekey",
    )

    assert isinstance(result, RegistrationResult)
    assert result.ok is True
    assert result.token_id == "42"
    assert result.profile_uri == "https://bnbagent.example/profile/42"
    # Exactly one call was made to the mock — no real network/HTTP request exists.
    assert len(fake.calls) == 1
    assert fake.calls[0]["rpc_url"] == "https://fake-testnet.example/rpc"


def test_mocked_sdk_failure_is_caught_and_does_not_raise() -> None:
    failing = _FailingBnbAgentClient()

    result = register_agent(
        "Halyrd",
        client=failing,
        rpc_url="https://fake-testnet.example/rpc",
        signer_key="0xfakekey",
    )

    assert result.ok is False
    assert result.token_id is None
    assert result.profile_uri is None
    assert result.error is not None
    assert failing.calls == 1


def test_missing_config_is_caught_and_does_not_raise(monkeypatch) -> None:
    # Explicitly clear ambient env vars so this test is deterministic regardless
    # of the host environment (apps/api/.env is never read in tests).
    monkeypatch.delenv("BSC_RPC_URL", raising=False)
    monkeypatch.delenv("AGENT_SIGNER_KEY", raising=False)
    fake = _FakeBnbAgentClient()

    result = register_agent("Halyrd", client=fake, rpc_url=None, signer_key=None)

    assert result.ok is False
    assert result.error is not None
    # The client was never reached because config validation fails first.
    assert fake.calls == []
