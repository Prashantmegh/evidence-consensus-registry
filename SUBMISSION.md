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
- Persistent state is updated only after the consensus call succeeds.
- `INCONCLUSIVE` claims support bounded re-evaluation; finalized `ACCEPTED` and `REJECTED` outcomes are immutable.

### Security and fault handling

The contract includes URL and SSRF filtering, evidence normalization, prompt-injection detection, duplicate/fingerprint checks, bounded inputs and retries, and handling for unavailable sources, conflicting evidence, malformed responses, and binary content. Retrieved web content is treated as untrusted input.

### Demonstration and verification

The Phase 2 audit records:

- Live deployment on GenLayer Studio `studionet` (Chain ID `61999`).
- Deployed contract: `0x16e066f60bf6db0cbC07B020A4A1CC2110352D54`
- Deployment transaction: `0x2f02bee7715be4fcfa81da09d3a69f0f7654abd69b550735e8d713d69ee5f8aa`
- 23/23 direct tests passed, including security and validator-rejection scenarios.
- 3/3 network integration tests passed on `studionet`.
- Live scenarios covered accepted, rejected, inconclusive, unavailable evidence, conflicting evidence, and prompt-injection handling.

Detailed commands, test names, transaction references, and limitations are documented in [FINAL_AUDIT.md](FINAL_AUDIT.md).

### Known verification limits

The audit environment could not resolve the Bradbury RPC hostname, and local Docker Localnet / `genvm-lint` tooling was unavailable. Those environments are not claimed as verified. The submission's live network evidence is from `studionet`.

### Key files

- `contracts/evidence_consensus_registry.py` — contract implementation
- `ARCHITECTURE.md` — consensus design and threat model
- `API.md` — public methods and outcome semantics
- `tests/` — direct and network integration tests
- `FINAL_AUDIT.md` — detailed verification record
