# API Reference — `EvidenceConsensusRegistry`

Contract file: [`contracts/evidence_consensus_registry.py`](contracts/evidence_consensus_registry.py)

---

## Constructor

### `__init__(self, require_https: bool = False, max_evaluation_attempts: int = 5)`

Initializes the registry and records `gl.message.sender_address` as `owner`.

| Parameter | Type | Default | Constraints |
| :--- | :--- | :--- | :--- |
| `require_https` | `bool` | `False` | When `True`, rejects `http://` evidence URLs and requires `https://`. |
| `max_evaluation_attempts` | `int` | `5` | Must be `1 <= max_evaluation_attempts <= 25`. |

---

## Write Methods (`@gl.public.write`)

### `register_claim(claim_text: str, evidence_urls: list[str], evaluation_criteria: str) -> str`

Deterministically validates inputs, checks for duplicate fingerprints, stores a new `ClaimRecord` in `PENDING` status, emits `ClaimRegistered`, and returns the generated `claim_id` (e.g., `ecr-000001-a1b2c3d4e5`).

**Validation Rules:**
- Registry must not be paused.
- `claim_text`: `10..2000` normalized characters.
- `evaluation_criteria`: `10..2000` normalized characters.
- `evidence_urls`: `1..10` unique canonicalized URLs, each `<= 512` chars, valid `http`/`https` (or `https`-only if `require_https=True`), no embedded credentials, no delimiter characters (`"`, `'`, `<`, `>`, `\`, `` ` ``), no private/loopback/link-local/internal hosts, no IPv4-mapped IPv6, and no obfuscated hex/octal/short IPs.
- Content fingerprint must not already exist in `fingerprint_to_claim_id`.

---

### `evaluate_claim(claim_id: str) -> dict[str, Any]`

Runs non-deterministic decentralized consensus (`leader_fn` + independent `validator_fn`) for an existing `PENDING` or `INCONCLUSIVE` claim. Persistent storage is mutated **only after consensus succeeds**.

**Preconditions:**
- Registry must not be paused.
- `claim_id` must exist.
- `status` must be `PENDING` or `INCONCLUSIVE`.
- `evaluation_attempts < max_evaluation_attempts`.

