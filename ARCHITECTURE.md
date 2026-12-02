# Architecture — Evidence Consensus Registry

## 1. Design Philosophy

`EvidenceConsensusRegistry` is a standalone, reusable **decentralized evidence verification primitive** built for the GenLayer protocol. Rather than trusting a single centralized oracle or off-chain API server, any dApp, DAO, insurance protocol, or dispute-resolution contract can submit:

1. A **claim** (`claim_text`),
2. One or more **public evidence URLs** (`evidence_urls`), and
3. Natural-language **evaluation criteria** (`evaluation_criteria`).

Every evaluation runs inside GenLayer's **Equivalence Principle** (`gl.vm.run_nondet`), where a leader validator retrieves and interprets the external evidence, and independent validator nodes **re-fetch the raw sources themselves**, **re-evaluate the evidence independently**, compare structured decision fields and per-source verdicts, and audit the leader's substantive rationale before any persistent state is mutated.

---

## 2. High-Level System Architecture

```mermaid
flowchart TB
    Caller["Caller / Downstream dApp"] -->|1. Validate & Hash| Reg["Deterministic Pre-Check\n- Length & Schema Bounds\n- SSRF & Scheme Filter\n- SHA-256 Deduplication"]
    Reg -->|2. Copy Inputs to Memory| Nondet["gl.vm.run_nondet(leader_fn, validator_fn)"]

    subgraph Leader["Leader Node Execution (leader_fn)"]
        LFetch["Fetch Evidence URLs\n(gl.nondet.web.get)"] --> LSan["Sanitize & Neutralize HTML/Scripts\n+ Prompt Injection Scanner"]
        LSan --> LLLM["Structured LLM Evaluation\n(gl.nondet.exec_prompt, JSON)"]
        LLLM --> LInv["Deterministic Invariants\n- 0 available => INCONCLUSIVE\n- Opposing verdicts => Contradictions=True"]
    end

    subgraph Validators["Independent Validator Nodes (validator_fn)"]
        VStruct["Validate Leader Payload Schema\n& Invariants"] --> VFetch["Independently Fetch All URLs\n(gl.nondet.web.get)"]
        VFetch --> VSan["Sanitize & Scan Evidence"]
        VSan --> VLLM["Independent Structured LLM Evaluation"]
        VLLM --> VComp["Multi-Axis Comparison\n- Exact Decision & Contradictions\n- Confidence & Agreement Deltas\n- Per-Source Verdicts & Relevance"]
        VComp --> VRat["Substantive Rationale Audit\n(gl.nondet.exec_prompt)"]
    end

    Nondet --> Leader
    Leader -->|Candidate Result| Validators
    Validators -->|True: Consensus Reached| State["Commit Persistent State\n(TreeMap / DynArray / Events)"]
    Validators -->|False: Disagreement| Rotate["Leader Rotation / Revert\n(Zero State Mutation)"]
```

---

## 3. Consensus Verification Sequence

```mermaid
sequenceDiagram
    autonumber
    participant U as Submitter / Evaluator
    participant C as EvidenceConsensusRegistry (GenVM)
    participant L as Leader Validator
    participant V as Independent Validators
    participant W as External Evidence URLs

    U->>C: submit_and_evaluate_claim(claim, urls, criteria)
    C->>C: Validate bounds, SSRF rules & duplicate fingerprint
    C->>L: gl.vm.run_nondet(leader_fn, validator_fn)

    L->>W: gl.nondet.web.get(url_0 .. url_n)
    W-->>L: HTTP status, headers, body
    L->>L: Sanitize HTML, detect injection, truncate
    L->>L: gl.nondet.exec_prompt(EVIDENCE_CONSENSUS_EVALUATE)
    L-->>V: Return candidate structured evaluation

    V->>V: _validate_leader_payload_structure(leader_data)
    V->>W: Independently fetch url_0 .. url_n
    W-->>V: HTTP status, headers, body
    V->>V: Sanitize & independently run EVIDENCE_CONSENSUS_EVALUATE
    V->>V: _compare_evaluations(leader_data, validator_eval)
    V->>V: _verify_leader_rationale_substantively(...)

    alt Consensus Approved (True)
        V-->>C: Verified consensus_result
        C->>C: Persist ClaimRecord & SourceAssessments
        C-->>U: Emit ClaimRegistered + ClaimEvaluated & return record
    else Consensus Rejected (False)
        V-->>C: Disagreement -> Leader rotation / revert
        C-->>U: No persistent state written
    end
```

