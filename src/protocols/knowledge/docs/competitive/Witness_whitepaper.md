# Witness Core Abstraction:

## A Structural Constraint for Independent Verification in Computational Systems

**Montanez, Felix**
Co-Founder, OBEXGATE
ORCID: 0009-0002-9858-9978

April 2026
Working Paper

---

## Abstract

The Witness Core Abstraction defines a structural constraint for systems that produce consequential claims: verification must be independent from the execution path that produces those claims.

A _consequential claim_ is any system output that can directly or indirectly influence a real-world or persistent system state. A _final verifier_ is the authority whose decision determines whether such a claim is admissible into execution or persistence.

This paper introduces a role-separated structure—Deed, Witness, Testimony, and Arbiter—and formalizes structural independence as a necessary condition for trustworthy verification. The abstraction is positioned as a unifying constraint across existing traditions in verifiable computation, provenance, and accountability systems.

The contribution is not a new verification mechanism, but the formalization of independence as a system-level invariant that preserves the distinction between assertion and verification.

---

## Introduction

Systems that produce outputs with real-world consequences are increasingly treated as authoritative without structural guarantees of correctness. Advances in model capability, training data, and compliance frameworks have improved system performance, but have not resolved a more fundamental issue: the collapse of separation between claim production and claim verification.

In many systems, the same execution path that produces an output also evaluates its correctness. This may occur directly, through embedded validation logic, or indirectly through tightly coupled subsystems. Under these conditions, verification can degrade into a restatement of the system’s own assertion.

This failure mode is consistent with established system security principles. Anderson (1972) introduced the concept of a non-circumventable reference validation mechanism, emphasizing that enforcement must remain external to the subject it governs. Saltzer and Schroeder (1975) formalized principles such as _complete mediation_ and _separation of privilege_, requiring that every access be independently validated and that authority not be concentrated.

The Witness Core Abstraction generalizes these principles beyond access control into any system that produces consequential claims. It defines the structural condition under which verification remains independent from the execution path it evaluates.

---

## 1. Core Design Constraint

The Witness Core Abstraction is grounded in the following constraint:

> No system may be the final verifier of its own consequential claims.

Verification must originate from a structurally independent authority.

Structural independence requires that the verifying authority:

- does not share the same execution path as the originating system
- cannot be modified, influenced, or bypassed by that system
- operates under a distinct control or trust domain
- evaluates admissibility based on externally verifiable evidence

If these conditions are not met, verification becomes reducible to assertion.

---

## 2. Threat Model

The abstraction addresses structural failure modes in which verification appears present but lacks independence.

### 2.1 Self-Verification

A system exhibits self-verification when the same execution path both produces and validates a claim. This includes cases where validation logic is embedded within the producing system or directly derived from it.

### 2.2 Partial Verification

Partial verification occurs when only subsets of a claim are independently checked, or when verification depends on assumptions or inputs supplied by the claimant. This creates a false sense of correctness while leaving critical aspects unverified.

### 2.3 Delegated but Coupled Verification

Verification may be delegated to a separate component that appears independent but shares authority roots, state dependencies, or trust assumptions with the claimant. In such cases, verification is structurally coupled despite superficial separation.

These failure modes do not eliminate verification—they degrade its independence.

---

## 3. Witness Tetrad (Structural Roles and Constraints)

The abstraction defines four irreducible roles:

- **Deed** — the originating claim or action
- **Witness** — an independent observer that evaluates the claim
- **Testimony** — evidence produced by the witness
- **Arbiter** — the authority that resolves admissibility based on testimony

These roles are enforcement constraints, not merely conceptual distinctions.

A valid system must ensure that no single component can simultaneously satisfy more than one role within the same execution context.

Formally:

- The **Deed** must not generate its own admissibility criteria
- The **Witness** must not originate the Deed
- The **Testimony** must be independently reproducible or externally verifiable
- The **Arbiter** must not depend solely on internally generated testimony

This separation reflects the principle of separation of duty. When roles collapse, verification authority becomes indistinguishable from execution, eliminating independent validation.

---

## 4. Structural Invariant

The central invariant of the abstraction is:

> Verification authority must not be derivable from the execution path it evaluates.

If a system produces and verifies its own claims, verification reduces to assertion. Assertion without independent verification collapses the distinction between confidence and truth.

The Witness abstraction restores this distinction by requiring that admissibility be determined through independently evaluated evidence.

This aligns with certifying systems, where correctness is not assumed from the producer but must be validated through a separate mechanism.

---

## 5. Scope and Necessity

The Witness Core Abstraction defines a necessary condition for trustworthy verification in systems producing consequential claims.

It does not assert that all systems must implement this structure. Systems may operate correctly under normal conditions without it.

However:

- under adversarial conditions
- under optimization pressure
- or under misaligned incentives

