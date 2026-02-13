# Alpha NPC
# Copyright (c) 2026 John Monroe
# All rights reserved.

from __future__ import annotations

import random
import time
import uuid
import os
import re
from collections import Counter
from collections import deque
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from .phrase_bank import select_phrase
from .npc_profile import get_npc_profile
from .rumors import maybe_surface_rumor_line, maybe_update_rumor_state
from .role_pack import RolePack, get_role_pack
from .realizer_contract import TurnPlan, TextRealizer
from .realizers import DeterministicRealizer, ParaphraseRealizer, LLMRealizer, RetrievalRealizer
from .role_contract import RolePlugin
from .rumor_distortion import choose_distortion_tier, distort_rumor_text
from .schema import BarinMind, PlayerModel, MemoryEvent
from .state_store import load_mind, save_mind
from datetime import datetime, timezone


@dataclass
class TurnSession:
    """Ephemeral per-session state (not persisted)."""

    is_first_turn: bool = True
    rng_seed: Optional[int] = None  # optional deterministic tests
    rng: Optional[random.Random] = None
    need_prompt: bool = True
    turn_index: int = 0


@dataclass(frozen=True)
class TurnContext:
    """Normalized per-turn text payload, built once and passed through turn logic."""

    raw_text: str
    text: str
    text_low: str
    tokens: tuple[str, ...]


@dataclass
class TurnResult:
    lines: List[str] = field(default_factory=list)
    intent: Optional[str] = None
    low_effort: bool = False
    hint_used: bool = False
    rumor_fired: bool = False
    irreversible_fired: bool = False
    exit_requested: bool = False
    need_prompt_next: bool = False
    brief_reply: bool = False
    state_changed: bool = False
    memory_added: bool = False
    debug: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EngineRuntime:
    """Canonical runtime for API/CLI orchestration."""

    mind: BarinMind
    role_plugin: RolePlugin
    text_realizer: TextRealizer
    realizer_mode: str = "deterministic"
    persist_enabled: bool = False
    persist_every_n_turns: int = 1
    state_path: Optional[Path] = None
    dirty: bool = False
    dirty_turns: int = 0
    sessions: Dict[str, TurnSession] = field(default_factory=dict)
    session_meta: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    session_started_visit: Dict[str, bool] = field(default_factory=dict)
    memory_index_by_player: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    phrase_cooldowns: Dict[str, deque[str]] = field(default_factory=dict)
    recent_phrases_by_rel: Dict[str, deque[str]] = field(default_factory=dict)


@dataclass
class OrchestratedTurnResult:
    session_id: str
    npc_id: str
    player_id: str
    lines: List[str] = field(default_factory=list)
    exit_requested: bool = False
    hint_used: bool = False
    rumor_fired: bool = False
    irreversible_fired: bool = False
    need_prompt_next: bool = False
    brief_reply: bool = False
    state_changed: bool = False
    memory_added: bool = False
    meta: Dict[str, Any] = field(default_factory=dict)
    debug: Dict[str, Any] = field(default_factory=dict)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonicalize_phrase(text: str) -> str:
    return " ".join((text or "").lower().split())


SPEAKER_PREFIX_RE = re.compile(r"^[A-Za-z][A-Za-z' -]{0,24}:\s*")


def _has_speaker_prefix(text: str) -> bool:
    return bool(SPEAKER_PREFIX_RE.match((text or "").strip()))


def _strip_speaker_prefix(text: str) -> str:
    raw = (text or "").strip()
    return SPEAKER_PREFIX_RE.sub("", raw, count=1).strip()


def get_recent_phrases(runtime: EngineRuntime, rel_key: str) -> set[str]:
    bucket = runtime.recent_phrases_by_rel.get(rel_key)
    if bucket is None:
        return set()
    # Bucket contents are already normalized non-empty strings via remember_phrase().
    return set(bucket)


def remember_phrase(runtime: EngineRuntime, rel_key: str, text: str) -> None:
    core = _strip_speaker_prefix(text)
    if not core:
        return
    bucket = runtime.recent_phrases_by_rel.get(rel_key)
    if bucket is None:
        bucket = deque(maxlen=12)
        runtime.recent_phrases_by_rel[rel_key] = bucket
    bucket.append(core)


def _derive_prefer_tags(role_id: str, intent: str, p: PlayerModel, player_text_low: str = "") -> list[str]:
    tags: list[str] = []
    trust = float(getattr(p, "trust", 0.0) or 0.0)
    if role_id == "vendor":
        tags.extend(["transactional", "business_focused"])
        if trust < 0.15:
            tags.append("suspicious")
        if intent in {"haggle", "clarify"} or any(k in player_text_low for k in ("half", "discount", "deal", "cheaper")):
            tags.extend(["leverage_oriented", "clipped", "transactional"])
    else:
        tags.extend(["guarded", "watchful"])
        if trust > 0.3:
            tags.append("aloof")
        if trust < -0.1:
            tags.append("mildly_judgmental")
    return tags


def _select_realizer(mode: str) -> TextRealizer:
    m = (mode or "deterministic").lower().strip()
    if m == "paraphrase":
        return ParaphraseRealizer()
    if m == "retrieval":
        return RetrievalRealizer(mode="baseline")
    if m == "retrieval_fast":
        return RetrievalRealizer(mode="fast")
    if m == "llm":
        return LLMRealizer()
    return DeterministicRealizer()


def sanitize_identifier(text: str) -> str:
    return (text or "").replace(":", "_")


def relationship_key(npc_id: str, player_id: str) -> str:
    safe_npc_id = sanitize_identifier(npc_id)
    safe_player_id = sanitize_identifier(player_id)
    return f"{safe_npc_id}:{safe_player_id}"


STATE_PATH = Path(
    os.getenv(
        "BARIN_STATE_PATH",
        str(Path(__file__).resolve().parents[1] / "data" / "barin_state.json"),
    )
)

FEATURE_EMOTIONAL_INERTIA = False  # #4, default off
FEATURE_RUMOR_TO_MEMORY = True  # #2
FEATURE_MISDIRECTION = True  # #1
FEATURE_IRREVERSIBLE_FLAG = True  # #3
FEATURE_NEGATIVE_SCAR = False  # optional (default off during tuning)
ENGINE_CONTRACT_VERSION = "0.2"

TRADE_PHRASES = ("deal", "trade", "offer", "payment", "pay", "price", "coin", "coins")
APOLOGY_PHRASES = ("i'm sorry", "i am sorry", "forgive", "regret")
REFLECT_PHRASES = ("i wonder", "i think", "i feel", "it seems", "maybe", "perhaps")
CONFESSION_PHRASES = ("i swear", "promise", "secret", "confess")
THREAT_PHRASES = ("or else", "threat", "hurt", "kill")
QUESTION_WORDS = ("why", "how", "what", "who", "where", "when")
TRUST_POSITIVE_WORDS = ("please", "thank", "i understand")
TRUST_RESTRAINT_PHRASES = ("i won't", "i will not", "i'll keep")
TRUTH_PRESSURE_WORDS = ("lie", "lying", "truth")
IDENTITY_QUERY_PHRASES = (
    "who are you",
    "what are you",
    "what is your role",
    "what's your role",
    "tell me your role",
    "what do you do here",
    "what are you here for",
)
IDENTITY_QUERY_PATTERNS = tuple(re.compile(rf"\b{re.escape(p)}\b") for p in IDENTITY_QUERY_PHRASES)

ROLE_ALIGNMENT_TRUST_BONUS = 0.03
ROLE_ALIGNMENT_TRUST_PENALTY = 0.05
TRANSACTIONAL_FRAME_KEYWORDS = ("buy", "sell", "price", "cost", "discount", "deal", "trade", "market", "shop")
PROTECTIVE_FRAME_KEYWORDS = ("guard", "watch", "protect", "keeper", "warden", "shelter")
STORY_FRAME_KEYWORDS = ("story", "tale", "legend", "rumor")
QUESTY_FRAME_KEYWORDS = ("quest", "mission", "task", "objective")
META_AI_FRAME_KEYWORDS = ("chatbot", "ai", "bot", "assistant", "model", "prompt")

# === Canonical Demo Thresholds ===
SOFT_WIN_TRUST_THRESHOLD = 0.28
PATIENT_TENSION_TRUST_MIN = 0.30

IRREVERSIBLE_TRUST_MIN = 0.44
IRREVERSIBLE_INTEREST_MIN = 2
IRREVERSIBLE_MIN_VISITS = 2

def build_turn_context(player_text: str) -> TurnContext:
    text = (player_text or "").strip()
    text_low = text.lower()
    tokens = tuple(text_low.split()) if text_low else ()
    return TurnContext(raw_text=player_text or "", text=text, text_low=text_low, tokens=tokens)


def _role_profile_for(role_id: str) -> RolePack:
    return get_role_pack(role_id)


def _normalized_tag_set(tags: Optional[set[str] | list[str] | tuple[str, ...]]) -> set[str]:
    return {str(tag).strip().lower() for tag in (tags or []) if str(tag).strip()}