---

## 4. Claim Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> PENDING: register_claim()
    [*] --> ACCEPTED: submit_and_evaluate_claim() [consensus]
    [*] --> REJECTED: submit_and_evaluate_claim() [consensus]
    [*] --> INCONCLUSIVE: submit_and_evaluate_claim() [consensus]

    PENDING --> ACCEPTED: evaluate_claim() [consensus]
    PENDING --> REJECTED: evaluate_claim() [consensus]
    PENDING --> INCONCLUSIVE: evaluate_claim() [consensus]

    INCONCLUSIVE --> ACCEPTED: evaluate_claim() re-run (attempts < max)
    INCONCLUSIVE --> REJECTED: evaluate_claim() re-run (attempts < max)
    INCONCLUSIVE --> INCONCLUSIVE: evaluate_claim() re-run (attempts < max)

    ACCEPTED --> ACCEPTED: Finalized (immutable)
    REJECTED --> REJECTED: Finalized (immutable)
```

Key properties:
- **Finality**: `ACCEPTED` and `REJECTED` claims are permanently finalized and cannot be re-evaluated.
- **Resilience**: `INCONCLUSIVE` claims (e.g., when upstream evidence servers suffered temporary downtime) remain eligible for re-evaluation up to `max_evaluation_attempts` (configurable at deployment, bounded `1..25`, default `5`).
- **Atomicity**: Persistent storage is never modified before `gl.vm.run_nondet` succeeds.

---

## 5. Persistent Storage Layout

All contract state uses GenVM-native persistent storage types (`TreeMap`, `DynArray`, `Address`, `u32`, `u64`, `bool`, `str`) with `@allow_storage` dataclasses:

| Field | Type | Purpose |
| :--- | :--- | :--- |
| `owner` | `Address` | Registry deployer address (can only pause/unpause submissions, cannot alter verdicts) |
| `paused` | `bool` | Emergency circuit breaker halting new registrations and evaluations |
| `require_https` | `bool` | Deployment policy restricting evidence URLs strictly to `https://` |
| `max_evaluation_attempts` | `u32` | Maximum evaluation attempts permitted per claim |
| `next_claim_seq` | `u64` | Monotonic sequence counter for deterministic `claim_id` generation |
| `pending_count` | `u64` | O(1) counter of claims currently in `PENDING` status |
| `accepted_count` | `u64` | O(1) counter of claims finalized as `ACCEPTED` |
| `rejected_count` | `u64` | O(1) counter of claims finalized as `REJECTED` |
| `inconclusive_count` | `u64` | O(1) counter of claims resolved as `INCONCLUSIVE` |
| `claims` | `TreeMap[str, ClaimRecord]` | Primary claim storage keyed by `claim_id` (`ecr-000001-<hash10>`) |
| `claim_ids` | `DynArray[str]` | Ordered list of all registered `claim_id`s for paginated enumeration |
| `fingerprint_to_claim_id` | `TreeMap[str, str]` | SHA-256 content-fingerprint index preventing duplicate submissions |
| `submitter_claims` | `TreeMap[Address, DynArray[str]]` | Reverse index of claims grouped by submitter address |

---

## 6. Equivalence Principle & Multi-Axis Validation

Because web pages and LLM prose naturally vary slightly across nodes, strict byte-for-byte equality (`gl.eq_principle.strict_eq`) is too brittle for open-ended evidence interpretation. Instead, the contract uses `gl.vm.run_nondet(leader_fn, validator_fn)` with a custom multi-axis verifier:

1. **Structural & Invariant Check (`_validate_leader_payload_structure`)**:
   - Verifies exact schema, valid decision enum (`ACCEPTED` / `REJECTED` / `INCONCLUSIVE`), `0..10000` basis-point bounds, exact URL set parity, `UNAVAILABLE` invariants (`relevance_bps == 0`), and enforces that opposing source verdicts (`SUPPORTS` + `REFUTES`) cannot hide `contradictions_detected=False`.
