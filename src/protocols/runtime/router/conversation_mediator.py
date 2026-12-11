"""
InnerLight Conversation Mediation Layer v1

Implements the pre-model mediation pipeline defined in:
  context/router/conversation_mediation_contract.md

Pipeline steps (applied in order before model generation):
  1. Runtime State Context Injection
  2. Agent Activation Gating
  3. OS Persona Constraints

Scope boundary:
  - Governs non-command input only.
  - Does not modify command routing, command validation, or slash-command dispatch.
  - Does not implement full agent orchestration, multi-step conversation workflows,
    or persistent memory/state management.
  - This is a minimal v1 implementation aligned to contract Section 4 and 8.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from src.protocols.runtime.signal.signal_engine import SignalContext, SignalEngine

JSONDict = dict[str, Any]

# Module-level engine instance — stateless; safe to share across calls.
_signal_engine = SignalEngine()


# Turn classification values — derived inline during mediation.
# No contract expansion required; derivation is OS-state-driven only.
TURN_CLASS_COMMAND_FOLLOWUP = "command_followup"
TURN_CLASS_SYSTEM_QUERY = "system_query"
TURN_CLASS_GENERAL = "general_conversation"

# Keywords that signal the user is asking about InnerLight OS state.
# Pattern-based and OS-vocabulary-anchored, not NLP inference.
_SYSTEM_QUERY_TOKENS: frozenset[str] = frozenset(
    {
        "runtime",
        "debug",
        "verify",
        "innerlight",
        "host",
        "adapter",
        "fingerprint",
        "kernel",
        "ingress",
        "router",
        "your state",
        "system state",
        "what host",
        "what model",
    }
)


@dataclass
class MediationContext:
    """
    Output of the v1 mediation pipeline.

    Carries the resolved OS context that must be in place before the model
    generates a response to non-command input.
    """

    # Step 1: injected runtime state fields (active and resolved only)
    runtime_state: JSONDict = field(default_factory=dict)

    # Step 2: agent activation gate output
    agent_activation_resolved: bool = False
    active_agent: str = ""

    # Step 3: OS-level persona constraints
    persona_constraints: JSONDict = field(default_factory=dict)

    # Turn classification — derived inline, OS-state-driven.
    # Values: command_followup | system_query | general_conversation
    turn_class: str = TURN_CLASS_GENERAL

    # Step 5: Signal pipeline output.
    # Populated only for general_conversation turns (signal engine scope).
    # Must not be exposed to the user or included in response text.
    signal_context: Optional[SignalContext] = None

    # Sentinel: confirms mediation was applied (replaces bare passthrough marker)
    mediation_applied: bool = True


class ConversationMediator:
    """
    Minimal v1 InnerLight OS conversation mediation layer.

    Applies the three ordered steps from the conversation_mediation_contract
    before non-command input reaches the model.  Each step is bounded and
    explicit; none may be skipped or delegated to the model.
    """

    def mediate(
        self,
        raw_input: str,
        *,
        runtime_health_state: Optional[JSONDict] = None,
        host_environment: Optional[JSONDict] = None,
        prior_signal: Optional[str] = None,
    ) -> MediationContext:
        """
        Execute the full mediation pipeline and return a MediationContext.

        This method does not call the conversation handler or the model.
        Downstream code is responsible for forwarding the enriched context
        to whatever generates the response.

        Args:
            raw_input: The non-command user message (passed for future use;
                       not modified by mediation).
            runtime_health_state: Current OS runtime health dict from HostRouter.
            host_environment: Resolved host environment dict from HostRouter.
            prior_signal: The signal category from the previous clarification
                          turn, if one occurred.  Forwarded to SignalEngine for
                          persistence scoring.  None when no prior signal.

        Returns:
            MediationContext with all mediation steps applied.
        """
        health = runtime_health_state or {}
        env = host_environment or {}

        ctx = MediationContext()

        # Step 1 — Runtime State Context Injection
        ctx = self._inject_runtime_state(ctx, health)

        # Step 2 — Agent Activation Gating
        ctx = self._resolve_agent_activation(ctx, health)

        # Step 3 — OS Persona Constraints
        ctx = self._apply_persona_constraints(ctx, env)

        # Step 4 — Turn Classification (inline, OS-state-driven)
        # Derives turn_class from runtime state and input tokens.
        # No NLP inference. No model involvement. Pure OS-state pattern match.
        ctx = self._classify_turn(ctx, raw_input, health)

        # Step 5 — Signal Pipeline (general_conversation turns only)
        # Signal engine scope: non-command conversational input.
        # system_query and command_followup turns are not signal-processed.
        if ctx.turn_class == TURN_CLASS_GENERAL:
            ctx = self._run_signal_pipeline(ctx, raw_input, prior_signal=prior_signal)

        return ctx

    # ------------------------------------------------------------------
    # Step 1: Runtime State Context Injection
    # ------------------------------------------------------------------

    def _inject_runtime_state(
        self, ctx: MediationContext, health: JSONDict
    ) -> MediationContext:
        """
        Inject currently active and resolved runtime state into the mediation context.

        Contract rule: inject only state that is active and resolved.
        Do not inject stale, expired, or unresolved state.
        """
        injected: JSONDict = {}

        # Core runtime identity — included only when resolved (non-empty,
        # non-placeholder values).
        _UNRESOLVED = {"", "host_unspecified", "default", "none"}
        for key in (
            "runtime_fingerprint",
            "runtime_build",
            "runtime_run_id",
            "runtime_model_host",
            "runtime_adapter",
            "runtime_kernel_profile",
            "runtime_loop",
            "command_layer",
        ):
            value = health.get(key)
            if value and value not in _UNRESOLVED:
                injected[key] = value

        # Last successful command context — relevant when a command recently
        # completed and conversation follows immediately.
        last_cmd = health.get("last_successful_command")
        if last_cmd:
            injected["last_successful_command"] = last_cmd

        ctx.runtime_state = injected
        return ctx

    # ------------------------------------------------------------------
    # Step 2: Agent Activation Gating
    # ------------------------------------------------------------------

    def _resolve_agent_activation(
        self, ctx: MediationContext, health: JSONDict
    ) -> MediationContext:
        """
        Determine whether a specialized agent is currently active.

        Contract rule: activation is determined by OS state only — not inferred
        from conversational content.  Unresolved agent context must not silently
        default to base mode without an explicit decision.

        WQ-078: reads `agent_topology` from runtime health state as the
        OS-level agent activation indicator. Replaces `multi_agent_execution`.
        """
        agent_topology = health.get("agent_topology", "none")
        _INACTIVE = {"none", "declared", "", None}

        active_agent = "" if agent_topology in _INACTIVE else str(agent_topology)

        ctx.active_agent = active_agent
        ctx.agent_activation_resolved = True
        return ctx

    # ------------------------------------------------------------------
    # Step 3: OS Persona Constraints
    # ------------------------------------------------------------------

    def _apply_persona_constraints(
        self, ctx: MediationContext, env: JSONDict
    ) -> MediationContext:
        """
        Derive and record OS-level persona constraints for the current context.

        Contract rule: constraints are OS-level, not model-level.  They must
        be applied before model generation and must not vary based on
        conversational tone or user pressure.  OS identity must be preserved
        across all non-command turns.
        """
        constraints: JSONDict = {}

        # Host / adapter identity
        host = env.get("host") or env.get("model_host", "")
        if host:
            constraints["host"] = str(host)

        # Delivery mode shapes scope constraints
        delivery_mode = env.get("delivery_mode", "")
        if delivery_mode:
            constraints["delivery_mode"] = str(delivery_mode)

        # OS identity constraint — always present; must survive all turns
        constraints["os_identity"] = "InnerLight"

        ctx.persona_constraints = constraints
        return ctx

    # ------------------------------------------------------------------
    # Step 4: Turn Classification
    # ------------------------------------------------------------------

    def _classify_turn(
        self,
        ctx: MediationContext,
        raw_input: str,
        health: JSONDict,
    ) -> MediationContext:
        """
        Derive turn_class from OS state and input token patterns.

        Classification rules (evaluated in priority order):

        1. command_followup
           A command recently executed successfully (last_successful_command is
           non-empty in runtime health state).  The turn is contextually
           downstream of that command.

        2. system_query
           The user's input contains OS-vocabulary tokens that indicate they
           are asking about InnerLight runtime state, host identity, or system
           behavior.  Detection is token-based, not NLP inference.

        3. general_conversation
           Default.  No OS-state trigger matched.

        Contract rules:
        - Classification is determined by OS state only.
        - Model must not infer or override turn_class.
        - No token matching against user intent — only against OS vocabulary.
        """
        # Rule 1: system_query — OS vocabulary token match takes first priority.
        # A question about system state is always a system_query, even after a command.
        # This must run before command_followup so post-command OS questions are
        # not misclassified as followups.
        normalised = raw_input.lower()
        for token in _SYSTEM_QUERY_TOKENS:
            if token in normalised:
                ctx.turn_class = TURN_CLASS_SYSTEM_QUERY
                return ctx

        # Rule 2: command_followup — prior command context is available.
        # Only applies when the input does not signal OS-state intent.
        last_cmd = str(health.get("last_successful_command") or "").strip()
        if last_cmd:
            ctx.turn_class = TURN_CLASS_COMMAND_FOLLOWUP
            return ctx

        # Rule 3: general_conversation — default.
        ctx.turn_class = TURN_CLASS_GENERAL
        return ctx

    # ------------------------------------------------------------------
    # Step 5: Signal Pipeline
    # ------------------------------------------------------------------

    def _run_signal_pipeline(
        self,
        ctx: MediationContext,
        raw_input: str,
        *,
        prior_signal: Optional[str] = None,
    ) -> MediationContext:
        """
        Run the InnerLight Signal Processing Pipeline for general_conversation turns.

        Calls SignalEngine.process() and attaches the resulting SignalContext
        to the MediationContext.  The SignalContext must be forwarded to the
        response layer before model generation.

        Scope boundary (from signal_engine.py):
          - Governs non-command conversational input only.
          - Does not expose signal logic, archetype labels, or mechanics to user.
          - Does not blend signals or produce multi-branch responses.
          - Does not call the model; does not generate response text.

        Args:
            ctx:           In-progress MediationContext (turn_class already set).
            raw_input:     The raw non-command user message.
            prior_signal:  Signal category from the previous clarification turn,
                           or None when no prior signal is available.

        Returns:
            MediationContext with signal_context populated.
        """
        ctx.signal_context = _signal_engine.process(
            raw_input,
            prior_signal=prior_signal,
        )
        return ctx
