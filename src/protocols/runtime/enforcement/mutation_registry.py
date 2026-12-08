"""
WQ-100 — Mutation Surface Registry Enforcement
WQ-104 — Runtime Self-Defense: ASSERT_MUTATION_REGISTERED

context authority: context/schemas/mutation_surface_registry.md
                     context/schemas/self_defense_assertions.md

Provides:
  - REGISTERED_MUTATIONS: frozenset of all 30 registered MUT-IDs (MUT-001..MUT-030)
  - UnregisteredMutationError: hard-fail exception for unregistered mutations
  - assert_mutation_registered(): enforcement function — raises on any unregistered mutation
"""

from __future__ import annotations


class UnregisteredMutationError(RuntimeError):
    """
    Raised when a forward-affecting app_state mutation is not in the
    context mutation surface registry (WQ-100).

    Hard-fail only — must not be caught and suppressed.
    """


# All 30 registered mutations from context/schemas/mutation_surface_registry.md
REGISTERED_MUTATIONS: frozenset[str] = frozenset(
    {
        "MUT-001",  # last_integrity_result — _check_integrity()
        "MUT-002",  # last_admissibility_result — evaluate_pre_routing()
        "MUT-003",  # command_mode_active = True — _route_command()
        "MUT-004",  # command_mode_active = False — _route_command() finally
        "MUT-005",  # last_admissibility_result — evaluate_commit_boundary() (conv)
        "MUT-006",  # pending_attestation — _route_conversation()
        "MUT-007",  # dispatch_cleared = True — _route_conversation()
        "MUT-008",  # last_admissibility_result — evaluate_commit_boundary() (cmd)
        "MUT-009",  # pending_attestation — _route_command()
        "MUT-010",  # dispatch_cleared = True — _route_command()
        "MUT-011",  # pending_confirmation = None — _route_conversation()
        "MUT-012",  # last_extraction_turn — _route_conversation()
        "MUT-013",  # last_admissibility_result — evaluate_commit_boundary() (sys)
        "MUT-014",  # prior_signal — _route_conversation()
        "MUT-015",  # last_continuation_verdict — _route_conversation()
        "MUT-016",  # active_experiment = None — _route_conversation()
        "MUT-017",  # active_experiment = Record — _route_conversation()
        "MUT-018",  # pending_attestation — _dispatch() pre-path
        "MUT-019",  # dispatch_cleared = True — _dispatch() pre-path
        "MUT-020",  # dispatch_cleared = False — _dispatch() consume
        "MUT-021",  # pending_attestation = None — _dispatch() consume
        "MUT-022",  # last_permission_decision — _check_permission()
        "MUT-023",  # pending_confirmation — _check_permission()
        "MUT-024",  # last_integrity_result — _check_integrity()
        "MUT-025",  # active_skill = skill — _execute_skill()
        "MUT-026",  # active_skill = None — _execute_skill() finally
        "MUT-027",  # dispatch_cleared = False — neutralize_influence_on_block()
        "MUT-028",  # pending_attestation = None — neutralize_influence_on_block()
        "MUT-029",  # dispatch_cleared = False — validate_post_execution()
        "MUT-030",  # pending_attestation = None — validate_post_execution()
    }
)


def assert_mutation_registered(mut_id: str, field: str) -> None:
    """
    ASSERT_MUTATION_REGISTERED — WQ-104 assertion point 1.

    Must be called before every forward-affecting app_state mutation.
    Hard-fails with UnregisteredMutationError if mut_id is not in registry.

    Non-blocking mode: prohibited.
    Suppression: prohibited — callers must not catch UnregisteredMutationError.
    """
    if mut_id not in REGISTERED_MUTATIONS:
        raise UnregisteredMutationError(
            f"mutation '{mut_id}' on field '{field}' is not in the "
            f"context mutation surface registry (WQ-100)"
        )
