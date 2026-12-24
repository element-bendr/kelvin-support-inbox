# Executor Routing Reference

Route work by ambiguity, coupling, blast radius, and required tool capability, not by task length or a hard-coded model brand.

| Executor class | Best fit |
| --- | --- |
| Deterministic / low-cost worker | bounded tests, scans, extraction, classification, repetitive verification |
| Localized implementer | low-ambiguity, isolated implementation with narrow ownership |
| Primary reasoning implementer | substantial implementation, debugging, coupled analysis |
| Architecture / final-review reasoner | ambiguity resolution, cross-system integration, risky decisions, coordination, final certification review |

## Rules

- Escalate because a decision is ambiguous, coupled, security-sensitive, or high-blast-radius, not merely because it is long.
- Mechanical large work may remain bounded delegated work.
- Small authentication, schema, deployment, or production-control changes may deserve stronger review.
- Delegated work receives fresh bounded context and explicit ownership.
- Delegated work returns a completion report rather than transcript inheritance.
- The coordinator should consume summarized evidence when raw output is unnecessary.
- Project-local policy may map these executor classes to whatever approved models/tools are currently available.