**Returns:** Serialized `ClaimRecord` dictionary (see [Data Structures](#data-structures)).

---

### `submit_and_evaluate_claim(claim_text: str, evidence_urls: list[str], evaluation_criteria: str) -> dict[str, Any]`

Atomic single-transaction convenience method that validates inputs, runs `gl.vm.run_nondet` **before** touching persistent state, and commits the claim record + consensus evaluation only if consensus succeeds. Emits `ClaimRegistered` and `ClaimEvaluated`.

**Returns:** Serialized `ClaimRecord` dictionary.

---

### `set_paused(paused: bool) -> None`

Owner-only emergency pause toggle. Emits `RegistryPausedChanged`.

---

## View Methods (`@gl.public.view`)

### `get_claim(claim_id: str) -> dict[str, Any]`
Returns the full serialized `ClaimRecord` for `claim_id`. Reverts with `UserError` if not found.

### `get_claim_status(claim_id: str) -> str`
Returns `"PENDING"`, `"ACCEPTED"`, `"REJECTED"`, or `"INCONCLUSIVE"`. Reverts if not found.

### `get_claim_assessments(claim_id: str) -> list[dict[str, Any]]`
Returns the per-source `SourceAssessment` list for `claim_id`.

### `claim_exists(claim_id: str) -> bool`
Returns `True` if `claim_id` is registered, else `False`.

### `find_claim_by_fingerprint(claim_text: str, evidence_urls: list[str], evaluation_criteria: str) -> str`
Normalizes inputs, computes the SHA-256 content fingerprint, and returns the matching `claim_id` or `""` if none exists.

### `list_claim_ids(offset: int = 0, limit: int = 50) -> list[str]`
Paginated enumeration of registered claim IDs (`offset >= 0`, `1 <= limit <= 100`).

### `get_claims_by_submitter(submitter: Address | str) -> list[str]`
Returns all `claim_id`s submitted by `submitter` (accepts `Address`, `"0x..."` hex string, or 20-byte buffer).

### `get_registry_stats() -> dict[str, Any]`
Returns aggregate counts and configuration:
```json
{
  "total_claims": 3,
  "pending_claims": 0,
  "accepted_claims": 1,
  "rejected_claims": 1,
  "inconclusive_claims": 1,
  "paused": false,
  "require_https": false,
  "max_evaluation_attempts": 5,
  "owner": "0x..."
}
```

---

## Data Structures

### Serialized `ClaimRecord`

| Field | Type | Description |
| :--- | :--- | :--- |
| `claim_id` | `str` | Unique deterministic identifier (`ecr-<seq:06d>-<fp[:10]>`) |
| `content_fingerprint` | `str` | SHA-256 hex digest of normalized claim, sorted URLs, and criteria |
| `submitter` | `str` | Checksum hex address of the claim submitter |
| `evaluator` | `str` | Checksum hex address of the latest evaluation caller |
| `claim_text` | `str` | Normalized claim statement |
| `evaluation_criteria` | `str` | Normalized natural-language evaluation rubric |
| `evidence_urls` | `list[str]` | Canonicalized evidence URLs |
| `status` | `str` | `PENDING`, `ACCEPTED`, `REJECTED`, or `INCONCLUSIVE` |
| `confidence_bps` | `int` | Consensus confidence score (`0..10000`, where `10000` = 100.00%) |
| `source_agreement_bps` | `int` | Cross-source agreement score (`0..10000`) |
| `available_sources` | `int` | Count of readable HTTP 2xx–3xx sources |
| `unavailable_sources` | `int` | Count of unreachable, erroring, or unreadable sources |
| `contradictions_detected` | `bool` | `True` when evidence contains conflicting findings or opposing verdicts |
| `contradiction_summary` | `str` | Explanation of detected conflicts (empty if none) |
| `rationale` | `str` | Consensus justification grounded in fetched sources and criteria |
| `source_assessments` | `list[dict]` | Per-source assessment breakdown (see below) |
| `submitted_at` | `str` | Block/transaction ISO timestamp at registration |
| `evaluated_at` | `str` | Block/transaction ISO timestamp at latest evaluation |
| `evaluation_attempts` | `int` | Number of completed evaluations for this claim |

### Serialized `SourceAssessment`

| Field | Type | Description |
| :--- | :--- | :--- |
| `url` | `str` | Canonical evidence URL |
| `available` | `bool` | Whether the source returned usable non-error content |
| `http_status` | `int` | HTTP status code (`0` on transport/exception failure) |
| `verdict` | `str` | `SUPPORTS`, `REFUTES`, `NEUTRAL`, or `UNAVAILABLE` |
| `relevance_bps` | `int` | Relevance score (`0..10000`; forced to `0` if unavailable) |
| `injection_suspected` | `bool` | `True` if prompt-injection signatures were detected in the raw source |
| `finding` | `str` | Concise summary of what the source states |

---

## Events (`gl.Event`)

- `ClaimRegistered(claim_id, submitter, /, fingerprint=..., url_count=..., submitted_at=...)`
- `ClaimEvaluated(claim_id, status, evaluator, /, confidence_bps=..., source_agreement_bps=..., contradictions_detected=...)`
- `RegistryPausedChanged(paused, actor, /)`

---

## Outcome Semantics

| Status | Meaning | Re-evaluatable? |
| :--- | :--- | :--- |
| `PENDING` | Registered deterministically; awaiting first consensus run. | Yes |
| `ACCEPTED` | Reliable available evidence satisfies `evaluation_criteria`. | No (finalized) |
| `REJECTED` | Reliable available evidence refutes the claim or fails `evaluation_criteria`. | No (finalized) |
| `INCONCLUSIVE` | All sources unavailable, evidence insufficient, or irreconcilable contradiction. | Yes (up to `max_evaluation_attempts`) |