2. **Independent Evidence Retrieval & Interpretation**:
   - Each validator fetches every evidence URL directly via `gl.nondet.web.get` and executes its own independent structured LLM evaluation.
3. **Structured Equivalence Comparison (`_compare_evaluations`)**:
   - **Decision**: Exact equality required (`leader.decision == validator.decision`).
   - **Contradictions**: Exact equality required (`leader.contradictions_detected == validator.contradictions_detected`).
   - **Confidence & Source Agreement**: Bounded tolerance (`<= 2500` bps difference).
   - **Source Availability**: Zero mismatches tolerated for 1–2 sources; at most 1 transient mismatch allowed when `>2` sources exist.
   - **Per-Source Verdicts & Relevance**: Opposing polarity (`SUPPORTS` vs `REFUTES`) on the same source triggers immediate rejection; relevance divergence capped at `3500` bps; at least `70%` (`7000` bps) exact verdict match across mutually available sources.
4. **Substantive Rationale Audit (`_verify_leader_rationale_substantively`)**:
   - When sources are available and the outcome is decisive (`ACCEPTED` or `REJECTED`), the validator performs an additional LLM audit checking that the leader's `rationale` and `contradiction_summary` are factually grounded in the validator's fetched evidence and free from prompt-injection compliance.

5. **Deterministic Contradiction Override**:
   - If available sources include both `SUPPORTS` and `REFUTES` verdicts, contract logic overrides any LLM-proposed decisive result to `INCONCLUSIVE`, sets source agreement to zero, caps confidence at 50%, and records a deterministic contradiction summary. Validators reject any leader payload that violates this rule.

6. **Deterministic Prompt-Injection Exclusion**:
   - An available source flagged by the deterministic injection scanner is retained for transparency but its verdict is forced to `NEUTRAL`, its relevance is set to zero, and its finding states that it was excluded from assessment. If every available source is injection-flagged, the contract forces `INCONCLUSIVE`, sets source agreement to zero, and caps confidence at 50%. Validators enforce these invariants independently, preventing heterogeneous LLM interpretations of injected content from producing decisive outcomes.

---

## 7. Security & Threat Model

| Threat | Mitigation |
| :--- | :--- |
| **Prompt Injection in Untrusted Web Pages** | Strips `<script>`, `<style>`, HTML comments, zero-width & control chars; neutralizes angle brackets and role tokens (`###`, `[INST]`); scans against injection signatures (`injection_suspected` flag); isolates evidence inside `<UNTRUSTED_EVIDENCE_DATA>` delimiters; requires independent validator re-evaluation + rationale audit. |
| **SSRF / Internal Network Probing** | Blocks non-HTTP(S) schemes, embedded credentials (`user:pass@`), URL delimiter chars (`"`, `'`, `<`, `>`, `\`, `` ` ``), single-label hostnames, `.local`/`.internal` domains, `localhost`, cloud metadata endpoints (`169.254.169.254`, `metadata.google.internal`), private/loopback/link-local/multicast/reserved IPv4 & IPv6 addresses, IPv4-mapped IPv6 (`::ffff:127.0.0.1`), and obfuscated hex/octal/short IPv4 forms (`0x7f.0.0.1`, `0177.0.0.1`, `127.1`). |
| **Duplicate Claim Spam** | Canonicalizes claim text, URLs (lowercase host, default port stripping), and criteria into a deterministic SHA-256 `content_fingerprint` and rejects duplicates across whitespace/casing/URL-order variations. |
| **Malicious or Buggy Leader Node** | Validators independently fetch sources and reject mismatched decisions, suppressed contradictions, fabricated verdicts for unavailable sources, excessive score divergence, or ungrounded rationales. |
| **Malformed External Responses / LLM Output** | Binary/corrupt HTTP bodies are safely excluded as `UNAVAILABLE`; malformed JSON from LLM raises `gl.vm.UserError` before any persistent state write occurs. |
| **Governance Abuse** | The `owner` role is strictly limited to emergency `set_paused(bool)` and has zero methods to modify, delete, or override any claim record or consensus verdict. |
