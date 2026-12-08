"""
InnerLight Signal Runtime Engine

Implements the signal processing pipeline defined in:
  InnerLight_Claude_Handoff.md — Sections 3–9

Pipeline steps (applied in order before model generation):
  1. Read       — identify candidate signals from input
  2. Clarify    — if dominant signal unclear, return clarification needed
  3. Self-evaluate — apply Movement / Persistence / Irreducibility tests
  4. Collapse   — select one dominant signal; discard all others
  5. Archetype mapping — map dominant signal to context archetype
  6. Response construction — determine response type (clarify / reflect / resolve)

Scope boundary:
  - Governs non-command conversational input only.
  - Does not expose signal logic, archetype labels, or runtime mechanics to the user.
  - Does not blend signals or produce multi-branch responses.
  - Produces a SignalContext consumed upstream before model generation.
  - Does not call the model; does not generate response text.

Signal categories (context):
  decision | boundary | creation | care | insight |
  origination | form | reconnaissance | repair | dissent

Archetype mapping (fixed, never changes):
  decision       → Sovereign
  boundary       → Protector
  creation       → Weaver
  care           → Steward
  insight        → Mystic
  origination    → Creator
  form           → Artist
  reconnaissance → Explorer
  repair         → Therapist
  dissent        → Jester

Response types (limited to):
  clarify | reflect | resolve
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

# ---------------------------------------------------------------------------
# Constants — context, must not change
# ---------------------------------------------------------------------------

SIGNAL_CATEGORIES: frozenset[str] = frozenset(
    {
        "decision",
        "boundary",
        "creation",
        "care",
        "insight",
        "origination",
        "form",
        "reconnaissance",
        "repair",
        "dissent",
    }
)

# ---------------------------------------------------------------------------
# Arc index — V1 registered arcs
#
# Every arc maps to its tetrad primitives (Deed, Witness, Testimony, Arbiter).
# Arc selection is context-driven, not signal-driven.
# No arc may appear in agent definitions unless it is registered here.
# ---------------------------------------------------------------------------

_V1_ARCS: dict[str, dict] = {
    "certification": {
        "intent": "Confirm a claim, artifact, or state against an external standard.",
        "deed": "Weaver",
        "witness": "Sovereign",
        "testimony": "Attestation record in governance log",
        "arbiter": "QA Tester / Runtime Truth Keeper",
        "sequence": ["Sovereign", "Steward of Systems", "Protector", "Weaver"],
    },
    "drift-response": {
        "intent": "Detect and restore archetype alignment after boundary drift.",
        "deed": "Weaver",
        "witness": "Mystic",
        "testimony": "Before/after archetype alignment records",
        "arbiter": "Runtime Truth Keeper",
        "sequence": ["Mystic", "Protector", "Steward of Systems", "Sovereign", "Weaver"],
    },
    "consent-withdrawal": {
        "intent": "Process and confirm formal withdrawal of consent.",
        "deed": "Steward of Systems",
        "witness": "Sovereign",
        "testimony": "Revocation record + confirmation to user",
        "arbiter": "Runtime Truth Keeper",
        "sequence": ["Sovereign", "Steward of Process", "Protector", "Steward of Systems", "Teacher"],
    },
    "witness-tetrad": {
        "intent": "Complete full Deed -> Witness -> Testimony -> Arbiter cycle.",
        "deed": "Weaver",
        "witness": "Sovereign",
        "testimony": "Steward of Process artifact + Protector validation",
        "arbiter": "QA Tester / Runtime Truth Keeper",
        "sequence": ["Weaver", "Sovereign", "Steward of Process", "Protector"],
    },
}

# Registered arc names — canonical vocabulary for validation.
V1_ARC_NAMES: frozenset[str] = frozenset(_V1_ARCS.keys())

# ---------------------------------------------------------------------------
# Constants — context, must not change
# ---------------------------------------------------------------------------

SIGNAL_CATEGORIES: frozenset[str] = frozenset(
    {
        "decision",
        "boundary",
        "creation",
        "care",
        "insight",
        "origination",
        "form",
        "reconnaissance",
        "repair",
        "dissent",
    }
)

# Archetype map: signal category → archetype name
# Fixed per spec. Never duplicated, never extended at runtime.
_ARCHETYPE_MAP: dict[str, str] = {
    "decision": "Sovereign",
    "boundary": "Protector",
    "creation": "Weaver",
    "care": "Steward",
    "insight": "Mystic",
    "origination": "Creator",
    "form": "Artist",
    "reconnaissance": "Explorer",
    "repair": "Therapist",
    "dissent": "Jester",
}

# Token sets per signal category — pattern-based, OS-vocabulary-anchored.
# These are heuristic indicators only; signal selection is not NLP inference.
# Weak matches produce low confidence; self-evaluation gates dominance.
_SIGNAL_TOKENS: dict[str, frozenset[str]] = {
    "decision": frozenset(
        {
            "decide",
            "decision",
            "choose",
            "choice",
            "option",
            "should i",
            "which path",
            "direction",
            "commit",
            "pick",
            "go with",
            "move forward",
            "unsure",
            "stuck on",
            "confused about what",
            "which one",
            "or stay",
            "or leave",
        }
    ),
    "boundary": frozenset(
        {
            "boundary",
            "limit",
            "stop this",
            "enough",
            "protect",
            "my space",
            "too much",
            "drained",
            "pushed",
            "pressured",
            "can't keep",
            "say no",
            "stand up",
            "holding it all",
            "exhausted by",
            "depleted",
            "overextended",
        }
    ),
    "creation": frozenset(
        {
            "create",
            "build",
            "design",
            "launch",
            "write",
            "start a",
            "project",
            "idea",
            "vision",
            "product",
            "new thing",
            "bring to life",
            "ship",
            "develop",
            "craft",
            "initiate",
            "start building",
            "want to make",
        }
    ),
    "care": frozenset(
        {
            "care for",
            "caring for",
            "support someone",
            "relationship",
            "feeling hurt",
            "someone i love",
            "someone i care",
            "connection",
            "grief",
            "loss",
            "healing",
            "tender",
            "worried about someone",
            "holding space",
            "someone is struggling",
            "someone close",
            "loved one",
        }
    ),
    "insight": frozenset(
        {
            "understand",
            "meaning",
            "pattern",
            "realize",
            "see clearly",
            "what is this",
            "why do i",
            "questioning",
            "truth about",
            "deeper",
            "root of",
            "perspective",
            "reflection on",
            "thinking about why",
            "what does it mean",
            "trying to see",
        }
    ),
}

# Dominance confidence threshold — a signal must score at or above this
# value across all three self-evaluation tests to be considered dominant.
_DOMINANCE_THRESHOLD: float = 0.5


@dataclass
class ArcResolutionContext:
    """
    Context object carrying signals and flags used by arc_resolution().

    Arc selection is context-driven.  Only the signal category is required;
    all other fields are optional flags that direct arc selection when set.
    """

    signal_category: str
    is_validation_ticket: bool = False
    has_drift_flag: bool = False
    is_attestation_gate: bool = False
    is_p0_integrity: bool = False

# Single-signal certainty threshold — if the top candidate exceeds this
# margin over the second candidate, clarification is skipped.
_CLARITY_MARGIN: float = 0.15

# ---------------------------------------------------------------------------
# Extended vocabulary — phrase patterns, situation cues, bonus pairs.
#
# Added to support natural charged-moment language (WQ-059 / attraction model).
# Three deterministic layers that complement _SIGNAL_TOKENS without replacing
# the token layer or any step of the self-evaluation pipeline.
#
# Scoring weights (combined raw_score stays 0.0–1.0):
#   direct token match  — existing normalized fraction formula
#   phrase pattern hit  — 0.4 per match (phrases are specific; strong signal)
#   situation cue hit   — 0.1 per match (accumulates; capped at 0.5 total)
#   bonus pair hit      — 0.2 per pair (capped at 0.4 total)
# ---------------------------------------------------------------------------

# Multi-word phrase patterns — natural charged-moment phrasing mapped to signal.
# Matched as substrings of lowercased input.
_SIGNAL_PHRASES: dict[str, list[str]] = {
    "boundary": [
        # --- existing ---
        "dismissed everything i said",
        "dismissed what i said",
        "talked over me",
        "crossed a line",
        "pushed past my no",
        "don't know how to respond",
        "i need to say something",
        "i should have said something",
        "made me feel small",
        "they keep doing this",
        "overrode my input",
        "ignored everything i said",
        "don't know whether to let it go",
        "i feel exposed",
        "i need space from this",
        "bracing for that conversation",
        # --- WQ-062 expansion ---
        "line being crossed",
        "i said no and they",
        "they went ahead without me",
        "i keep getting cut off",
        "i felt bulldozed",
        "they made the decision without me",
        "i feel like i can't say no",
        "not okay with how this went",
        "i felt invisible in that room",
        "i need to hold this line",
        "i feel like i have no say",
        "my no wasn't respected",
        "they keep minimizing what i said",
        "i need to push back on this",
        "i felt controlled in that",
        "every time i try to say something",
        "they act like my opinion doesn't matter",
        "i feel walked over",
        "i can't keep letting this slide",
        "i don't feel safe disagreeing",
    ],
    "decision": [
        # --- existing ---
        "don't trust my read",
        "don't trust my own read",
        "i have to decide",
        "say yes or no",
        "need to say yes or no",
        "i'm torn",
        "i keep going back and forth",
        "right move is",
        "second guessing myself",
        "second-guessing myself",
        "afraid to choose wrong",
        "part of me wants to",
        "i feel rushed",
        "need clarity before i commit",
        "can't tell if this is right",
        "don't know what the right",
        # --- WQ-062 expansion ---
        "don't know which way to go",
        "i can't make up my mind",
        "keep weighing the options",
        "every option feels wrong",
        "i can't land on anything",
        "paralyzed by this",
        "i keep changing my mind",
        "too afraid to get this wrong",
        "i've been putting this decision off",
        "i need to commit to something",
        "i can't see clearly on this",
        "i don't want to regret this",
        "the stakes feel too high to get wrong",
        "i overthink every angle",
        "can't pick a direction",
        "i'm avoiding the decision",
        "nothing feels like the right move",
        "i don't know how to proceed",
        "can't think straight about this",
        "i keep second guessing every option",
    ],
    "creation": [
        # --- existing ---
        "keep starting and stopping",
        "i keep starting",
        "keep starting this",
        "can't get traction",
        "can't get this moving",
        "i'm stuck on this",
        "i keep circling",
        "want to make this happen",
        "can't get myself to begin",
        "lose momentum",
        "won't come together",
        "i keep abandoning",
        "have the idea but",
        # --- WQ-062 expansion ---
        "i can't finish this",
        "i know what i want to make but",
        "i keep hitting a wall on this",
        "never feels ready to ship",
        "i don't know where to start",
        "i started and gave up",
        "the thing won't come out right",
        "i keep restarting this",
        "i know the vision but can't execute",
        "it never feels good enough to share",
        "i keep stalling on this",
        "i want to create but can't",
        "the project is stalled",
        "i can't get into flow",
        "it's sitting there unfinished",
        "i need to just ship this",
        "can't get past the blank page",
        "i've been drafting this for weeks",
        "i keep delaying it",
        "i built it but won't release it",
    ],
    "care": [
        # --- existing ---
        "i'm exhausted",
        "can't keep doing it like this",
        "i need a break",
        "feels like too much",
        "running on empty",
        "i need to slow down",
        "i feel fried",
        "i'm overloaded",
        "don't have capacity",
        "i need to step back",
        "stretched too thin",
        "everything feels heavy",
        "i'm at my limit",
        "i need to recover",
        "pushing too hard",
        "completely drained",
        "totally drained",
        "i'm drained",
        # --- WQ-062 expansion ---
        "i've been putting myself last",
        "nothing left for myself",
        "i need to rest properly",
        "i've been neglecting myself",
        "i haven't had a moment for myself",
        "feel like i'm disappearing",
        "i've been carrying too much alone",
        "i'm not sleeping well",
        "i haven't been taking care of myself",
        "been running on fumes",
        "my body is telling me to stop",
        "i feel worn thin",
        "i need to be gentler with myself",
        "i keep giving and there's nothing left",
        "i need softness right now",
        "there's nothing left in me",
        "i need to stop and breathe",
        "i've been ignoring what i need",
        "i feel depleted at every level",
        "i can't keep running like this",
    ],
    "insight": [
        # --- existing ---
        "something is off",
        "something feels off",
        "fundamentally off",
        "something feels fundamentally off",
        "seeing this differently",
        "not the real issue",
        "the deeper thing is",
        "there's a pattern here",
        "i'm realizing",
        "been misreading this",
        "this isn't about",
        "i need to rethink",
        "whole thing might be structured wrong",
        "i'm noticing a pattern",
        "telling the wrong story",
        "i need to restructure",
        "looking at this the wrong way",
        "been thinking about this wrong",
        "maybe i've been wrong about",
        # --- WQ-062 expansion ---
        "the real issue is",
        "something clicked",
        "i think this is really about",
        "there's something underneath this",
        "this connects to something bigger",
        "the root of this is",
        "i've been chasing the wrong thing",
        "this keeps showing up in my life",
        "the story i've been telling myself",
        "it's not what i thought it was",
        "i see a pattern forming",
        "i've been lying to myself about",
        "the assumption i've been making",
        "this isn't new for me",
        "something shifted for me",
        "i've been focused on the wrong thing",
        "i'm finally seeing what's actually happening",
        "i think i've been avoiding this",
        "i keep repeating this pattern",
        "there's a through-line here",
    ],
}

# Situation cues — single words or short fragments that accumulate low-weight
# signal presence. Useful when no exact phrase matches but context is clear.
_SIGNAL_CUES: dict[str, list[str]] = {
    "boundary": [
        "dismissed",
        "ignored",
        "pressured",
        "steamrolled",
        "respond",
        "overrode",
        "disrespected",
        "exposed",
        "bracing",
        "invalidated",
        "condescending",
        "overwhelmed",
    ],
    "decision": [
        "deadline",
        "offer",
        "commit",
        "torn",
        "hours",
        "choose",
        "choice",
        "clarity",
        "rushed",
        "fork",
        "commitment",
    ],
    "creation": [
        "starting",
        "stopping",
        "traction",
        "momentum",
        "blocked",
        "circling",
        "abandoning",
        "stuck",
        "ship",
        "build",
        "launch",
        "draft",
    ],
    "care": [
        "exhausted",
        "tired",
        "drained",
        "heavy",
        "capacity",
        "recover",
        "depleted",
        "overloaded",
        "stretched",
        "limit",
        "fried",
    ],
    "insight": [
        "pattern",
        "deeper",
        "underneath",
        "underlying",
        "realizing",
        "restructure",
        "mismatch",
        "reframe",
        "misreading",
        "actually",
    ],
}

# High-confidence cue pairs — when both words/phrases appear in the input,
# a bonus is applied. Reduces false clarifications on clear co-occurrence.
_SIGNAL_BONUS_PAIRS: dict[str, list[tuple[str, str]]] = {
    "boundary": [
        ("dismissed", "respond"),
        ("pressured", "respond"),
        ("ignored", "respond"),
        ("overrode", "respond"),
    ],
    "decision": [
        ("offer", "trust"),
        ("torn", "wrong"),
        ("deadline", "choice"),
        ("commit", "clarity"),
    ],
    "creation": [
        ("starting", "stopping"),
        ("stuck", "momentum"),
        ("blocked", "starting"),
        ("build", "stuck"),
    ],
    "care": [
        ("exhausted", "much"),
        ("limit", "capacity"),
        ("drained", "heavy"),
        ("depleted", "limit"),
    ],
    "insight": [
        ("pattern", "deeper"),
        ("restructure", "deeper"),
        ("realizing", "underlying"),
        ("mismatch", "pattern"),
    ],
}

# Care override cues — presence of any of these tips a care/insight tie
# toward care (exhaustion/capacity language outweighs pattern/reframe language).
_CARE_EXHAUSTION_CUES: frozenset[str] = frozenset(
    {
        "exhausted",
        "tired",
        "drained",
        "fried",
        "depleted",
        "running on empty",
        "overloaded",
        "stretched too thin",
        "at my limit",
        "no capacity",
        "pushing too hard",
        "need to recover",
        "need a break",
        "need to slow down",
    }
)


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass
class SignalCandidate:
    """
    A candidate signal identified during the Read step.

    Scores are normalised 0.0–1.0. All three self-evaluation tests must
    be passed (score >= threshold) for a candidate to become dominant.
    """

    category: str

    # Raw token match score — basis for self-evaluation seeding.
    raw_score: float = 0.0

    # Self-evaluation test scores (Section 5 of spec).
    movement_score: float = 0.0  # Does the signal create direction?
    persistence_score: float = 0.0  # Does it remain after clarification?
    irreducibility_score: float = 0.0  # Can it be reduced further?

    @property
    def evaluation_score(self) -> float:
        """
        Composite score across all three self-evaluation tests.
        All three tests are weighted equally per spec.
        """
        return (
            self.movement_score + self.persistence_score + self.irreducibility_score
        ) / 3.0

    @property
    def passes_self_evaluation(self) -> bool:
        """
        A signal passes only if all three tests individually meet threshold.
        A high composite score does not compensate for a failing individual test.
        """
        return (
            self.movement_score >= _DOMINANCE_THRESHOLD
            and self.persistence_score >= _DOMINANCE_THRESHOLD
            and self.irreducibility_score >= _DOMINANCE_THRESHOLD
        )


@dataclass
class SignalDebugEntry:
    """
    Per-category scoring trace produced by _read_signal() when debug=True.

    Never forwarded to the response layer, model, or any user-facing output.
    Active only when debug=True is explicitly passed to process() or _read_signal().
    Intended for test/dev use only.

    Fields:
        category           — signal category name
        token_matches      — number of direct token hits (Layer 1)
        token_score        — normalised token score
        phrase_matches     — number of phrase pattern hits (Layer 2)
        phrase_score       — raw phrase score (0.4 per match, capped at 1.0)
        cue_matches        — number of situation cue hits (Layer 3)
        cue_score          — raw cue score (0.1 per match, capped at 0.5)
        bonus_matches      — number of bonus pair hits (Layer 4)
        bonus_score        — raw bonus score (0.2 per pair, capped at 0.4)
        raw_score_pre_floor — combined raw_score before floor gate
        dropped_by_floor   — True if raw_score_pre_floor < 0.2 (excluded from candidates)
        raw_score_final    — raw_score after floor gate and prior_signal boost;
                             0.0 if dropped_by_floor is True
    """

    category: str
    token_matches: int
    token_score: float
    phrase_matches: int
    phrase_score: float
    cue_matches: int
    cue_score: float
    bonus_matches: int
    bonus_score: float
    raw_score_pre_floor: float
    dropped_by_floor: bool
    raw_score_final: float


@dataclass
class SignalContext:
    """
    Output of the full signal pipeline.

    Consumed upstream before model generation.
    Must not be exposed to the user or included in response text.

    Fields:
        dominant_signal   — the single active signal category, or "" if
                            clarification is required before proceeding.
        archetype         — the mapped archetype, or "" if not yet resolved.
        response_type     — one of: clarify | reflect | resolve
        clarification_needed — True when dominant signal is not yet clear;
                            the response must be a single clarifying question.
        pipeline_applied  — sentinel confirming the pipeline ran.
    """

    dominant_signal: str = ""
    archetype: str = ""
    response_type: str = "clarify"
    clarification_needed: bool = True
    pipeline_applied: bool = True

    # Internal diagnostics — never forwarded to response layer or UI.
    _candidates: list[SignalCandidate] = field(default_factory=list, repr=False)

    # Debug trace from _read_signal() — populated only when debug=True.
    # Never forwarded to response layer or user-facing output.
    _debug_trace: list[SignalDebugEntry] = field(default_factory=list, repr=False)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class SignalEngine:
    """
    InnerLight Signal Processing Pipeline.

    Applies the full Read → Clarify → Self-evaluate → Collapse →
    Archetype mapping → Response construction sequence.

    Each step is bounded and explicit.
    No step may be skipped.
    No downstream step may occur before dominant signal selection.
    """

    def process(
        self,
        raw_input: str,
        *,
        prior_signal: Optional[str] = None,
        debug: bool = False,
    ) -> SignalContext:
        """
        Execute the full signal pipeline and return a SignalContext.

        Does not call the model, generate response text, or modify any
        external state.  Downstream code is responsible for forwarding
        the SignalContext to the response layer.

        Args:
            raw_input:     The raw user message (non-command input only).
            prior_signal:  If a clarification question was asked in the
                           previous turn, the signal category that prompted
                           it.  Used to boost persistence scoring.
            debug:         If True, attaches a per-category scoring trace to
                           ctx._debug_trace.  Must never be set True in
                           user-facing runtime.  For test/dev use only.

        Returns:
            SignalContext — ready for injection before model generation.
        """
        ctx = SignalContext()

        # Step 1 — Read
        candidates, debug_trace = self._read_signal(
            raw_input, prior_signal=prior_signal, debug=debug
        )
        ctx._candidates = candidates
        if debug:
            ctx._debug_trace = debug_trace

        # Step 2 — Clarify (check if any candidate is viable at all)
        if not candidates:
            ctx.clarification_needed = True
            ctx.response_type = "clarify"
            return ctx

        # Step 3 — Self-evaluate
        candidates = self._self_evaluate(candidates, raw_input)

        # Step 4 — Collapse
        dominant, clarification_needed = self._collapse(candidates)

        if clarification_needed or dominant is None:
            ctx.clarification_needed = True
            ctx.response_type = "clarify"
            ctx._candidates = candidates
            return ctx

        # Step 5 — Archetype mapping
        archetype = _ARCHETYPE_MAP[dominant.category]

        # Step 6 — Response construction
        response_type = self._determine_response_type(
            dominant, prior_signal=prior_signal
        )

        ctx.dominant_signal = dominant.category
        ctx.archetype = archetype
        ctx.response_type = response_type
        ctx.clarification_needed = False
        ctx._candidates = candidates

        return ctx

    # ------------------------------------------------------------------
    # Step 1: Read Signal
    # ------------------------------------------------------------------

    def _read_signal(
        self,
        raw_input: str,
        *,
        prior_signal: Optional[str] = None,
        debug: bool = False,
    ) -> tuple[list[SignalCandidate], list[SignalDebugEntry]]:
        """
        Identify candidate signals present in the input.

        Scoring layers (all deterministic, no NLP inference or model calls):
          1. Direct tokens (_SIGNAL_TOKENS)    — system vocabulary; existing formula
          2. Phrase patterns (_SIGNAL_PHRASES) — natural charged-moment phrasing
          3. Situation cues (_SIGNAL_CUES)     — indirect accumulation (capped)
          4. Bonus pairs (_SIGNAL_BONUS_PAIRS) — high-confidence co-occurrence

        Combined raw_score is 0.0–1.0. Only categories with a raw_score ≥ 0.2
        pass the floor gate and enter self-evaluation; categories scoring below
        0.2 are dropped regardless of non-zero score. Clarify is the fallback
        when no category scores above zero, or when all categories score > 0
        but all are eliminated by the floor gate.

        A care/insight disambiguation rule applies post-scoring:
          - When both score non-zero, presence of exhaustion/capacity language
            (_CARE_EXHAUSTION_CUES) reduces insight by 0.3, tipping toward care.
          - Absence of such language leaves insight to hold its scored position.

        Args:
            debug: If True, returns a populated list[SignalDebugEntry] as the
                   second element of the return tuple. Never set True in
                   user-facing runtime. For test/dev use only.

        Returns:
            (candidates, debug_entries) — debug_entries is empty when debug=False.
        """
        normalised = raw_input.lower()
        candidates: list[SignalCandidate] = []
        debug_entries: list[SignalDebugEntry] = []

        for category, tokens in _SIGNAL_TOKENS.items():
            # --- Layer 1: Direct tokens (word-boundary-aware) ---
            # Use \b word boundaries to prevent short tokens from matching
            # as substrings inside unrelated words (e.g. "ship" in "relationship",
            # "build" in "building", "product" in "productive").
            token_matches = sum(
                1 for t in tokens if re.search(r"\b" + re.escape(t) + r"\b", normalised)
            )
            token_score = (
                min(token_matches / max(len(tokens) * 0.2, 1.0), 1.0)
                if token_matches > 0
                else 0.0
            )

            # --- Layer 2: Phrase patterns ---
            phrases = _SIGNAL_PHRASES.get(category, [])
            phrase_matches = sum(1 for p in phrases if p in normalised)
            phrase_score = min(phrase_matches * 0.4, 1.0)

            # --- Layer 3: Situation cues (word-boundary-aware) ---
            # Use \b word boundaries to prevent short cues from matching as
            # substrings inside unrelated words (e.g. "commit" in "committee",
            # "ship" in "relationship"). Mirrors token-layer matching strategy.
            cues = _SIGNAL_CUES.get(category, [])
            cue_matches = sum(
                1 for c in cues if re.search(r"\b" + re.escape(c) + r"\b", normalised)
            )
            cue_score = min(cue_matches * 0.1, 0.5)

            # --- Layer 4: Bonus pairs ---
            pairs = _SIGNAL_BONUS_PAIRS.get(category, [])
            bonus_matches = sum(
                1 for (a, b) in pairs if a in normalised and b in normalised
            )
            bonus_score = min(bonus_matches * 0.2, 0.4)

            raw_score = min(token_score + phrase_score + cue_score + bonus_score, 1.0)

            # Capture pre-floor score for debug trace before gate check.
            raw_score_pre_floor = round(raw_score, 3)

            # Gate: a single cue hit (0.1) is not enough to form a candidate.
            # Require at least one phrase-level match, one token match, or
            # multiple cue hits to enter self-evaluation.
            if raw_score < 0.2:
                if debug:
                    debug_entries.append(
                        SignalDebugEntry(
                            category=category,
                            token_matches=token_matches,
                            token_score=round(token_score, 3),
                            phrase_matches=phrase_matches,
                            phrase_score=round(phrase_score, 3),
                            cue_matches=cue_matches,
                            cue_score=round(cue_score, 3),
                            bonus_matches=bonus_matches,
                            bonus_score=round(bonus_score, 3),
                            raw_score_pre_floor=raw_score_pre_floor,
                            dropped_by_floor=True,
                            raw_score_final=0.0,
                        )
                    )
                continue

            # Persistence boost when this signal was already flagged in prior turn.
            if prior_signal == category:
                raw_score = min(raw_score + 0.3, 1.0)

            if debug:
                debug_entries.append(
                    SignalDebugEntry(
                        category=category,
                        token_matches=token_matches,
                        token_score=round(token_score, 3),
                        phrase_matches=phrase_matches,
                        phrase_score=round(phrase_score, 3),
                        cue_matches=cue_matches,
                        cue_score=round(cue_score, 3),
                        bonus_matches=bonus_matches,
                        bonus_score=round(bonus_score, 3),
                        raw_score_pre_floor=raw_score_pre_floor,
                        dropped_by_floor=False,
                        raw_score_final=round(raw_score, 3),
                    )
                )

            candidates.append(SignalCandidate(category=category, raw_score=raw_score))

        # --- Care/insight disambiguation ---
        # When both fire, exhaustion/capacity language tips the tie toward care.
        # Friction > drift precedence (consistent with WQ-056/057): care wins
        # when body-state language is present regardless of insight score.
        _care = next((c for c in candidates if c.category == "care"), None)
        _insight = next((c for c in candidates if c.category == "insight"), None)
        if _care and _insight:
            exhaustion_present = any(cue in normalised for cue in _CARE_EXHAUSTION_CUES)
            if exhaustion_present:
                _insight.raw_score = max(_insight.raw_score - 0.3, 0.0)
                if _insight.raw_score == 0.0:
                    candidates = [c for c in candidates if c.category != "insight"]

        candidates.sort(key=lambda c: c.raw_score, reverse=True)
        return candidates, debug_entries

    # ------------------------------------------------------------------
    # Step 3: Self-evaluate
    # ------------------------------------------------------------------

    def _self_evaluate(
        self,
        candidates: list[SignalCandidate],
        raw_input: str,
    ) -> list[SignalCandidate]:
        """
        Apply the three self-evaluation tests to each candidate.

        Tests (Section 5 of spec):
          Movement       — Does this signal create direction or consequence?
          Persistence    — Does it remain after clarification?
          Irreducibility — Can it be reduced further? If yes, not dominant.

        Scoring is derived from raw_score and relative candidate standing.
        Each test score is 0.0–1.0. All three must meet threshold individually.
        """
        if not candidates:
            return candidates

        top_score = candidates[0].raw_score
        total_candidates = len(candidates)

        # Compute the gap between the top candidate and second for irreducibility.
        # A wider gap means the top signal is more irreducible.
        # All candidates below the top are considered reducible if the top is clear.
        second_score = candidates[1].raw_score if total_candidates > 1 else 0.0
        top_gap = top_score - second_score  # gap from top to runner-up

        for idx, candidate in enumerate(candidates):
            rel = candidate.raw_score / top_score if top_score > 0 else 0.0

            # Movement: the top-ranked candidate has strongest direction.
            # Scores decay for lower-ranked candidates.
            candidate.movement_score = round(rel * 0.9, 3)

            # Persistence: boosted when candidate is the only strong match,
            # or when prior_signal matches (handled in Read already via raw boost).
            candidate.persistence_score = round(
                rel * (1.0 if total_candidates == 1 else 0.8), 3
            )

            # Irreducibility: the top candidate is irreducible when it clearly
            # dominates (large gap to runner-up). Lower-ranked candidates are
            # reducible when the top candidate is clear.
            if total_candidates == 1:
                # Only one candidate — fully irreducible.
                irreducibility = 1.0
            elif idx == 0:
                # Top candidate: irreducibility scales with gap to second.
                # At gap=0 → 0.35 (below threshold); at gap=top_score → 1.0.
                irreducibility = 0.35 + 0.65 * (top_gap / max(top_score, 0.01))
            else:
                # Non-top candidates: reducible — this signal is not dominant.
                irreducibility = max(0.35 - 0.1 * idx, 0.0)

            candidate.irreducibility_score = round(min(irreducibility, 1.0), 3)

        return candidates

    # ------------------------------------------------------------------
    # Step 4: Collapse
    # ------------------------------------------------------------------

    def _collapse(
        self,
        candidates: list[SignalCandidate],
    ) -> tuple[Optional[SignalCandidate], bool]:
        """
        Collapse to exactly one dominant signal.

        Rules:
          - Only candidates that pass all three self-evaluation tests qualify.
          - If exactly one qualifying candidate exists, it is dominant.
          - If multiple qualifying candidates exist, the top scorer is dominant
            only when its evaluation_score exceeds the second by _CLARITY_MARGIN.
          - If no candidate qualifies, or the margin is insufficient,
            clarification is required.

        Returns:
            (dominant_candidate, clarification_needed)
        """
        qualifying = [c for c in candidates if c.passes_self_evaluation]

        if not qualifying:
            return None, True

        if len(qualifying) == 1:
            return qualifying[0], False

        # Multiple qualifying candidates — check clarity margin.
        qualifying.sort(key=lambda c: c.evaluation_score, reverse=True)
        top = qualifying[0]
        second = qualifying[1]

        margin = top.evaluation_score - second.evaluation_score
        if margin >= _CLARITY_MARGIN:
            return top, False

        # Margin insufficient — clarification required.
        return None, True

    # ------------------------------------------------------------------
    # Step 6: Response construction
    # ------------------------------------------------------------------

    def _determine_response_type(
        self,
        dominant: SignalCandidate,
        *,
        prior_signal: Optional[str] = None,
    ) -> str:
        """
        Determine the appropriate response type for the dominant signal.

        Response types (spec Section 9):
          clarify  — ask one question (only when signal not yet clear)
          reflect  — short restatement of the signal
          resolve  — clear directional response

        Rules:
          - If this is the first clear read of the signal (no prior context),
            prefer reflect — restate before resolving.
          - If prior_signal matches and signal has persisted, resolve.
          - Clarify is only returned from the collapse step, not here.
        """
        if prior_signal is not None and prior_signal == dominant.category:
            # Signal persisted through clarification — resolve.
            return "resolve"

        if dominant.evaluation_score >= 0.75:
            # High confidence on first read — resolve directly.
            return "resolve"

        # Default: reflect first.
        return "reflect"

    # ------------------------------------------------------------------
    # Step 7: Arc resolution (additive layer)
    # ------------------------------------------------------------------

    def arc_resolution(
        self,
        ctx: ArcResolutionContext,
    ) -> Optional[str]:
        """
        Resolve the registered arc name for the given context, or None.

        Arc selection is context-driven per arc_layer_amendment.md §5.
        This step is additive — it does not modify signal-to-archetype mapping.

        Selection rules (applied in priority order):
          1. P0 integrity ticket or §4.5 attestation gate  → witness-tetrad
          2. Validation signal with drift flag              → drift-response
          3. Validation ticket (no drift flag)             → certification
          4. Consent-withdrawal signal                      → consent-withdrawal
          5. Default (any other signal)                     → None (no arc)

        Args:
            ctx: ArcResolutionContext carrying signal category and optional
                 governance flags from the incoming ticket/packet.

        Returns:
            Registered arc name from V1_ARC_NAMES, or None when no arc applies.
        """
        if ctx.is_p0_integrity or ctx.is_attestation_gate:
            return "witness-tetrad"

        if ctx.has_drift_flag:
            return "drift-response"

        if ctx.is_validation_ticket:
            return "certification"

        if ctx.signal_category == "consent-withdrawal":
            return "consent-withdrawal"

        return None

    def get_arc_tetrad(self, arc_name: str) -> Optional[dict]:
        """
        Return the tetrad mapping for a registered arc, or None if unknown.

        Args:
            arc_name: A registered arc name from V1_ARC_NAMES.

        Returns:
            dict with keys: deed, witness, testimony, arbiter, sequence,
            or None when arc_name is not in the V1 arc index.
        """
        return _V1_ARCS.get(arc_name)
