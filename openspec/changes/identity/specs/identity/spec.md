## ADDED Requirements

### Requirement: On-chain identity columns on the agents singleton
The `agents` singleton row SHALL carry two additional nullable columns, `erc8004_token_id` and `profile_uri`, populated by on-chain registration. These columns SHALL NOT be required for the agent to exist, run, or trade — they default to `NULL` until registration succeeds, and adding them MUST NOT require or modify the `agent_id` columns on any other table.

#### Scenario: Columns default to unregistered
- **WHEN** the single seeded agent is created and no registration has run
- **THEN** the `agents` row has `erc8004_token_id = NULL` and `profile_uri = NULL`

#### Scenario: Registration populates the columns
- **WHEN** ERC-8004 registration succeeds for the seeded agent
- **THEN** the `agents` row is updated with the returned `erc8004_token_id` and `profile_uri`

### Requirement: ERC-8004 on-chain registration via bnbagent
The system SHALL provide a one-shot registration path that uses the `bnbagent` SDK to register the single seeded agent's identity as an ERC-8004 token on BSC testnet, gas-free via the MegaFuel paymaster. Registration SHALL run independently of the scheduler loop (Architecture §3.7) and MUST NOT be invoked as part of a trading cycle.

#### Scenario: Successful registration
- **WHEN** registration is run against the seeded agent with a valid signer key and RPC configured
- **THEN** the `bnbagent` SDK returns a token id and profile URI
- **AND** the `agents` row is updated with `erc8004_token_id` and `profile_uri`

#### Scenario: Registration is not part of the trading cycle
- **WHEN** the scheduler runs a trading cycle
- **THEN** no `bnbagent` SDK call is made during the cycle

### Requirement: Identity failures stay off the money path
A failure during registration (SDK error, RPC unavailable, missing signer key, or any other on-chain failure) MUST NOT raise into, block, delay, or alter the trading loop, and MUST NOT prevent a trade from proceeding.

#### Scenario: Registration failure does not block trading
- **GIVEN** the agent is in PAPER mode running its scheduler loop
- **WHEN** an identity registration attempt fails (SDK error or RPC timeout)
- **THEN** the trading cycle completes and a trade still executes or skips based on the deterministic Signal/Risk/Executor path only

#### Scenario: Registration failure leaves a clean unregistered state
- **WHEN** registration fails before any token id is returned
- **THEN** the `agents` row is left unchanged (still `erc8004_token_id = NULL`)
- **AND** no partial or malformed identity data is persisted

### Requirement: GET /agent/identity read endpoint
The API SHALL expose `GET /agent/identity` (flat path, per the post-single-agent surface) returning `erc8004_token_id`, `profile_uri`, a derived BscScan URL, and a track-record URL. When the agent has not yet been registered on-chain, the endpoint SHALL return a 200 response with `erc8004_token_id` and `profile_uri` set to `null` and no derived URLs, representing a clear "unregistered" state rather than an error.

#### Scenario: Identity returned after registration
- **WHEN** GET /agent/identity is called after successful registration
- **THEN** the response includes `erc8004_token_id`, `profile_uri`, a `bscscan` URL derived from the token id, and a track-record URL

#### Scenario: Unregistered state
- **WHEN** GET /agent/identity is called before registration has run
- **THEN** the response is 200 with `erc8004_token_id: null` and `profile_uri: null`
- **AND** no `bscscan` or track-record URL is present

### Requirement: Offline, deterministic identity tests
All tests covering registration and `GET /agent/identity` MUST mock the `bnbagent` SDK boundary (or the thin wrapper module around it) and MUST NOT make any real network or blockchain call. Test runs MUST be deterministic and pass with no network access.

#### Scenario: Tests run without network access
- **WHEN** the identity test suite is run with network access disabled
- **THEN** all registration and `GET /agent/identity` tests pass using a mocked `bnbagent` client

#### Scenario: Mocked registration success path is asserted
- **WHEN** a test mocks the `bnbagent` client to return a fixed token id and profile URI
- **THEN** the test asserts the `agents` row and `GET /agent/identity` response reflect that fixed data, with no live chain call made

### Requirement: Secrets stay out of version control
BSC testnet RPC URL and signer key material required for registration SHALL live only in `apps/api/.env` and MUST NOT be committed to the repository or hardcoded in source.

#### Scenario: No secrets in source
- **WHEN** the repository is inspected for the identity module's source files
- **THEN** no RPC URL credential or private key value appears in committed code
