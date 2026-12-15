---
name: Archetype registry expansion — 7 → 12 (locked 2026-04-20)
description: Canonical archetype registry expands from 7 to 12 by adding Creator, Artist, Therapist, Explorer, and Jester. Locked 2026-04-20. Topology amendment to Creative OS §7 required alongside registry amendment.
type: project
originSessionId: 5d42e000-1944-4cc7-b650-794958c1e656
---
**Decision (locked 2026-04-20):** amend `context/governance/agent_definition_schema.md` §4 registry from 7 → 12 archetypes by adding **Creator, Artist, Therapist, Explorer, Jester**. Generic Steward (from Creative OS §7's nine) is NOT added — canonical split into Steward of Process + Steward of Systems stays.

**The 12:**

| # | Archetype | Universal Boundary |
|---|---|---|
| 1 | Weaver | Makes the work — integrates existing material |
| 2 | Creator | Originates — zero-to-one, no prior material |
| 3 | Artist | Gives form — shapes how the work lands |
| 4 | Teacher | Distributes — carries work outward |
| 5 | Mystic | Senses in place — reads ambient state |
| 6 | Explorer | Moves to acquire — reconnaissance |
| 7 | Therapist | Repairs — restores after rupture |
| 8 | Protector | Defends positioning — guards against drift |
| 9 | Sovereign | Decides direction — move or integrate |
| 10 | Steward of Process | Holds the workflow |
| 11 | Steward of Systems | Holds the infrastructure |
| 12 | Jester | Tests the frame — productive dissent, challenges premise |

**Structural rationale — six functional pairs:**

- Generative: Creator / Weaver (make new / integrate existing)
- Form & reach: Artist / Teacher (shape how it lands / distribute)
- Perception: Mystic / Explorer (sense in place / move to acquire)
- Care: Therapist / Protector (repair harm / defend against harm)
- Authority: Sovereign / Jester (decide direction / test whether decision still holds)
- Substrate: Steward of Process / Steward of Systems (hold workflow / hold infrastructure)

Each pair handles one polarity the system cannot collapse without losing capability. This is the structural argument for 12 — not numerology. Every role has a counterpart that keeps it honest.

**Why Jester specifically earns slot 12 (the load-bearing addition):**

Continuous-drift detection had no archetypal owner in the 7 or the proposed 11. Nobody was asking "has this consent artifact drifted from community intent?" — the question surfaced only after a complaint. This gap was not visible earlier because surfacing capabilities via the ticket system didn't reveal it; it appeared only when the Creative OS §7 topology was mapped against Jungian/Pearson 12 and the adversarial-internal function turned out to be missing.

Jester unlocks:
- Continuous-drift detection as a structural function (not reactive)
- Internal red-team / productive-dissent as a first-class role
- Sovereign/Jester dialectic — Sovereign decides; Jester later asks "is this still the right call?" Makes Arbiter decisions auditable against their own history.

**Not:**
- Jester is NOT comic relief or satire.
- Jester is NOT Outlaw (rule-breaker / bypass) — Outlaw was rejected as contradicting OBEXGATE's enforcement posture.
- Jester challenges the premise, not the authority.

**How to apply:**

- When architect brief is drafted, lead with the "latent capability surfacing" framing, not "we need more archetypes." The topology underspecified the registry; registration closes the gap.
- Jester requires a **Creative OS §7 topology amendment** (adds Jester to the 9 candidates — becomes 10 with generic Steward staying collapsed into the canonical split). This is the heavier lift; it's not registry-only.
- Boundary definitions between new and existing archetypes must be bright-line before the amendment lands — ambiguity produces signal-routing thrash. Candidate rules:
  - Creator = no prior material / Weaver = integrates existing
  - Artist = pre-distribution form-giving / Teacher = distribution
  - Explorer = moves to acquire / Mystic = senses in place
  - Therapist = repair signals (primary vs. supporting status TBD)
  - Jester = challenges premise / Protector = defends positioning (different posture: questioning vs. defending)
- Do not amend `runtime/resolution/domain_adapter.py` (currently pinned at 7 static specs) until the architect brief is agreed and `signal_engine.py` §5 mapping decided.
- `/client` pipeline will regenerate 12 domain-adapted agents per profile instead of 7 once amendment lands.

**Non-reasons:**
- Not driven by external ask (IDA / Niti Logic).
- Not numerology — 12 because each role needs a counterpart, not because Jung used 12.
- Not a refactor or cleanup.

**Drivers:**
- Internal system coherence — topology (§7) and registry (§4) were inconsistent.
- Latent-capability surfacing — drift detection, form-giving, repair, origination, reconnaissance all had implied homes that couldn't be executed against.
- OBEXGATE's adversarial thesis needs an internal challenger role; Jester fills it without creating bypass legitimacy.

**Governance amendment scope (not started):**

1. `context/governance/agent_definition_schema.md` §4 — registry 7 → 12; §4.1 immutability rewritten.
2. `context/governance/agent_definition_schema.md` §5 — signal-to-archetype mapping extended.
3. `context/governance/creative_os_topology.md` §7 — 9 → 10 candidates (Jester added; generic Steward removed from candidate list, remains split in canonical).
4. `runtime/signal/signal_engine.py` — mapping update matching §5.
5. `runtime/resolution/domain_adapter.py` — 7 → 12 static agent specs.
6. `/client` pipeline — regenerates 12 client agents per profile.

Ticket not yet opened. Candidate for inclusion in WQ-UNI-339 (reconcile pre-governance surfaces) or separate architect-stage ticket — decision open.