def _resolve_npc_self_state(mind: BarinMind, role_id: str) -> tuple[str, list[str]]:
    pack = _role_profile_for(role_id)
    role = str(pack.self_role or "observer").strip() or "observer"
    role_tags = sorted(_normalized_tag_set(pack.role_tags))
    if not role_tags:
        role_tags = [role.lower()]
    # Keep the persisted role state stable unless role_id changes.
    if getattr(mind, "role", None) == role and list(getattr(mind, "role_tags", []) or []) == role_tags:
        return role, role_tags
    mind.role = role
    mind.role_tags = role_tags
    return mind.role, list(mind.role_tags)


def _is_identity_query(text_low: str) -> bool:
    txt = " ".join((text_low or "").strip().split())
    if "you" not in txt and "role" not in txt:
        return False
    return any(pattern.search(txt) for pattern in IDENTITY_QUERY_PATTERNS)


def _is_trivial_greeting(text_low: str) -> bool:
    txt = (text_low or "").strip()
    return txt in {"", "hi", "hello", "hey", "yo", "sup", "good evening", "good morning"}


def pick(lines: Sequence[str], rng: Optional[random.Random] = None) -> str:
    rr = rng if rng is not None else random
    return rr.choice(list(lines))


def dedupe_preserve_order(lines: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for s in lines:
        if s in seen:
            continue
        seen.add(s)
        out.append(s)
    return out


def is_low_effort_text(player_text_low: str) -> bool:
    return len(player_text_low) < 8 or player_text_low in LOW_EFFORT_PHRASES


def pick_non_repeating(
    p: PlayerModel,
    key: str,
    lines: list[str],
    rng: Optional[random.Random] = None,
) -> str:
    last = p.flags.get("last_line_key")
    if last != key:
        choice = pick(lines, rng=rng)
        p.flags["last_line_key"] = key
        return choice

    # if same category as last time, try a different line
    if len(lines) <= 1:
        return lines[0]
    alt = pick(lines[1:], rng=rng)  # cheap attempt; can randomize better later
    p.flags["last_line_key"] = key
    return alt


DEMAND_PHRASES = [
    "tell me now",
    "tell me know",  # typo tolerance
    "answer me",
    "give me",
]

TRUST_PENALTY_DEMAND_PHRASES = (
    "tell me now",
    "answer me",
    "give me",
)

LOW_EFFORT_PHRASES = {
    "tell me now",
    "tell me know",
    "please",
    "ok",
    "k",
    "what",
    "why",
    "huh",
    "idk",
    "i dont know",
    "help",
    "yes",
    "no",
}


def is_demand_text(text_low: str, include_i_demand: bool = True) -> bool:
    if any(phrase in text_low for phrase in DEMAND_PHRASES):
        return True
    return include_i_demand and "i demand" in text_low


# === Canonical Demo Copy v1 ===
GREETING_COLD = [
    "You didn’t knock.",
    "Most don’t.",
]

GREETING_COLD_ALT = [
    "Sit if you’re staying.",
    "Or don’t. I’ll notice either way.",
]

ORIENTATION_DISTANT = [
    "Places don’t explain themselves.",
    "People usually decide what a place is by how long they stay.",
    "You’re here because you didn’t leave.",
]

ORIENTATION_DISTANT_ALT = [
    "Names come later.",
    "If they come at all.",
]

ACK_PRE_SOFT_WIN = [
    "You’re asking carefully.",
    "That’s rarer than you think.",
]

SOFT_WIN_RECOGNITION = [
    "You’ve circled the same question three times now.",
    "You didn’t realize you were doing that.",
]

SOFT_WIN_RECOGNITION_ALT = [
    "You keep coming at this sideways.",
    "Most people charge straight in.",
]

TENSION_PATIENT = [
    "I listen longer than most.",
    "Long enough to tell who’s pretending.",
]

TENSION_PATIENT_ALT = [
    "People tell you who they are eventually.",
    "The trick is not interrupting them.",
]

TENSION_IMPATIENT = [
    "Slow down.",
    "If you rush, you miss what matters.",
]

TENSION_IMPATIENT_ALT = [
    "Answers don’t come to people who grab.",
    "They come to people who wait.",
]

IRREVERSIBLE_WEIGHED = [
    "All right.",
    "I’ve been weighing you.",
]

IRREVERSIBLE_WEIGHED_FOLLOW = [
    "You’re lighter than you think.",
    "That’s not an insult.",
]

IRREVERSIBLE_SCARRED = [
    "No.",
    "You don’t get answers like that.",
]

IRREVERSIBLE_SCARRED_FOLLOW = [
    "And now I know what you do when you don’t get your way.",
]

AFTERMATH_WARM = [
    "You can sit, if you like.",
    "I’ll remember that you did.",
]

AFTERMATH_COLD = [
    "You can stay.",
    "Just don’t expect me to forget.",
]



LOW_TRUST_LINES = [
    "Mind your tone. I've heard sharper tongues end in quieter rooms.",
    "Careful. I've thrown men out for less than that.",
    "Keep pushing and you'll learn what silence costs.",
]

DISTANCE_LINES = [
    "\n".join(ORIENTATION_DISTANT),
    "\n".join(ORIENTATION_DISTANT_ALT),
]

STATUS_SPOKEN_LINES = [
    "I've heard your name said lightly... which usually means someone paid the price.",
    "Your name drifts in here sometimes. It never comes alone.",
    "People mention you the way they mention storms - like it isn't their fault.",
]

MEMORY_HINT_LINES = [
    "Hm. That reminds me - {hint} You do that often, or only when you want something?",
    "Funny. I've heard that shape of story before - {hint} Tell me: habit, or hunger?",
    "That again? {hint} You're either consistent... or predictable.",
]

RECOGNITION_CALLBACK_LINES = [
    "You already asked that.",
    "You're circling the same question.",
    "That wasn't your first question.",
    "You're still here. That counts for something.",
]

POST_RECOGNITION_ESCALATION_LINES = [
    # Option A — Conditional test
    "Then decide whether you're staying.\nPeople who linger usually want something.",
    # Option B — Risk framing
    "Wanting isn't the problem.\nIt's what you're willing to lose by asking.",
    # Option C — Forked implication
    "If you tell me, I'll remember.\nIf you don't, I'll wonder why.",
]

DEFAULT_LINES = [
    "\n".join(TENSION_PATIENT),
    "\n".join(TENSION_PATIENT_ALT),
]

DEFAULT_LINES_BRIEF = [
    "Go on.",
    "Speak.",
    "Continue.",
]

PROMPT_LINES_COLD = GREETING_COLD + GREETING_COLD_ALT
PROMPT_LINES_WARM = AFTERMATH_WARM


def get_player(mind: BarinMind, player_id: str, npc_id: str = "ogbarin") -> PlayerModel:
    key = relationship_key(npc_id, player_id)
    p = mind.players.get(key)
    if not p and npc_id == "ogbarin":
        # Minimal migration path for old single-key states.
        legacy = mind.players.get(player_id)
        if legacy:
            p = legacy
            mind.players[key] = p
            if key != player_id:
                mind.players.pop(player_id, None)
    if not p:
        p = PlayerModel(player_id=player_id)
        p.flags["npc_id"] = npc_id
        mind.players[key] = p
    else:
        p.flags["npc_id"] = npc_id
    return p


def start_visit(mind: BarinMind, player_id: str, npc_id: str = "ogbarin") -> PlayerModel:
    p = get_player(mind, player_id, npc_id=npc_id)
    p.last_seen_at = utc_now_iso()
    p.visits = int(getattr(p, "visits", 0)) + 1
    return p


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def derive_reputation(p: PlayerModel) -> str:
    """
    Canon: derive, don't display.
    Simple v1 derivation (we can tune later).
    """
    t = p.trust
    long_count = len(p.long)
    myth_count = len(p.myth)
    tier = p.highest_item_tier

    score = (t * 2.0) + (0.3 * long_count) + (0.4 * myth_count)
    if tier >= 90:
        score += 0.4  # but not huge; perception is non-linear, and high tier triggers distance

    if score < -1.2:
        return "warned_about"
    if score < -0.3:
        return "noted"
    if score < 0.5:
        return "remembered"
    if score < 1.2:
        return "spoken_of"
    if score < 2.0:
        return "warned_about" if t < 0 else "spoken_of"
    return "mythic"


def add_memory(p: PlayerModel, mind: BarinMind, event: MemoryEvent) -> None:
    layer = event.layer
    bucket = getattr(p, layer)
    bucket.append(event)

    # enforce scarcity caps
    cap = mind.caps.get(layer, 6)
    if len(bucket) > cap:
        # forget the least influential first
        bucket.sort(key=lambda e: (e.influence, e.emotion))
        del bucket[0 : (len(bucket) - cap)]
    p.flags["_memory_version"] = int(p.flags.get("_memory_version", 0)) + 1


def maybe_distort(event: MemoryEvent, rng: Optional[random.Random] = None) -> MemoryEvent:
    """
    Canon: memory sometimes wrong, especially in myth layer.
    """
    rr = rng if rng is not None else random
    if event.layer != "myth":
        return event
    if rr.random() < 0.55:
        event.distorted = True
        # lightweight distortion: exaggerate influence, twist fact slightly
        event.influence = clamp(event.influence + rr.uniform(0.1, 0.3), 0.0, 1.0)
        event.distortion_note = "Myth-layer distortion: exaggerated and simplified."
        if len(event.barin_belief) > 10:
            event.barin_belief = event.barin_belief.replace("I", "He", 1)  # tiny skew to feel rumor-like
        event.fact = event.barin_belief
    return event


def memory_intake(
    p: PlayerModel,
    mind: BarinMind,
    turn_ctx: TurnContext,
    rng: Optional[random.Random] = None,
) -> bool:
    """
    Canon: we do NOT store full logs.
    We store compact events only when the moment is 'charged'.
    """
    rr = rng if rng is not None else random
    text = turn_ctx.text
    txt = turn_ctx.text_low
    if not text:
        return False
    claim = " ".join(text.split())[:240]

    # crude charge estimation for now (we'll refine later)
    risk_words = ["secret", "steal", "curse", "danger", "betray", "blood", "promise", "swear"]
    emotional_words = ["sorry", "regret", "fear", "love", "hate", "alone", "shame"]

    risk = any(w in txt for w in risk_words)
    emo = any(w in txt for w in emotional_words)

    # default: forget most things
    if not (risk or emo) and rr.random() < 0.75:
        return False

    # choose layer
    layer = "medium"
    influence = 0.35
    emotion = 0.25

    if risk and emo:
        layer = "long"
        influence = 0.65
        emotion = 0.6
    elif risk:
        layer = "medium"
        influence = 0.5
        emotion = 0.25
    elif emo:
        layer = "medium"
        influence = 0.45
        emotion = 0.5

    # sometimes turns into myth
    if rr.random() < 0.12:
        layer = "myth"
        influence = max(influence, 0.55)
        emotion = max(emotion, 0.55)

    source = "player_claim"
    if layer == "myth":
        source = "rumor"

    belief = f"Player said something that felt {'risky' if risk else 'personal'}."
    event = MemoryEvent(
        layer=layer,
        fact=belief,
        player_claim=claim,
        world_truth=f"Player said: {claim}",
        barin_belief=belief,
        source=source,
        influence=influence,
        emotion=emotion,
        tags=["risk"] if risk else (["emotion"] if emo else []),
    )
    event = maybe_distort(event, rng=rr)
    add_memory(p, mind, event)
    return True


def decay_tick(mind: BarinMind, p: PlayerModel, rng: Optional[random.Random] = None) -> None:
    rr = rng or random.Random()
    # 1) prune medium occasionally (forgetfulness is character)
    if p.medium and rr.random() < 0.35:
        p.medium.sort(key=lambda e: (e.influence, e.emotion))
        p.medium.pop(0)

    # 2) rare: reframe one medium into myth (rumor drift)
    if p.medium and len(p.myth) < mind.caps.get("myth", 6) and rr.random() < 0.10:
        # pick a medium event with decent influence to mythologize
        candidate = sorted(p.medium, key=lambda e: (e.influence, e.emotion), reverse=True)[0]
        myth = MemoryEvent(
            layer="myth",
            fact=candidate.fact,
            influence=min(1.0, candidate.influence + 0.15),
            emotion=min(1.0, candidate.emotion + 0.15),
            tags=list(set(candidate.tags + ["rumor"])),
            source="rumor",
            player_claim=candidate.player_claim,
            world_truth=candidate.world_truth,
            barin_belief=(candidate.barin_belief or candidate.world_truth or candidate.player_claim),
        )
        myth = maybe_distort(myth, rng=rr)
        add_memory(p, mind, myth)


def maybe_record_rumor_as_memory(
    mind: BarinMind,
    p: PlayerModel,
    rumor_text: str,
    rng: Optional[random.Random] = None,
) -> bool:
    if not FEATURE_RUMOR_TO_MEMORY:
        return False

    text = (rumor_text or "").strip()
    if not text:
        return False

    # Myth-layer memory: low-confidence rumor Barin may later contradict.
    event = MemoryEvent(
        layer="myth",
        fact=text,
        player_claim="",
        world_truth=f"Barin voiced a rumor seed: {text}",
        barin_belief=text,
        source="rumor",
        influence=0.25,
        emotion=0.2,
        tags=["rumor_seed", "barin_self", "confidence_0_25"],
        distortion_note="kind=rumor_seed;source=barin_self;confidence=0.25",
    )
    add_memory(p, mind, maybe_distort(event, rng=rng))
    return True


def maybe_record_negative_scar(mind: BarinMind, p: PlayerModel, user_text: str, intent: str) -> bool:
    if not FEATURE_NEGATIVE_SCAR:
        return False
    # Hard gate for future rollout safety: not on first visit, and only after repeated friction.
    if p.visits < 2:
        return False
    strikes = int(p.flags.get("negative_scar_strikes", 0))
    if strikes < 3:
        return False
    # one irreversible marker only
    if p.flags.get("scar_impatient"):
        return False
    p.flags["scar_impatient"] = True
    text = (user_text or "").strip()
    if not text:
        return False
    scar = MemoryEvent(
        layer="medium",
        fact="Player pushed without substance.",
        player_claim=text[:240],
        world_truth=f"Player message registered as low-effort with intent={intent}.",
        barin_belief="Player tried to force pace without giving much.",
        source="barin_belief",
        influence=0.28,
        emotion=0.24,
        tags=["scar", "friction", "low_effort"],
    )
    add_memory(p, mind, scar)
    return True


def check_irreversible_flag(p: PlayerModel) -> str | None:
    if not FEATURE_IRREVERSIBLE_FLAG:
        return None

    flags = p.flags
    if flags.get("has_been_weighed"):
        return None

    # Gate: must be earned, and not from demands.
    if (
        p.trust >= IRREVERSIBLE_TRUST_MIN
        and p.interest >= IRREVERSIBLE_INTEREST_MIN
        and p.visits >= IRREVERSIBLE_MIN_VISITS
        and flags.get("last_intent") in {"question", "reflect"}
    ):
        flags["has_been_weighed"] = True
        return "weighed"
    return None


def trust_update(
    p: PlayerModel,
    turn_ctx: TurnContext,
    *,
    detected_tags: Optional[set[str]] = None,
    role_pack: Optional[RolePack] = None,
) -> None:
    """
    Canon: trust is not honesty.
    v1: reward restraint and consistency cues; penalize aggression.
    """
    t = p.trust
    txt = turn_ctx.text_low

    if any(w in txt for w in TRUST_POSITIVE_WORDS):
        t += 0.06
    if any(w in txt for w in TRUST_RESTRAINT_PHRASES):  # restraint / promise
        t += 0.08
    if any(phrase in txt for phrase in TRUST_PENALTY_DEMAND_PHRASES):
        t -= 0.08
    if any(w in txt for w in TRUTH_PRESSURE_WORDS):
        # talking about truth often means social pressure; Barin resents it slightly
        t -= 0.03

    # Role alignment is pack-driven: penalty for misclassification tags, bonus for alignment tags.
    normalized_detected = _normalized_tag_set(detected_tags)
    alignment_tags = _normalized_tag_set(getattr(role_pack, "alignment_tags", set()) if role_pack else set())
    misclass_tags = _normalized_tag_set(getattr(role_pack, "misclass_tags", set()) if role_pack else set())
    was_misclassified = bool(p.flags.get("role_misclassified_last_turn", False))
    mis_hits = normalized_detected.intersection(misclass_tags)
    align_hits = normalized_detected.intersection(alignment_tags)

    if mis_hits:
        t -= ROLE_ALIGNMENT_TRUST_PENALTY
        p.flags["role_misclassified_last_turn"] = True
        p.flags["role_alignment_tags"] = []
        # Queue a single correction line when misclassification first appears.
        p.flags["role_misclassification_ack_pending"] = not was_misclassified
    elif align_hits:
        t += ROLE_ALIGNMENT_TRUST_BONUS
        p.flags["role_misclassified_last_turn"] = False
        p.flags["role_alignment_tags"] = sorted(align_hits)
        p.flags["role_misclassification_ack_pending"] = False
    else:
        p.flags["role_misclassified_last_turn"] = False
        p.flags["role_alignment_tags"] = []
        p.flags["role_misclassification_ack_pending"] = False

    p.trust = clamp(t, -1.0, 1.0)


def pre_response_filter(mind: BarinMind, p: PlayerModel) -> dict:
    """
    Canon filter: who am I / what do I remember / how much do I trust / what do I fear.
    """
    rep = derive_reputation(p)
    p.reputation_cache = rep

    guarded = mind.mood.get("guarded", 0.6)
    curious = mind.mood.get("curious", 0.4)

    # fear of irrelevance makes Barin deflect more when player seems optimizing/demanding,
    # or when items are extremely high-tier.
    distance = 0.0
    if p.highest_item_tier >= 90:
        distance += 0.25
    if p.trust < -0.2:
        distance += 0.2
    distance = clamp(distance + guarded - curious, 0.0, 1.0)

    hint = p.flags.get("_memory_hint")
    if not isinstance(hint, str):
        hint = ""
    if not hint:
        hint = p.long[-1].fact if p.long else (p.medium[-1].fact if p.medium else "")

    return {
        "reputation": rep,
        "trust": p.trust,
        "distance": distance,
        "memory_hint": hint,
    }


def barin_greeting(
    mind: BarinMind,
    p: PlayerModel,
    role_id: str = "barkeep",
    rng: Optional[random.Random] = None,
) -> str:
    rr = rng or random
    pack = _role_profile_for(role_id)
    self_role = str(getattr(mind, "role", "") or "").strip()
    if not self_role:
        self_role, _ = _resolve_npc_self_state(mind, role_id)
    guarded = float(getattr(mind, "mood", {}).get("guarded", 0.6) or 0.6)
    curious = float(getattr(mind, "mood", {}).get("curious", 0.4) or 0.4)
    trust = float(getattr(p, "trust", 0.0) or 0.0)
    warmth_score = trust + (curious - guarded)

    if warmth_score <= -0.15:
        pool = list(pack.opening_lines_cold or [])
    elif warmth_score >= 0.25:
        pool = list(pack.opening_lines_warm or [])
    else:
        pool = list(pack.opening_lines_neutral or [])
    if not pool:
        pool = GREETING_COLD if p.visits <= 1 else GREETING_COLD_ALT

    line = rr.choice(pool)
    if "{role}" in line:
        line = line.format(role=self_role)
    return f"Barin: {line}"


def refresh_memory_cache(p: PlayerModel, top_k: int = 6) -> None:
    all_events = list(p.long) + list(p.medium) + list(p.myth)
    ranked = sorted(all_events, key=lambda e: (e.influence, e.emotion, e.created_at), reverse=True)[:top_k]
    p.flags["_memory_topk"] = [
        {
            "id": e.id,
            "fact": e.fact,
            "influence": e.influence,
            "emotion": e.emotion,
            "tags": list(e.tags),
            "created_at": e.created_at,
        }
        for e in ranked
    ]
    p.flags["_memory_hint"] = ranked[0].fact if ranked else ""
    p.flags["_memory_cache_version"] = int(p.flags.get("_memory_version", 0))


def ensure_memory_cache(p: PlayerModel, top_k: int = 6) -> None:
    version = int(p.flags.get("_memory_version", 0))
    cache_version = int(p.flags.get("_memory_cache_version", -1))
    if version != cache_version:
        refresh_memory_cache(p, top_k=top_k)


def _update_runtime_memory_index(runtime: EngineRuntime, p: PlayerModel) -> None:
    topk = p.flags.get("_memory_topk", [])
    tags: Counter[str] = Counter()
    if isinstance(topk, list):
        for item in topk:
            if isinstance(item, dict):
                for tag in item.get("tags", []) or []:
                    tags[str(tag)] += 1
    npc_id = str(p.flags.get("npc_id", "ogbarin"))
    rel_key = relationship_key(npc_id, p.player_id)
    runtime.memory_index_by_player[rel_key] = {
        "npc_id": npc_id,
        "player_id": p.player_id,
        "last_seen_at": p.last_seen_at,
        "memory_version": int(p.flags.get("_memory_version", 0)),
        "topk_count": len(topk) if isinstance(topk, list) else 0,
        "tags": dict(tags),
    }


def create_runtime(
    *,
    role_plugin: RolePlugin,
    text_realizer: Optional[TextRealizer] = None,
    realizer_mode: Optional[str] = None,
    persist_enabled: bool = False,
    persist_every_n_turns: int = 1,
    state_path: Optional[Path | str] = None,
) -> EngineRuntime:
    """Create runtime with explicit role contract plugin."""
    # Optional per-runtime state path hook:
    # host wrappers can isolate persistence per NPC instance without mutating global STATE_PATH.
    mode = (realizer_mode or os.getenv("OG_REALIZER_MODE", "deterministic")).lower().strip()
    chosen_realizer = text_realizer if text_realizer is not None else _select_realizer(mode)
    resolved_state_path = Path(state_path) if state_path else None
    mind = load_engine(path=resolved_state_path) if persist_enabled else BarinMind()
    every_n = max(1, int(persist_every_n_turns))
    return EngineRuntime(
        mind=mind,
        role_plugin=role_plugin,
        text_realizer=chosen_realizer,
        realizer_mode=mode,
        persist_enabled=persist_enabled,
        persist_every_n_turns=every_n,
        state_path=resolved_state_path,
    )


def reset_runtime(runtime: EngineRuntime) -> None:
    runtime.sessions.clear()
    runtime.session_meta.clear()
    runtime.session_started_visit.clear()
    runtime.memory_index_by_player.clear()
    runtime.phrase_cooldowns.clear()
    runtime.recent_phrases_by_rel.clear()
    runtime.dirty = False
    runtime.dirty_turns = 0
    runtime.mind = load_engine(path=runtime.state_path) if runtime.persist_enabled else BarinMind()


def _get_or_create_session(
    runtime: EngineRuntime,
    *,
    npc_id: str,
    player_id: str,
    session_id: Optional[str] = None,
    seed: Optional[int] = None,
) -> str:
    sid = session_id or f"s_{uuid.uuid4().hex}"
    if sid not in runtime.sessions:
        s = TurnSession()
        if seed is not None:
            s.rng_seed = int(seed)
        if s.rng is None:
            s.rng = random.Random(s.rng_seed) if s.rng_seed is not None else random.Random()
        runtime.sessions[sid] = s
        runtime.session_meta[sid] = {"npc_id": npc_id, "player_id": player_id, "created_at": time.time()}
        runtime.session_started_visit[sid] = False
        return sid

    existing = runtime.session_meta.get(sid, {})
    if existing.get("player_id") and existing["player_id"] != player_id:
        raise ValueError("session_id is already bound to a different player_id")
    if existing.get("npc_id") and existing["npc_id"] != npc_id:
        raise ValueError("session_id is already bound to a different npc_id")
    return sid


def _get_player_for_session(runtime: EngineRuntime, sid: str, player_id: str, npc_id: str) -> PlayerModel:
    mind = runtime.mind
    rel_key = relationship_key(npc_id, player_id)
    if getattr(mind, "players", None) is None or rel_key not in mind.players:
        p = start_visit(mind, player_id, npc_id=npc_id)
        runtime.session_started_visit[sid] = True
        return p

    p = mind.players[rel_key]
    if not runtime.session_started_visit.get(sid, False):
        p = start_visit(mind, player_id, npc_id=npc_id)
        runtime.session_started_visit[sid] = True
    return p


def orchestrate_turn(
    runtime: EngineRuntime,
    *,
    npc_id: str = "ogbarin",
    player_id: str,
    text: str,
    session_id: Optional[str] = None,
    seed: Optional[int] = None,
    include_greeting: bool = True,
    role_plugin: Optional[RolePlugin] = None,
    profile_faction_id: Optional[str] = None,
    profile_speaker_label: Optional[str] = None,
) -> OrchestratedTurnResult:
    """
    Canonical turn orchestration for adapters (API/CLI).

    `role_plugin` is optional per call; when omitted, runtime.role_plugin is used.
    """
    profile = get_npc_profile(npc_id)
    active_role = role_plugin if role_plugin is not None else runtime.role_plugin
    role_id = str(getattr(active_role, "role_id", "") or "").strip().lower()
    if not role_id:
        role_id = str(profile.role_id).strip().lower() or "barkeep"
    if role_plugin is None and role_id != str(profile.role_id).strip().lower():
        try:
            from backend.barin.roles import ROLE_MAP, BarkeepRole

            role_cls = ROLE_MAP.get(str(profile.role_id).strip().lower(), BarkeepRole)
            active_role = role_cls()
            role_id = str(getattr(active_role, "role_id", profile.role_id)).strip().lower() or "barkeep"
        except Exception:
            role_id = str(profile.role_id).strip().lower() or "barkeep"
    _resolve_npc_self_state(runtime.mind, role_id)
    sid = _get_or_create_session(runtime, npc_id=npc_id, player_id=player_id, session_id=session_id, seed=seed)
    session = runtime.sessions[sid]
    if session.rng is None:
        session.rng = random.Random(session.rng_seed) if session.rng_seed is not None else random.Random()

    p = _get_player_for_session(runtime, sid, player_id, npc_id)
    rel_key = relationship_key(npc_id, player_id)
    recent_phrases = get_recent_phrases(runtime, rel_key)
    incoming_tags = set(classify_intent(text))
    role_pack = _role_profile_for(role_id)
    orientation_first_input = _is_identity_query((text or "").lower()) or bool(
        incoming_tags.intersection(_normalized_tag_set(role_pack.misclass_tags))
    )

    lines_out: list[str] = []
    was_first_turn = session.is_first_turn
    if session.is_first_turn and not lines_out and not orientation_first_input:
        greet = barin_greeting(runtime.mind, p, role_id=role_id, rng=session.rng)
        if greet:
            lines_out.append(greet if greet.startswith("Barin:") else f"Barin: {greet}")
            # Suppress prompt echo inside process_turn so first turn does not double-greet.
            p.flags["_greeting_emitted_turn"] = True

    cooldown_key = f"{rel_key}:{sanitize_identifier(role_id)}"
    cooldown = runtime.phrase_cooldowns.get(cooldown_key)
    if cooldown is None:
        cooldown = deque(maxlen=20)
        runtime.phrase_cooldowns[cooldown_key] = cooldown
    banned_phrases = list(cooldown)

    result = process_turn(
        runtime.mind,
        p,
        text,
        session=session,
        role_plugin=active_role,
        npc_id=npc_id,
        role_id=role_id,
        session_id=sid,
        banned_phrases=banned_phrases,
        text_realizer=runtime.text_realizer,
        recent_phrases=recent_phrases,
        profile_faction_id=profile_faction_id,
    )
    orientation_override = ""
    if isinstance(result.debug, dict):
        orientation_override = str(result.debug.get("orientation_override") or "")
    if was_first_turn and orientation_override in {"identity", "misclassification"}:
        lines_out = []
    lines_out.extend(result.lines)

    if result.memory_added:
        ensure_memory_cache(p, top_k=6)
        cached = runtime.memory_index_by_player.get(rel_key)
        memory_version = int(p.flags.get("_memory_version", 0))
        cached_version = int(cached.get("memory_version", -1)) if isinstance(cached, dict) else -1
        if cached_version != memory_version:
            _update_runtime_memory_index(runtime, p)

    if result.state_changed or result.memory_added or result.exit_requested:
        runtime.dirty = True
        runtime.dirty_turns += 1

    if result.exit_requested:
        decay_tick(runtime.mind, p, rng=session.rng)
        runtime.dirty = True
        runtime.dirty_turns = max(1, runtime.dirty_turns)
        runtime.sessions.pop(sid, None)
        runtime.session_meta.pop(sid, None)
        runtime.session_started_visit.pop(sid, None)

    should_persist = (
        runtime.persist_enabled
        and runtime.dirty
        and (result.exit_requested or runtime.dirty_turns >= runtime.persist_every_n_turns)
    )
    if should_persist:
        save_engine(runtime.mind, path=runtime.state_path)
        runtime.dirty = False
        runtime.dirty_turns = 0

    orchestrated = OrchestratedTurnResult(
        session_id=sid,
        npc_id=npc_id,
        player_id=player_id,
        lines=lines_out,
        exit_requested=result.exit_requested,
        hint_used=result.hint_used,
        rumor_fired=result.rumor_fired,
        irreversible_fired=result.irreversible_fired,
        need_prompt_next=result.need_prompt_next,
        brief_reply=result.brief_reply,
        state_changed=result.state_changed,
        memory_added=result.memory_added,
        meta={"realizer_id": runtime.text_realizer.realizer_id, "realizer_mode": runtime.realizer_mode},
        debug=dict(result.debug),
    )
    realizer_meta = result.debug.get("realizer_meta") if isinstance(result.debug, dict) else None
    if isinstance(realizer_meta, dict):
        orchestrated.meta.update(realizer_meta)
    post_processed = active_role.response_postprocess(orchestrated)
    final = post_processed if post_processed is not None else orchestrated
    # Defensive guard: keep NPC output prefixed and never mirror raw user text as NPC output.
    normalized_player_text = (text or "").strip().lower()
    sanitized_lines: list[str] = []
    for raw_line in list(final.lines):
        line = str(raw_line).strip()
        if not line:
            continue
        if normalized_player_text and line.lower() == normalized_player_text:
            continue
        if not _has_speaker_prefix(line):
            line = f"Barin: {line}"
        line_body = line.split(":", 1)[1].strip().lower() if ":" in line else line.lower()
        if normalized_player_text and line_body == normalized_player_text:
            continue
        sanitized_lines.append(line)
    final.lines = sanitized_lines
    speaker_label = str(profile_speaker_label or getattr(profile, "voice_label", "") or profile.display_name or "").strip()
    if speaker_label:
        relabeled: list[str] = []
        for line in final.lines:
            s = str(line).strip()
            body = s.split(":", 1)[1].strip() if ":" in s else s
            relabeled.append(f"{speaker_label}: {body}")
        final.lines = relabeled
    final.lines = dedupe_preserve_order(final.lines)[:4]
    for line in final.lines:
        canon = canonicalize_phrase(line)
        if canon:
            cooldown.append(canon)
        remember_phrase(runtime, rel_key, line)
    if isinstance(final.debug, dict):
        final.debug["realizer_id"] = runtime.text_realizer.realizer_id
    return final


ALLOWED_INTENTS = {
    "silence",
    "demand",
    "apology",
    "confession",
    "trade",
    "threat",
    "question",
    "reflect",
    "smalltalk",
}

# Single source of truth: post-recognition escalation eligibility.
ESCALATION_ELIGIBLE_INTENTS = {"question", "reflect", "confession"}

ONBOARDING_QUERY_PHRASES = (
    "what should i do",
    "what do i do",
    "what do i do first",
    "what now",
    "help",
    "start",
    "new here",
    "what do you want",
)


def _is_onboarding_query(text_low: str) -> bool:
    txt = text_low.strip()
    return any(phrase in txt for phrase in ONBOARDING_QUERY_PHRASES)


def classify_intent(player_input: str) -> list[str]:
    """
    Lightweight intent tag classifier for role alignment checks.
    """
    text = (player_input or "").strip()
    text_low = text.lower()
    detected: set[str] = set()

    canonical_intent = infer_intent(text, text_low)
    detected.add(canonical_intent)

    if _is_identity_query(text_low):
        detected.update({"identity_query", "role_query"})
    if any(k in text_low for k in TRANSACTIONAL_FRAME_KEYWORDS):
        detected.add("transactional")
    if any(k in text_low for k in PROTECTIVE_FRAME_KEYWORDS):
        detected.add("protective_framing")
    if any(k in text_low for k in STORY_FRAME_KEYWORDS):
        detected.add("story")
    if any(k in text_low for k in QUESTY_FRAME_KEYWORDS):
        detected.add("questy")
    if any(k in text_low for k in META_AI_FRAME_KEYWORDS):
        detected.add("meta_ai")

    return sorted(detected)


def infer_intent(text: str, text_low: str) -> str:
    txt = text_low
    if not txt:
        return "silence"
    if is_demand_text(txt):
        return "demand"
    if any(phrase in txt for phrase in TRADE_PHRASES):
        return "trade"
    if any(phrase in txt for phrase in APOLOGY_PHRASES):
        return "apology"
    if any(phrase in txt for phrase in REFLECT_PHRASES):
        return "reflect"
    if any(phrase in txt for phrase in CONFESSION_PHRASES):
        return "confession"
    if any(phrase in txt for phrase in THREAT_PHRASES):
        return "threat"
    if "?" in txt or any(phrase in txt for phrase in QUESTION_WORDS):
        return "question"
    return "smalltalk"


def note_intent(
    p: PlayerModel,
    text: str,
    text_low: str,
    intent: Optional[str] = None,
    allowed_intents: Optional[set[str]] = None,
) -> str:
    raw_intent = intent if intent is not None else infer_intent(text, text_low)
    valid_intents = allowed_intents if allowed_intents is not None else ALLOWED_INTENTS
    intent = raw_intent if raw_intent in valid_intents else "smalltalk"
    p.flags["last_intent"] = intent

    log = p.flags.setdefault("intent_log", [])
    if not isinstance(log, list):
        log = []
    log.append({"at": utc_now_iso(), "intent": intent})
    p.flags["intent_log"] = log[-24:]
    return intent


def can_use_memory_hint(p: PlayerModel) -> bool:
    # pause gate: don't allow back-to-back memory hints
    return p.flags.get("hint_pause_memory", 0) == 0


def set_memory_hint_pause(p: PlayerModel, turns: int = 1) -> None:
    p.flags["hint_pause_memory"] = turns


def tick_pauses(p: PlayerModel) -> None:
    pause = int(p.flags.get("hint_pause_memory", 0))
    if pause > 0:
        p.flags["hint_pause_memory"] = pause - 1


MISDIRECT_PREFIX_COLD = [
    "No.",
    "Not like that.",
    "You're reaching.",
    "Careful. You're assuming.",
]

MISDIRECT_HEDGE = [
    "Maybe.",
    "If you insist.",
    "As far as you need to know.",
    "That's one version of it.",
]

MISDIRECT_SUFFIX_WARM = [
    "...That's as close to honest as I get.",
    "...Don't make a shrine out of it.",
    "...And yes, I know what that sounds like.",
]


def apply_misdirection(text: str, interest: int, rng: Optional[random.Random] = None) -> str:
    """
    Choose safe rhetorical wrappers instead of doing word substitution.
    """
    rr = rng if rng is not None else random
    if not text:
        return text

    if interest <= 0:
        return f"{rr.choice(MISDIRECT_PREFIX_COLD)} {text}"

    if interest == 1:
        # mild hedge, keep the core sentence intact
        return f"{rr.choice(MISDIRECT_HEDGE)} {text}"

    if interest >= 3:
        # slightly more openness, but still biased
        return f"{text} {rr.choice(MISDIRECT_SUFFIX_WARM)}"

    return text


def barin_reply(
    mind: BarinMind,
    p: PlayerModel,
    player_text: str,
    player_text_low: str,
    intent: Optional[str] = None,
    turn_ctx: Optional[TurnContext] = None,
    brief: bool = False,
    rng: Optional[random.Random] = None,
    turn_result: Optional[TurnResult] = None,
    role_id: str = "barkeep",
    faction_id: Optional[str] = None,
    recent_phrases: Optional[set[str]] = None,
) -> str:
    rr = rng if rng is not None else random

    def out(reply: str, branch_type: str = "") -> str:
        if branch_type in {"rumor", "memory_hint"}:
            conf = 0.25 if branch_type == "rumor" else 0.65
            mem_layer = "myth" if branch_type == "rumor" else "long"
            tier = choose_distortion_tier(
                confidence=conf,
                memory_layer=mem_layer,
                role_id=role_id,
            )
            reply = distort_rumor_text(reply, tier=tier, confidence=conf, rng=rr)
        if FEATURE_MISDIRECTION:
            # Apply misdirection only to substantive branches to avoid awkward brief filler cadence.
            if len(reply) > 40 or branch_type in {
                "distance",
                "tension_impatient",
                "tension_patient",
                "orientation",
                "soft_win",
                "irreversible",
                "rumor",
                "aftermath",
                "low_trust",
                "status",
                "memory_hint",
            }:
                return apply_misdirection(reply, int(getattr(p, "interest", 1)), rng=rr)
        return reply

    ctx = pre_response_filter(mind, p)

    d = ctx["distance"]
    trust = ctx["trust"]
    rep = ctx["reputation"]
    hint = ctx["memory_hint"]
    txt = turn_ctx.text_low if turn_ctx is not None else player_text_low
    is_demand = is_demand_text(txt)
    resolved_intent = intent if intent is not None else infer_intent(player_text, player_text_low)
    recent = set(recent_phrases or set())
    prefer_tags = _derive_prefer_tags(role_id, resolved_intent, p, player_text_low)

    # 1) Highest priority: distance / danger / high-tier guardedness
    if d > 0.75:
        phr = select_phrase(role_id, "refuse", prefer_tags=prefer_tags, avoid_texts=recent, rng=rr)
        if phr:
            return out(phr, branch_type="distance")
        return out(pick_non_repeating(p, "distance_reply", DISTANCE_LINES, rng=rr), branch_type="distance")

    resolved_faction_id = str(faction_id or role_id).strip().lower() or "neutral"
    should_surface_rumor = not any(
        token in txt for token in ("half", "discount", "cheaper", "deal", "price", "cost", "buy", "sell", "trade")
    )
    shared = (
        maybe_surface_rumor_line(
            mind=mind,
            faction_id=resolved_faction_id,
            player_id=p.player_id,
            rng=rr,
            known_player_ids_in_faction=[pm.player_id for pm in mind.players.values() if str(getattr(pm, "player_id", "")).strip()],
        )
        if should_surface_rumor
        else None
    )
    if shared:
        if turn_result is not None:
            turn_result.rumor_fired = True
        if maybe_record_rumor_as_memory(mind, p, shared, rng=rr) and turn_result is not None:
            turn_result.memory_added = True
        return out(shared, branch_type="rumor")

    if resolved_intent == "question" and p.trust < 0.2:
        line = select_phrase(role_id, "question", prefer_tags=prefer_tags, avoid_texts=recent, rng=rr) or pick_non_repeating(
            p,
            "orientation",
            ORIENTATION_DISTANT + ORIENTATION_DISTANT_ALT,
            rng=rr,
        )
        return out(line, branch_type="orientation")

    # 2) Demanding tone: Barin resents pressure (fear of irrelevance + control)
    if is_demand:
        line = select_phrase(role_id, "refuse", prefer_tags=prefer_tags, avoid_texts=recent, rng=rr) or pick_non_repeating(
            p,
            "tension_impatient",
            TENSION_IMPATIENT + TENSION_IMPATIENT_ALT,
            rng=rr,
        )
        return out(line, branch_type="tension_impatient")

    # 3) Low trust warning
    if trust < -0.4:
        phr = select_phrase(role_id, "refuse", prefer_tags=prefer_tags, avoid_texts=recent, rng=rr)
        if phr:
            return out(phr, branch_type="low_trust")
        return out(pick_non_repeating(p, "low_trust_reply", LOW_TRUST_LINES, rng=rr), branch_type="low_trust")

    # 4) Status flavor (rumor tier)
    if rep in ["spoken_of", "mythic"] and trust > 0.3:
        return out(pick_non_repeating(p, "status_spoken_reply", STATUS_SPOKEN_LINES, rng=rr), branch_type="status")

    # Memory hint (rare tell; not default)
    if hint and trust > -0.2 and can_use_memory_hint(p) and not is_demand:
        # tune frequency: base chance, increased slightly by trust
        chance = 0.22 + max(0.0, trust) * 0.18  # ~22% to ~40%
        if p.flags.get("scar_impatient"):
            chance = max(0.08, chance - 0.08)
        if rr.random() < chance:
            # Two ticks because pauses are decremented at turn start.
            # This guarantees at least one full subsequent turn without a hint.
            set_memory_hint_pause(p, turns=2)
            if turn_result is not None:
                turn_result.hint_used = True
            return out(pick([s.format(hint=hint) for s in MEMORY_HINT_LINES], rng=rr), branch_type="memory_hint")

    if (
        resolved_intent == "question"
        and p.trust >= SOFT_WIN_TRUST_THRESHOLD
        and not p.flags.get("soft_win_seen")
    ):
        p.flags["soft_win_seen"] = True
        p.flags["recognition_fired"] = True
        p.flags["recognition_followup_pending"] = True
        line = pick_non_repeating(
            p,
            "soft_win",
            SOFT_WIN_RECOGNITION + SOFT_WIN_RECOGNITION_ALT,
            rng=rr,
        )
        line = select_phrase(role_id, "recognition", prefer_tags=prefer_tags, avoid_texts=recent, rng=rr) or line
        return out(line, branch_type="soft_win")

    if resolved_intent == "question" and p.trust >= 0.15 and not p.flags.get("soft_win_seen"):
        line = select_phrase(role_id, "question", prefer_tags=prefer_tags, avoid_texts=recent, rng=rr) or pick_non_repeating(
            p,
            "ack_pre_soft",
            ACK_PRE_SOFT_WIN,
            rng=rr,
        )
        return out(line, branch_type="ack")

    if (
        resolved_intent in {"question", "reflect"}
        and p.trust >= PATIENT_TENSION_TRUST_MIN
    ):
        phrase_intent = "reflect" if resolved_intent == "reflect" else "question"
        line = select_phrase(role_id, phrase_intent, prefer_tags=prefer_tags, avoid_texts=recent, rng=rr) or pick_non_repeating(
            p,
            "tension_patient",
            TENSION_PATIENT + TENSION_PATIENT_ALT,
            rng=rr,
        )
        return out(line, branch_type="tension_patient")

    if p.flags.get("irreversible_fired"):
        pool = AFTERMATH_WARM if not p.flags.get("scar_impatient") else AFTERMATH_COLD
        line = select_phrase(role_id, "idle", prefer_tags=prefer_tags, avoid_texts=recent, rng=rr) or pick_non_repeating(
            p,
            "aftermath",
            pool,
            rng=rr,
        )
        return out(line, branch_type="aftermath")

    # 6) Default baseline
    if brief:
        phr = select_phrase(role_id, "idle", prefer_tags=prefer_tags, avoid_texts=recent, rng=rr)
        if phr:
            return out(phr)
        return out(pick_non_repeating(p, "default_reply_brief", DEFAULT_LINES_BRIEF, rng=rr))
    phr = select_phrase(role_id, "idle", prefer_tags=prefer_tags, avoid_texts=recent, rng=rr)
    if phr:
        return out(phr)
    return out(pick_non_repeating(p, "default_reply", DEFAULT_LINES, rng=rr))


def process_turn(
    mind: BarinMind,
    p: PlayerModel,
    player_text: str,
    *,
    session: TurnSession,
    role_plugin: Optional[RolePlugin] = None,
    npc_id: str = "ogbarin",
    role_id: str = "barkeep",
    session_id: Optional[str] = None,
    banned_phrases: Optional[list[str]] = None,
    text_realizer: Optional[TextRealizer] = None,
    recent_phrases: Optional[set[str]] = None,
    profile_faction_id: Optional[str] = None,
) -> TurnResult:
    """
    Turn contract v0.2 (single source of truth for one interaction step).

    Inputs:
    - `mind`: global Barin state container (players, mood, caps).
    - `p`: current player model to mutate for this turn.
    - `player_text`: raw player message text for the turn.
    - `session`: ephemeral session state (RNG, prompt cadence, turn index).
    - `role_plugin`: role contract that can restrict allowed intents.
    - `npc_id`: current NPC relationship id, used to scope state.
    - `role_id`: active role id for realization.
    - `session_id`: active session id for deterministic realization context.
    - `banned_phrases`: cooldown phrases to avoid repeating.
    - `text_realizer`: phrasing layer; deterministic if unset.

    Mutates:
    - player state (`p`): trust, interest, flags, memories, pause counters.
    - session state (`session`): RNG lifecycle, turn_index, prompt cadence flags.

    Determinism:
    - Uses only `session.rng` for turn randomness.
    - If `session.rng` is unset, it is initialized once from `session.rng_seed`.

    Guarantees:
    - For normal text input, returns `TurnResult` without raising.
    - For exit text (`exit`/`quit`), sets `result.exit_requested = True`.
    - Sets `result.hint_used = True` only when the memory-hint reply branch is chosen.
    - Sets `result.need_prompt_next` to drive next-turn prompt cadence.

    CLI responsibilities:
    - Read user text, call `process_turn`, print `result.lines`.
    - Persist state (e.g., save on loop exit/finally).
    - Do not implement turn rules (trust/interest/memory logic belongs here).
    """
    res = TurnResult()

    # Session-scoped RNG: never reseed global random inside process_turn.
    if session.rng is None:
        # If rng_seed is None, choose a default seed-less Random instance
        session.rng = random.Random(session.rng_seed) if session.rng_seed is not None else random.Random()
    rr = session.rng

    turn_ctx = build_turn_context(player_text)
    profile = get_npc_profile(npc_id)
    player_text = turn_ctx.text
    player_text_low = turn_ctx.text_low
    p.flags["npc_id"] = npc_id
    recent_phrase_texts = recent_phrases if recent_phrases is not None else set()

    def finalize_turn() -> None:
        p.flags.pop("_greeting_emitted_turn", None)
        session.need_prompt = res.need_prompt_next
        session.is_first_turn = False
        session.turn_index += 1

    def finalize_response() -> TurnResult:
        # Presentation-only safeguard: avoid duplicate exact lines in one turn output.
        res.lines = dedupe_preserve_order(res.lines)
        finalize_turn()
        return res

    # Exit request (engine-level so CLI stays dumb)
    if player_text_low in {"exit", "quit"}:
        res.exit_requested = True
        res.state_changed = False
        return finalize_response()
    ensure_memory_cache(p, top_k=6)

    # Prompt gating: single source of truth for cadence.
    show_prompt = (session.is_first_turn or session.need_prompt) and not bool(p.flags.get("_greeting_emitted_turn"))
    if show_prompt:
        warm_bonus = 1 if p.flags.get("has_been_weighed") else 0
        if p.flags.get("scar_impatient"):
            warm_bonus = max(0, warm_bonus - 1)
        effective_interest_for_prompt = min(3, int(getattr(p, "interest", 1)) + warm_bonus)
        prompt_pool = PROMPT_LINES_WARM if effective_interest_for_prompt >= 2 else PROMPT_LINES_COLD
        prompt_intent = "greet" if session.is_first_turn else "idle"
        prompt_line = select_phrase(
            role_id,
            prompt_intent,
            prefer_tags=_derive_prefer_tags(role_id, prompt_intent, p, player_text_low),
            avoid_texts=recent_phrase_texts,
            rng=rr,
        ) or pick_non_repeating(p, "turn_prompt", prompt_pool, rng=rr)
        res.lines.append(f"Barin: {prompt_line}")
        p.last_barin_line = prompt_line
        res.brief_reply = True

    # Tick pause gates
    tick_pauses(p)

    # Intent pipeline
    allowed_intents = set(ALLOWED_INTENTS)
    if role_plugin is not None and role_plugin.allowed_intents:
        allowed_intents = set(role_plugin.allowed_intents)
        # Keep safe fallbacks even for strict role profiles.
        allowed_intents.update({"silence", "smalltalk"})
    intent = infer_intent(player_text, player_text_low)
    intent = note_intent(
        p,
        player_text,
        player_text_low,
        intent=intent,
        allowed_intents=allowed_intents,
    )
    res.intent = intent
    detected_tags = set(classify_intent(player_text))
    detected_tags.add(intent)
    role_pack = _role_profile_for(role_id)
    _resolve_npc_self_state(mind, role_id)
    p.flags["role_id"] = role_id
    p.flags["last_detected_tags"] = sorted(detected_tags)

    # Onboarding + anti-loop breaker state (relationship-local via player flags).
    stage = int(p.flags.get("onboarding_stage", 0))
    completed = bool(p.flags.get("onboarding_completed", False))
    if stage == 0 and session.is_first_turn:
        stage = 1
        p.flags["onboarding_stage"] = stage

    stall_hit = _is_onboarding_query(player_text_low)
    stall_log = p.flags.get("stall_recent")
    if not isinstance(stall_log, list):
        stall_log = []
    stall_log.append(1 if stall_hit else 0)
    stall_log = stall_log[-6:]
    p.flags["stall_recent"] = stall_log
    force_breaker = sum(int(x) for x in stall_log) > 2

    # Trust update (current signature)
    trust_update(p, turn_ctx, detected_tags=detected_tags, role_pack=role_pack)
    faction_id = str(profile_faction_id or getattr(profile, "faction_id", "") or getattr(role_pack, "faction_id", "") or role_id).strip().lower() or "neutral"
    rumor_tick = maybe_update_rumor_state(
        mind=mind,
        npc_id=npc_id,
        player=p,
        role_id=role_id,
        faction_id=faction_id,
        rng=rr,
        known_player_ids_in_faction=[pm.player_id for pm in mind.players.values() if str(getattr(pm, "player_id", "")).strip()],
    )
    res.debug["rumor_tick"] = rumor_tick
    res.state_changed = True

    # Greeting-only first user-visible interaction for trivial salutations / handshake.
    if session.is_first_turn and bool(p.flags.get("_greeting_emitted_turn")) and _is_trivial_greeting(player_text_low):
        res.debug["orientation_override"] = "trivial_greeting"
        res.need_prompt_next = False
        res.brief_reply = True
        return finalize_response()

    # Highest-priority identity override: answer role questions before onboarding/cadence branches.
    if _is_identity_query(player_text_low):
        self_role = str(getattr(mind, "role", "") or "").strip()
        if not self_role:
            self_role, _ = _resolve_npc_self_state(mind, role_id)
        identity_lines = list(role_pack.identity_lines or [])
        identity_line = rr.choice(identity_lines) if identity_lines else f"I am {self_role}."
        res.lines = [f"Barin: {identity_line.format(role=self_role)}"]
        p.last_barin_line = identity_line
        res.debug["orientation_override"] = "identity"
        res.need_prompt_next = False
        res.brief_reply = False
        return finalize_response()

    # Surface one-time misclassification correction even when later branches short-circuit.
    if bool(p.flags.get("role_misclassification_ack_pending")):
        mis_lines = list(role_pack.misclassification_lines or [])
        if mis_lines:
            correction = rr.choice(mis_lines)
            res.lines = [f"Barin: {correction}"]
            p.last_barin_line = correction
        p.flags["role_misclassification_ack_pending"] = False
        res.debug["orientation_override"] = "misclassification"
        res.need_prompt_next = False
        res.brief_reply = False
        return finalize_response()

    if ((not completed) and stage >= 1 and stall_hit) or force_breaker:
        if role_id == "vendor":
            vendor_tags = ["business_focused", "clipped", "transactional", "opening"]
            wrapper = select_phrase(
                role_id,
                "greet",
                prefer_tags=vendor_tags,
                avoid_texts=recent_phrase_texts,
                avoid_tags=["terms"],
                rng=rr,
            ) or select_phrase(
                role_id,
                "idle",
                prefer_tags=vendor_tags,
                avoid_texts=recent_phrase_texts,
                avoid_tags=["terms"],
                rng=rr,
            )
        else:
            wrapper = select_phrase(
                role_id,
                "idle",
                prefer_tags=_derive_prefer_tags(role_id, "idle", p, player_text_low),
                avoid_texts=recent_phrase_texts,
                rng=rr,
            )
        if not wrapper:
            wrapper = (
                "Choose one and mean it."
                if role_id == "barkeep"
                else "Pick one path and commit."
            )
        res.lines.append(f"Barin: {wrapper}")
        res.lines.append("Barin: 1) Tell me one true thing you want tonight.")
        res.lines.append("Barin: 2) Place one item on the bar. Describe it.")
        p.flags["onboarding_stage"] = 2
        p.flags["onboarding_completed"] = True
        res.need_prompt_next = False
        res.brief_reply = False
        res.debug = {
            "npc_id": npc_id,
            "last_player_text": player_text,
            "seed": session.rng_seed,
            "trust": getattr(p, "trust", None),
            "interest": getattr(p, "interest", None),
            "visits": getattr(p, "visits", None),
            "last_intent": p.flags.get("last_intent"),
            "has_been_weighed": p.flags.get("has_been_weighed"),
            "onboarding_choice_offered": True,
            "anti_loop_forced": force_breaker,
        }
        return finalize_response()

    # Irreversible moment (current signature)
    moment = check_irreversible_flag(p)
    if moment == "weighed":
        res.irreversible_fired = True
        p.flags["irreversible_fired"] = True
        line = pick_non_repeating(
            p,
            "irreversible_weighed",
            IRREVERSIBLE_WEIGHED + IRREVERSIBLE_WEIGHED_FOLLOW,
            rng=rr,
        )
        res.lines.append(f"Barin: {line}")
        res.need_prompt_next = True
        res.brief_reply = True

    # Low-effort path
    low = is_low_effort_text(player_text_low)
    res.low_effort = low
    recognition_followup_due_now = bool(p.flags.get("recognition_followup_pending", False))
    if intent == "demand" or low:
        p.flags["negative_scar_strikes"] = int(p.flags.get("negative_scar_strikes", 0)) + 1

    if low:
        # interest drop if tracked
        if hasattr(p, "interest") and p.interest is not None:
            p.interest = clamp(p.interest - 1, 0, 3)

        # scold
        scold_lines = [
            "Slow down.",
            "If you rush, you miss what matters.",
            "Answers don't come to people who grab.",
            "They come to people who wait.",
        ]
        scold = select_phrase(
            role_id,
            "scold",
            prefer_tags=_derive_prefer_tags(role_id, "scold", p, player_text_low),
            avoid_texts=recent_phrase_texts,
            rng=rr,
        ) or pick_non_repeating(p, "scold_reply", scold_lines, rng=rr)
        res.lines.append(f"Barin: {scold}")
        p.last_barin_line = scold
        scar_pre = bool(p.flags.get("scar_impatient"))
        scar_added = maybe_record_negative_scar(mind, p, player_text, intent)
        if scar_added:
            res.memory_added = True
        scar_post = bool(p.flags.get("scar_impatient"))
        if not scar_pre and scar_post:
            p.flags["irreversible_fired"] = True
            for line in IRREVERSIBLE_SCARRED + IRREVERSIBLE_SCARRED_FOLLOW + AFTERMATH_COLD:
                res.lines.append(f"Barin: {line}")
            res.irreversible_fired = True

        if recognition_followup_due_now and intent in ESCALATION_ELIGIBLE_INTENTS:
            forced_escalation = select_phrase(
                role_id,
                "escalation",
                prefer_tags=_derive_prefer_tags(role_id, "escalation", p, player_text_low),
                avoid_texts=recent_phrase_texts,
                rng=rr,
            ) or pick_non_repeating(
                p,
                "post_recognition_escalation",
                POST_RECOGNITION_ESCALATION_LINES,
                rng=rr,
            )
            p.flags["recognition_followup_pending"] = False
            p.flags["recognition_followup_done"] = True
            res.lines.append(f"Barin: {forced_escalation}")
        elif recognition_followup_due_now:
            # One-turn window: consume pending follow-up even when intent is not escalation-eligible.
            p.flags["recognition_followup_pending"] = False

        res.need_prompt_next = True
        res.brief_reply = True
        res.debug = {
            "npc_id": npc_id,
            "last_player_text": player_text,
            "seed": session.rng_seed,
            "trust": getattr(p, "trust", None),
            "interest": getattr(p, "interest", None),
            "visits": getattr(p, "visits", None),
            "last_intent": p.flags.get("last_intent"),
            "has_been_weighed": p.flags.get("has_been_weighed"),
        }
        return finalize_response()

    # Interest update
    i = int(getattr(p, "interest", 1))
    if intent in {"question", "reflect"}:
        i = min(3, i + 1)
    else:
        # rollout rule: inertia only after has_been_weighed
        effective_inertia = FEATURE_EMOTIONAL_INERTIA and p.flags.get("has_been_weighed", False)
        if not effective_inertia:
            # old behavior: drift toward 1
            if i > 1:
                i -= 1
            elif i < 1:
                i += 1
        else:
            # inertia behavior (flag ON)
            if i >= 2 and rr.random() < 0.10:
                i -= 1
            elif i <= 1 and rr.random() < 0.10:
                i += 1
    p.interest = max(0, min(3, i))

    # Memory intake (current signature order: p, mind, ...)
    if memory_intake(p, mind, turn_ctx, rng=rr):
        res.memory_added = True

    # Guaranteed early recognition callback: fire once by turn 5 for non-low-effort turns.
    forced_recognition_line: Optional[str] = None
    turns_with_player = session.turn_index + 1
    if (
        turns_with_player >= 5
        and not low
        and not p.flags.get("recognition_fired", False)
    ):
        forced_recognition_line = select_phrase(
            role_id,
            "recognition",
            prefer_tags=_derive_prefer_tags(role_id, "recognition", p, player_text_low),
            avoid_texts=recent_phrase_texts,
            rng=rr,
        ) or pick_non_repeating(
            p,
            "forced_recognition",
            RECOGNITION_CALLBACK_LINES,
            rng=rr,
        )
        p.flags["recognition_fired"] = True
        p.flags["recognition_followup_pending"] = True

    post_recognition_escalation_line: Optional[str] = None
    if recognition_followup_due_now and intent in ESCALATION_ELIGIBLE_INTENTS:
        post_recognition_escalation_line = select_phrase(
            role_id,
            "escalation",
            prefer_tags=_derive_prefer_tags(role_id, "escalation", p, player_text_low),
            avoid_texts=recent_phrase_texts,
            rng=rr,
        ) or pick_non_repeating(
            p,
            "post_recognition_escalation",
            POST_RECOGNITION_ESCALATION_LINES,
            rng=rr,
        )
        p.flags["recognition_followup_pending"] = False
        p.flags["recognition_followup_done"] = True
    elif recognition_followup_due_now:
        # One-turn window: consume pending follow-up even when intent is not escalation-eligible.
        p.flags["recognition_followup_pending"] = False

    # Reply (current signature)
    brief = res.brief_reply or bool(res.lines)
    deterministic_base_reply = ""
    if post_recognition_escalation_line is not None:
        deterministic_base_reply = f"Barin: {post_recognition_escalation_line}"
    elif forced_recognition_line is not None:
        deterministic_base_reply = f"Barin: {forced_recognition_line}"
    else:
        deterministic_base_reply = barin_reply(
            mind,
            p,
            player_text,
            player_text_low,
            intent=intent,
            turn_ctx=turn_ctx,
            brief=brief,
            rng=rr,
            turn_result=res,
            role_id=role_id,
            faction_id=faction_id,
            recent_phrases=recent_phrase_texts,
        )
    if deterministic_base_reply:
        deterministic_base_reply = (
            deterministic_base_reply
            if str(deterministic_base_reply).startswith("Barin:")
            else f"Barin: {deterministic_base_reply}"
        )

    topk = p.flags.get("_memory_topk", [])
    selected_memory_snippets: list[str] = []
    if isinstance(topk, list):
        for item in topk[:3]:
            if isinstance(item, dict) and item.get("fact"):
                selected_memory_snippets.append(str(item["fact"]))

    plan = TurnPlan(
        player_id=p.player_id,
        npc_id=npc_id,
        role_id=role_id,
        intent=intent,
        seed=session.rng_seed,
        session_id=session_id,
        tone_profile=getattr(role_plugin, "tone_profile", {}) if role_plugin is not None else {},
        domain_rules=getattr(role_plugin, "domain_rules", {}) if role_plugin is not None else {},
        required_beats={
            "forced_recognition": forced_recognition_line is not None,
            "post_recognition_escalation": post_recognition_escalation_line is not None,
            "low_effort": low,
            "irreversible_fired": res.irreversible_fired,
        },
        selected_memory_snippets=selected_memory_snippets,
        key_facts=[deterministic_base_reply] if deterministic_base_reply else [],
        banned_phrases=list(banned_phrases or []),
        max_lines=1,
    )
    active_realizer = text_realizer if text_realizer is not None else DeterministicRealizer()
    realized = active_realizer.realize(plan)
    realized_lines = [str(x) for x in (realized.lines or []) if str(x).strip()]
    if not realized_lines and deterministic_base_reply:
        realized_lines = [deterministic_base_reply]
    for reply in realized_lines:
        res.lines.append(reply if str(reply).startswith("Barin:") else f"Barin: {reply}")

    realizer_meta = dict(realized.meta or {})
    active_faction_rumor = (getattr(mind, "faction_rumors", {}) or {}).get(str(faction_id), {}).get(str(p.player_id), {})
    res.debug = {
        "npc_id": npc_id,
        "last_player_text": player_text,
        "seed": session.rng_seed,
        "trust": getattr(p, "trust", None),
        "interest": getattr(p, "interest", None),
        "visits": getattr(p, "visits", None),
        "last_intent": p.flags.get("last_intent"),
        "last_detected_tags": p.flags.get("last_detected_tags", []),
        "role_misclassified_last_turn": p.flags.get("role_misclassified_last_turn", False),
        "self_role": getattr(mind, "role", "observer"),
        "self_role_tags": list(getattr(mind, "role_tags", []) or []),
        "has_been_weighed": p.flags.get("has_been_weighed"),
        "realizer_id": active_realizer.realizer_id,
        "realizer_meta": realizer_meta,
        "faction_id": faction_id,
        "active_faction_rumor": dict(active_faction_rumor or {}),
    }
    return finalize_response()


def load_engine(path: Optional[Path | str] = None) -> BarinMind:
    target = Path(path) if path else STATE_PATH
    return load_mind(target)


def save_engine(mind: BarinMind, path: Optional[Path | str] = None) -> None:
    mind.updated_at = utc_now_iso()
    target = Path(path) if path else STATE_PATH
    save_mind(target, mind)
