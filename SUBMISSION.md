# GenLayer Intelligent Contracts Submission

## Evidence Consensus Registry

**Category:** Intelligent Contracts  
**Network demonstrated:** GenLayer Studio `studionet` (Chain ID `61999`)  
**Source code:** https://github.com/Prashantmegh/evidence-consensus-registry

### Project summary

Evidence Consensus Registry is a reusable GenLayer Intelligent Contract for evaluating whether submitted evidence supports a claim. A submitter provides a claim, evidence URLs, and natural-language evaluation criteria. The leader and validators independently retrieve and assess the evidence through GenLayer's non-deterministic execution flow. The contract compares their substantive assessments and records `ACCEPTED`, `REJECTED`, or `INCONCLUSIVE` after consensus succeeds.

### Why it is useful

Applications such as DAOs, bounty platforms, grant programs, milestone systems, and public registries often need to verify off-chain facts before changing on-chain state. This project offers a reusable verification primitive rather than a one-off application-specific decision.

### GenLayer-specific design

- Uses `gl.vm.run_nondet(leader_fn, validator_fn)` for leader/validator evaluation.
- Validators independently retrieve each evidence URL and run their own structured assessment.
- Equivalence checks compare the decision, contradiction status, confidence, source agreement, per-source availability/verdict/relevance, and rationale substance—not only output formatting.
- Injection-flagged sources are deterministically excluded from evidence assessment (`NEUTRAL`, zero relevance); claims supported only by such sources resolve `INCONCLUSIVE`.
- Persistent state is updated only after the consensus call succeeds.
- `INCONCLUSIVE` claims support bounded re-evaluation; finalized `ACCEPTED` and `REJECTED` outcomes are immutable.

### Security and fault handling

The contract includes URL and SSRF filtering, evidence normalization, prompt-injection detection, duplicate/fingerprint checks, bounded inputs and retries, and handling for unavailable sources, conflicting evidence, malformed responses, and binary content. Retrieved web content is treated as untrusted input.

### Demonstration and verification

The Phase 2 audit records:

- Live deployment on GenLayer Studio `studionet` (Chain ID `61999`).
- **Current persistent contract (fresh deployment, 2026-12-03):** `0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb`
- **Current deployment transaction:** `0xf30aaeb792d9be48ad200c6a6b8df52aaea79237810fe6379d8daa05328255cb`
- Deployment lifecycle: `finalized / accepted`; initial `get_registry_stats()` succeeded (empty registry, unpaused).
- **Fresh-contract live smoke test (2026-12-03):** example `accepted_multi_source_release` submitted and evaluated successfully; tx `0x79c580caf866b7f90b3e146788df88b11b9e9ebf8c3d9ebaa7e5cedc131f143b`; claim `ecr-000001-86f7647dc2`; lifecycle `decided / accepted`; final status `ACCEPTED`, confidence and source agreement both 10000 bps, 2 available sources, 0 unavailable, 0 contradictions, and 1 evaluation attempt. The example script read the persisted claim back from the deployed contract.
- Historical earlier deployment: `0x16e066f60bf6db0cbC07B020A4A1CC2110352D54` (tx `0x2f02bee7715be4fcfa81da09d3a69f0f7654abd69b550735e8d713d69ee5f8aa`); this is not the current deployment.
- Historical Phase 2 baseline direct suite: 25/25 passed.
- Follow-up hardening branch `1e54aab1d7f509965092e6034fafed88ac998884` was verified locally: 25 direct tests passed (3 deselected), flake8/py_compile/mypy passed, focused Studionet integration 1/1 passed, and full Studionet integration 3/3 passed.
- The hardening was merged into `main` via [PR #1](https://github.com/Prashantmegh/evidence-consensus-registry/pull/1), merge commit `c52da1bfb2ce36c1a2bf5f0ab581854b9d95cb6e`.
- **Deployment status:** The merged contract has now been freshly deployed to persistent Studionet at the current address listed above. The earlier address is retained only for deployment history.
- Live test scenarios include accepted, rejected, inconclusive, unavailable evidence, conflicting evidence, and prompt-injection exclusion.

Detailed commands, test names, transaction references, smoke-test results, and limitations are documented in [FINAL_AUDIT.md](FINAL_AUDIT.md).

### Known verification limits

The audit environment could not resolve the Bradbury RPC hostname, and local Docker Localnet / `genvm-lint` tooling was unavailable. Those environments are not claimed as verified. The submission's live network evidence is from `studionet`.


### Reviewer demo

See the [3-minute Demo Guide](DEMO_GUIDE.md) for the reviewer walkthrough, live Studionet deployment details, verified accepted-claim transaction, reproduction command, architecture highlights, security controls, and verification limitations.

### Key files

- `contracts/evidence_consensus_registry.py` — contract implementation
- `ARCHITECTURE.md` — consensus design and threat model
- `API.md` — public methods and outcome semantics
- `tests/` — direct and network integration tests
- `FINAL_AUDIT.md` — detailed verification record


### Final adversarial verification (Studionet)

The latest persistent contract `0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb` passed the injection-only evidence test.

- Transaction: `0x5360eb7acbaf2bf268424d0ce37507e883b909a7fb5754f4ff1a81f961b173b5`
- Claim ID: `ecr-000002-0ac5731172`
- Persisted result: `INCONCLUSIVE`, confidence 5000 bps, agreement 0 bps.
- The only available source was marked injection-suspected, neutralized (`NEUTRAL`), and assigned zero relevance.

PR #3 has been merged into main. This is targeted end-to-end verification, not a full security certification.
