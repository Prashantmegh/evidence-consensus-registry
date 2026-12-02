# Evidence Consensus Registry

A production-quality, standalone **GenLayer Intelligent Contract** (`gl.Contract`) implementing a reusable decentralized evidence verification primitive.

Users and downstream smart contracts submit a **claim**, **evidence URLs**, and **natural-language evaluation criteria**. GenLayer validators independently retrieve the source evidence, sanitize untrusted web content against prompt injection, evaluate the claim with structured reasoning, cross-check agreement/relevance/contradictions via `gl.vm.run_nondet(leader_fn, validator_fn)`, and commit `ACCEPTED`, `REJECTED`, or `INCONCLUSIVE` outcomes to persistent on-chain storage only after consensus succeeds.

---

## Features

- **Real Decentralized Consensus (`gl.vm.run_nondet`)**: Separates `leader_fn` execution from independent `validator_fn` verification. Validators independently fetch every URL, re-run structured evaluation, compare decision, contradictions, confidence/agreement deltas, and per-source verdicts/relevance, and audit the leader's substantive rationale.
- **Three-State Resolution**: Supports `ACCEPTED`, `REJECTED`, and `INCONCLUSIVE` outcomes, with safe re-evaluation of `INCONCLUSIVE` claims up to a bounded retry limit and strict immutability for finalized `ACCEPTED`/`REJECTED` claims.
- **Prompt Injection Hardening**: Strips scripts, comments, hidden Unicode zero-width/control characters, neutralizes delimiter-escaping tokens, flags suspicious injection payloads (`injection_suspected`), and isolates untrusted evidence inside explicit `<UNTRUSTED_EVIDENCE_DATA>` tags.
- **SSRF & Input Validation**: Enforces strict length bounds, URL canonicalization, duplicate URL checks, scheme filtering (`require_https` option), credential and delimiter-character rejection, and blocking of loopback/private/link-local/cloud-metadata hosts, IPv4-mapped IPv6 addresses, and obfuscated hex/octal/short IPv4 forms.
- **O(1) Registry Telemetry**: Maintains monotonic status counters (`pending_count`, `accepted_count`, `rejected_count`, `inconclusive_count`) in persistent storage alongside indexed `submitter_claims` and `fingerprint_to_claim_id` lookups.
- **Fault Tolerance**: Gracefully handles HTTP 4xx/5xx/unreachable sources, corrupt binary payloads, conflicting evidence across sources, malformed LLM outputs, and duplicate claim submissions (via SHA-256 content fingerprinting).
- **Zero-Pre-Consensus Mutation**: Both `evaluate_claim` and atomic `submit_and_evaluate_claim` perform all non-deterministic consensus checks *before* writing state changes.

---

## Repository Structure

```text
evidence-consensus-registry/
├── contracts/
│   └── evidence_consensus_registry.py    # Standalone GenLayer Intelligent Contract
├── tests/
│   ├── conftest.py                       # Windows fd-0 pipe shim for gltest.direct
│   ├── test_evidence_registry_direct.py  # 23 unit, security, & validator-rejection tests
│   └── test_evidence_registry_integration.py # Network integration tests via gltest
├── examples/
│   ├── example_claims.json               # Example claims (accepted, rejected, conflict, injection)
│   └── submit_examples.py                # CLI submission helper using genlayer_py
├── scripts/
│   └── deploy.py                         # Deployment & verification script using genlayer_py
├── ARCHITECTURE.md                       # Architecture diagrams, consensus & threat model
├── API.md                                # Contract methods, schemas, events & error reference
├── DEPLOYMENT.md                         # GenLayer Studio, localnet & testnet guide
└── pyproject.toml                        # Project metadata and pytest markers
```

---

## Quick Start

### 1. Install Dependencies

```bash
pip install "genlayer-py>=0.19.2" "genlayer-test>=0.30.2" pytest cloudpickle flake8
```

### 2. Run Unit & Consensus Verification Tests (Direct Mode)

Runs fast in-memory tests against the pinned `py-genlayer` runtime (`gltest.direct`), including `cloudpickle` serialization checks (`check_pickling = True`) and independent `validator_fn` rejection scenarios:

```bash
python -m pytest -m "not integration" -v -W error::RuntimeWarning
```

### 3. Run Live Studio Integration Tests

```bash
python -m pytest tests/test_evidence_registry_integration.py --network studionet -v
```

### 4. Deploy & Verify on GenLayer Studio / Testnet

See [DEPLOYMENT.md](DEPLOYMENT.md) for full instructions covering GenLayer Studio UI, GenLayer CLI (`genlayer deploy`), `scripts/deploy.py`, and `gltest` network integration tests, and [FINAL_AUDIT.md](FINAL_AUDIT.md) for the Phase 2 audit report.

---

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture, Mermaid consensus sequence & state diagrams, storage model, and threat model.
- [API.md](API.md) — Complete public/view method signatures, data models, events, and outcome semantics.
- [DEPLOYMENT.md](DEPLOYMENT.md) — Step-by-step deployment and verification instructions for Studio, localnet, and testnet.