systems lacking structural independence cannot guarantee that verification remains distinct from assertion.

The abstraction therefore defines the boundary between:

- operational correctness
- and verifiable correctness

---

## 6. Relationship to InnerLight OS

Verification-constrained execution systems, such as InnerLight OS (Montanez, 2026), enforce that only admissible states are allowed to become real.

The Witness Core Abstraction defines the structural condition required for such admissibility to be trustworthy:

> the entity evaluating admissibility must be independent from the entity producing the candidate state.

In this relationship:

- InnerLight governs **state admissibility**
- Witness governs **verification independence**

The abstraction is therefore derived from, and validated by, an enforcement system rather than proposed in isolation.

---

## 7. Related Work

The Witness Core Abstraction operates as a unifying structural layer across multiple established domains.

In **verifiable computation**, proof-carrying code (Necula, 1997) and systems such as Pinocchio (Parno et al., 2013) enable untrusted producers to attach machine-checkable proofs to their outputs. These approaches define how correctness can be verified, but do not require that verification authority be structurally independent from the producer.

In **foundational proof systems**, foundational proof-carrying code (Appel, 2001) raises the question of who verifies the verifier. The Witness abstraction generalizes this concern into a system-level invariant.

In **accountability systems**, PeerReview (Haeberlen et al., 2007) provides irrefutable attribution of faulty behavior, while provenance systems (Buneman et al.) enable traceability. These approaches operate after execution and do not constrain verification prior to claim admission.

In **remote attestation**, systems provide externally verifiable evidence of system integrity (Sadeghi et al., 2011). The Witness abstraction aligns with this approach but extends it by requiring independence of the verifying authority itself.

In **secure systems design**, principles such as complete mediation and separation of privilege (Saltzer and Schroeder, 1975) enforce continuous validation and role separation. The Witness abstraction generalizes these principles to systems producing consequential claims.

The contribution of this work is the formalization of independence as a structural invariant across these domains.

---

## 8. Governance Interpretation

Verification independence is not only a technical property—it is a governance condition.

A system may:

- satisfy compliance requirements
- produce audit artifacts
- demonstrate process adherence

while still lacking independent verification.

In such systems:

- verification authority cannot be externally resolved
- errors may persist without challenge
- accountability may diffuse across system boundaries

Policy and audit mechanisms remain necessary. However:

> policy or audit alone cannot substitute for independent verification.

Without structural independence, governance mechanisms cannot meaningfully distinguish assertion from verified truth.

---

## 9. Boundary Cases

Not all forms of redundancy or review satisfy the Witness Core Abstraction.

- **Multiple models** within the same system do not constitute independence if they share execution context or control boundaries
- **Human-in-the-loop validation** does not satisfy independence if based solely on system-generated evidence
- **Internal consensus mechanisms** do not qualify if all participants share the same authority domain
- **Self-generated logs or proofs** do not satisfy testimony requirements unless independently reproducible

Independence is not multiplicity. It is structural separation of authority.

---

## 10. Failure Modes

Systems that violate the abstraction exhibit consistent structural failure patterns:

- **Self-certification loops**, where claims are validated within their own execution context
- **Authority collapse**, where no distinction exists between claim production and verification
- **Undetectable drift**, where verification degrades without externally observable signals
- **Accountability diffusion**, where no independent authority can resolve correctness

These failures cannot be reliably prevented through policy or audit alone. Such mechanisms may detect violations, but do not eliminate the structural condition that enables them.

Mitigation without structural separation remains reactive rather than enforceable.

---

## Conclusion

The Witness Core Abstraction defines a structural constraint for independent verification in systems producing consequential claims.

Its contribution is specific:

- to define the separation required between claim production and verification
- to formalize independence as a system-level invariant
- to unify existing verification, accountability, and provenance traditions

Systems that satisfy this constraint preserve the distinction between assertion and verification. Systems that do not remain vulnerable to self-certification and authority collapse.

---

## References

- Montanez, F. (2026). InnerLight OS. Zenodo. https://doi.org/10.5281/zenodo.19483455
- Necula, G. (1997). Proof-Carrying Code. https://doi.org/10.1145/263699.263712
- Appel, A. (2001). Foundational Proof-Carrying Code. https://doi.org/10.1109/lics.2001.932501
- Parno et al. (2013). Pinocchio: Verifiable Computation. https://doi.org/10.1109/sp.2013.47
- Haeberlen et al. (2007). PeerReview. https://doi.org/10.1145/1294261.1294279
- Sadeghi et al. (2011). Remote Attestation. https://doi.org/10.1007/s10207-011-0124-7
- Buneman et al. Provenance in Databases. https://doi.org/10.1561/1800000010
- Lampson, B. (1997). Protection. https://doi.org/10.1109/csfw.1997.596811
- Laurie et al. (2014). Certificate Transparency. https://doi.org/10.1145/2659897
