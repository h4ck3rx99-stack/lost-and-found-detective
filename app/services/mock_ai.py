"""Deterministic offline AI (MOCK MODE).

Used when no Gemini API key is configured, and as the safe fallback when a live call
exhausts its retries. Every function is pure and repeatable, so tests and demos produce
identical results on every machine.
"""

from __future__ import annotations

import difflib
import hashlib
import math
import re
from typing import Any

from app.config import settings

EMBEDDING_DIM = 256

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "at",
        "by",
        "for",
        "found",
        "from",
        "in",
        "is",
        "it",
        "left",
        "lost",
        "my",
        "near",
        "of",
        "on",
        "or",
        "picked",
        "report",
        "small",
        "the",
        "to",
        "up",
        "was",
        "with",
    }
)

_TOKEN_SYNONYMS: dict[str, str] = {
    "airdopes": "earphones",
    "airpods": "earphones",
    "buds": "earphones",
    "earbud": "earphones",
    "earbuds": "earphones",
    "headphone": "earphones",
    "headphones": "earphones",
    "backpack": "bag",
    "rucksack": "bag",
    "handbag": "bag",
    "satchel": "bag",
    "thermosteel": "bottle",
    "flask": "bottle",
    "tumbler": "bottle",
    "navy": "blue",
    "charcoal": "grey",
    "gray": "grey",
    "silver": "metallic",
    "stainless": "steel",
    "keychain": "carabiner",
}

_CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    (
        "earphones",
        (
            r"\bearphones?\b",
            r"\bearbuds?\b",
            r"\bairpods?\b",
            r"\bairdopes?\b",
            r"\bheadphones?\b",
            r"\btws\b",
            r"\banc\b",
        ),
    ),
    (
        "id_card",
        (
            r"\bid\s*card\b",
            r"\bstudent\s*id\b",
            r"\bidentity\s*card\b",
            r"\blanyards?\b",
            r"\bsmart\s*card\b",
            r"\bbadges?\b",
        ),
    ),
    (
        "jewellery",
        (
            r"\brings?\b",
            r"\bwatch(?:es)?\b",
            r"\bsmartwatch(?:es)?\b",
            r"\bbracelets?\b",
            r"\bnecklaces?\b",
            r"\bearrings?\b",
            r"\bchains?\b",
            r"\bpendants?\b",
        ),
    ),
    ("calculator", (r"\bcalculators?\b", r"\bcasio\b", r"\bfx-?991\w*", r"\bscientific\b")),
    (
        "bag",
        (
            r"\bbackpacks?\b",
            r"\bbags?\b",
            r"\brucksacks?\b",
            r"\btotes?\b",
            r"\bsatchels?\b",
            r"\bduffels?\b",
            r"\bpouch(?:es)?\b",
        ),
    ),
    (
        "bottle",
        (
            r"\bbottles?\b",
            r"\bflasks?\b",
            r"\bthermos(?:teel)?\b",
            r"\bmilton\b",
            r"\bcello\b",
            r"\bhydro\b",
        ),
    ),
    (
        "charger",
        (r"\bchargers?\b", r"\badapters?\b", r"\bpower\s*banks?\b", r"\busb-?c\b", r"\bcables?\b"),
    ),
    ("keys", (r"\bkeys?\b", r"\bkeyrings?\b", r"\bfobs?\b")),
    ("umbrella", (r"\bumbrellas?\b", r"\bparasols?\b")),
    (
        "phone",
        (
            r"\bphones?\b",
            r"\biphones?\b",
            r"\bsmartphones?\b",
            r"\bmobiles?\b",
            r"\bpixel\b",
            r"\boneplus\b",
            r"\bsamsung\b",
        ),
    ),
    ("wallet", (r"\bwallets?\b", r"\bpurses?\b", r"\bcardholders?\b", r"\bbillfolds?\b")),
    ("laptop", (r"\blaptops?\b", r"\bmacbooks?\b", r"\bthinkpads?\b", r"\bchromebooks?\b")),
    (
        "stationery",
        (
            r"\bpens?\b",
            r"\bpencils?\b",
            r"\bnotebooks?\b",
            r"\bdiar(?:y|ies)\b",
            r"\bmarkers?\b",
            r"\bgeometry\b",
        ),
    ),
    (
        "clothing",
        (
            r"\bjackets?\b",
            r"\bhoodies?\b",
            r"\bsweaters?\b",
            r"\bcaps?\b",
            r"\bhats?\b",
            r"\bscar(?:f|ves)\b",
            r"\bshirts?\b",
            r"\bblazers?\b",
        ),
    ),
]

_COLORS: tuple[str, ...] = (
    "black",
    "blue",
    "navy",
    "red",
    "green",
    "yellow",
    "grey",
    "gray",
    "silver",
    "white",
    "brown",
    "pink",
    "purple",
    "orange",
    "gold",
)

_BRANDS: tuple[str, ...] = (
    "Milton",
    "Cello",
    "Casio",
    "boAt",
    "Apple",
    "Samsung",
    "OnePlus",
    "Sony",
    "JBL",
    "Wildcraft",
    "American Tourister",
    "Dell",
    "HP",
    "Lenovo",
    "NIAT",
)

_MATERIALS: tuple[str, ...] = (
    "stainless steel",
    "steel",
    "plastic",
    "leather",
    "fabric",
    "canvas",
    "nylon",
    "metal",
    "silicone",
    "glass",
)


def normalize_vector(vec: list[float]) -> list[float]:
    """L2-normalize a float vector, returning a zero vector if norm is 0."""
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    return [float(v / norm) for v in vec]


def _tokenize_for_embedding(text: str) -> list[str]:
    """Extract normalized domain tokens, synonyms, and character n-grams."""
    raw_tokens = re.findall(r"[a-z0-9]+", text.lower())
    tokens: list[str] = []
    for tok in raw_tokens:
        if len(tok) <= 1 or tok in _STOPWORDS:
            continue
        canonical = _TOKEN_SYNONYMS.get(tok, tok)
        tokens.append(canonical)
        if canonical != tok:
            tokens.append(tok)
    return tokens


def mock_embed_text(text: str) -> list[float]:
    """Compute a deterministic 256-dim signed hashing-trick embedding."""
    vec = [0.0] * EMBEDDING_DIM
    tokens = _tokenize_for_embedding(text)
    if not tokens:
        return vec

    weighted_features: list[tuple[str, float]] = []
    for tok in tokens:
        weighted_features.append((f"w:{tok}", 2.0))
        if len(tok) >= 4:
            for idx in range(len(tok) - 3):
                weighted_features.append((f"c:{tok[idx : idx + 4]}", 0.4))

    for i in range(len(tokens) - 1):
        weighted_features.append((f"b:{tokens[i]}_{tokens[i + 1]}", 1.2))

    for feat, weight in weighted_features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "little") % EMBEDDING_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[bucket] += sign * weight

    return normalize_vector(vec)


def _infer_category(text: str) -> str:
    """Infer one of the 15 fixed categories using word-bounded regex rules."""
    lower = text.lower()
    for category, patterns in _CATEGORY_RULES:
        for pat in patterns:
            if re.search(pat, lower):
                return category
    return "other"


def _extract_first_match(text: str, candidates: tuple[str, ...]) -> str:
    """Return first matching candidate keyword (preserving candidate casing)."""
    lower = text.lower()
    for candidate in candidates:
        if re.search(rf"\b{re.escape(candidate.lower())}\b", lower):
            return candidate
    return ""


def _extract_clause(text: str, patterns: tuple[str, ...]) -> str:
    """Extract short descriptive snippet around private-attribute indicators."""
    for pat in patterns:
        match = re.search(pat, text, flags=re.IGNORECASE)
        if match:
            return match.group(0).strip(" .,;:")
    return ""


def mock_extract_attributes(
    image_bytes: bytes | None,
    title: str,
    description: str,
) -> dict[str, Any]:
    """Deterministic keyword-based attribute extraction for MOCK MODE."""
    combined = f"{title}. {description}".strip()
    category = _infer_category(combined)
    color = _extract_first_match(combined, _COLORS)
    if color == "gray":
        color = "grey"
    elif color == "navy":
        color = "blue"

    brand = _extract_first_match(combined, _BRANDS)
    material = _extract_first_match(combined, _MATERIALS)

    size_match = re.search(r"\b(\d+(?:\.\d+)?\s*(?:l|ml|oz|gb|inch|cm))\b", combined, re.IGNORECASE)
    size = size_match.group(1) if size_match else ""

    condition = ""
    for cond in ("new", "good", "used", "worn", "broken", "cracked", "scratched"):
        if re.search(rf"\b{cond}\b", combined, re.IGNORECASE):
            condition = cond
            break

    stickers = _extract_clause(
        combined,
        (
            r"(?:[a-z0-9]+\s+){0,3}sticker(?:\s+of\s+[a-z0-9\s]{1,25})?",
            r"decal\s+[a-z0-9\s]{1,25}",
        ),
    )
    scratches = _extract_clause(
        combined,
        (
            r"(?:diagonal|small|visible|deep|light)?\s*(?:scratch|scratches|dent|crack|broken)[^.,;]{0,35}",
        ),
    )
    engravings = _extract_clause(
        combined,
        (r"(?:name|initials|engraved|written|labeled|labelled)[^.,;]{0,40}",),
    )
    contents = _extract_clause(
        combined,
        (r"(?:inside|contains?|with\s+neon|pocket|ear\s*tips)[^.,;]{0,40}",),
    )
    case_or_cover = _extract_clause(
        combined,
        (r"(?:[a-z]+\s+){0,2}(?:carabiner|keychain|lanyard|sleeve|case|cover)[^.,;]{0,30}",),
    )
    wallpaper = _extract_clause(
        combined,
        (r"(?:lock\s*screen|wallpaper|homescreen)[^.,;]{0,35}",),
    )

    safe_parts = [p for p in (color, brand, material, category.replace("_", " ")) if p]
    safe_summary = " ".join(safe_parts).strip() or title.strip()

    image_note = " Image provided." if image_bytes else ""
    visual_caption = (
        f"{safe_summary} item.{image_note}".strip()
        if safe_summary
        else f"Campus {category.replace('_', ' ')} item.{image_note}".strip()
    )

    return {
        "category": category,
        "title_suggestion": title.strip() or f"{color} {category}".strip().title(),
        "public_attrs": {
            "color": color,
            "brand": brand,
            "material": material,
            "size": size,
            "condition": condition or "used",
            "distinguishing_summary_safe": safe_summary,
        },
        "private_attrs": {
            "stickers": stickers,
            "scratches_or_damage": scratches,
            "engravings_or_names": engravings,
            "contents": contents,
            "case_or_cover": case_or_cover,
            "lock_screen_or_wallpaper": wallpaper,
            "other_unique_marks": "",
        },
        "visual_caption": visual_caption,
    }


def _question_for_attr(key: str, category: str) -> str:
    """Create a non-leaking verification question for a private attribute key."""
    norm_key = key.strip().lower()
    templates: dict[str, str] = {
        "stickers": "Are there any stickers or decals on the item? Describe them.",
        "sticker": "Are there any stickers or decals on the item? Describe them.",
        "case_sticker": "What logo or sticker is placed on the case or cover?",
        "scratches_or_damage": "Describe any scratches, dents, or wear marks and where they are.",
        "scratch": "Describe any scratches or damage on the item.",
        "engravings_or_names": (
            "Is there a name, initials, or engraving on the item? What does it say?"
        ),
        "engraving": "What exact name, text, or engraving appears on the item?",
        "contents": "What specific items, accessories, or parts are inside?",
        "pocket_item": "What item is inside the pocket or compartment?",
        "case_or_cover": "Describe any attached keychain, carabiner, sleeve, case, or lanyard.",
        "keychain": "What keychain, carabiner, or clip is attached to the item?",
        "lock_screen_or_wallpaper": (
            "What image or description appears on the lock screen or wallpaper?"
        ),
        "serial_suffix": "What are the last characters of the serial number or tag?",
        "ear_tip_color": "What color are the ear tips or inner accessories?",
        "cap_inside": "Describe the inside of the cap or lid.",
        "back_cover": "Is there anything notable or missing on the back cover?",
        "zipper": "Describe any unique detail or condition of the zipper.",
    }
    if norm_key in templates:
        return templates[norm_key]
    readable = norm_key.replace("_", " ")
    return f"Please describe the specific {readable} detail on your {category.replace('_', ' ')}."


_CATEGORY_FALLBACK_QUESTIONS: dict[str, list[str]] = {
    "bottle": [
        "What stickers or decals, if any, are on the bottle?",
        "Describe any dents, scratches, or markings on the bottle or cap.",
        "What color or style is the lid, strap, or inner seal?",
    ],
    "id_card": [
        "What exact name or roll number is printed on the card?",
        "What color and clip style is the attached lanyard or holder?",
        "Are there any stickers or extra cards inside the sleeve?",
    ],
    "earphones": [
        "Describe any scratches, stickers, or marks on the charging case.",
        "What color are the ear tips or inside LED/hinge area?",
        "Are both earbuds inside, or is anything missing/engraved?",
    ],
    "calculator": [
        "Is there a name, roll number, or engraving on the calculator or slide cover?",
        "What stickers or markings are on the back cover?",
        "Are there any missing screws, worn keys, or custom marks?",
    ],
    "bag": [
        "What keychain, carabiner, or tag is attached to the bag?",
        "Name one specific item inside one of the pockets.",
        "Describe any wear, broken zipper pulls, or patches on the bag.",
    ],
}

_DEFAULT_FALLBACK_QUESTIONS: list[str] = [
    "Describe any unique sticker, engraving, or custom mark on the item.",
    "Describe any scratches, dents, or wear in a specific spot.",
    "What accessory, attachment, or item inside helps prove it is yours?",
]


def _question_topic(question: str) -> str:
    """Return a coarse topic key so fallback questions do not repeat the same subject."""
    low = question.lower()
    for topic in (
        "sticker",
        "engrav",
        "scratch",
        "dent",
        "cap",
        "lid",
        "pocket",
        "keychain",
        "wallpaper",
    ):
        if topic in low:
            return topic
    return low


def mock_generate_questions(private_attrs: dict[str, Any], category: str) -> list[str]:
    """Generate exactly 3 non-leaking questions from populated private attributes."""
    questions: list[str] = []
    seen_topics: set[str] = set()
    for key, value in private_attrs.items():
        if value is not None and str(value).strip():
            q = _question_for_attr(str(key), category)
            topic = _question_topic(q)
            if q not in questions and topic not in seen_topics:
                questions.append(q)
                seen_topics.add(topic)
        if len(questions) == 3:
            return questions

    fallbacks = _CATEGORY_FALLBACK_QUESTIONS.get(category, _DEFAULT_FALLBACK_QUESTIONS)
    for q in fallbacks + _DEFAULT_FALLBACK_QUESTIONS:
        topic = _question_topic(q)
        if q not in questions and topic not in seen_topics:
            questions.append(q)
            seen_topics.add(topic)
        if len(questions) == 3:
            break
    return questions[:3]


def _score_answer_against_truth(answer: str, expected: str) -> tuple[float, str]:
    """Score one answer against an expected private-attribute string."""
    ans_clean = re.sub(r"[^a-z0-9\s]", " ", answer.lower()).strip()
    exp_clean = re.sub(r"[^a-z0-9\s]", " ", expected.lower()).strip()

    non_answers = {
        "idk",
        "dont know",
        "do not know",
        "na",
        "n a",
        "unknown",
        "none",
        "nothing",
        "no idea",
        "nil",
    }
    if not ans_clean or (ans_clean in non_answers and exp_clean not in non_answers):
        return 0.0, "No verifiable detail provided."
    if not exp_clean:
        return 0.5, "No recorded ground truth for comparison; partial credit."

    if exp_clean in ans_clean or ans_clean in exp_clean:
        return 1.0, "Answer matches recorded distinguishing detail."

    ans_tokens = {t for t in ans_clean.split() if len(t) > 1 and t not in _STOPWORDS}
    exp_tokens = {t for t in exp_clean.split() if len(t) > 1 and t not in _STOPWORDS}
    if not exp_tokens:
        exp_tokens = set(exp_clean.split())
    if not ans_tokens:
        ans_tokens = set(ans_clean.split())

    overlap = ans_tokens & exp_tokens
    recall = len(overlap) / max(1, len(exp_tokens))
    seq_ratio = difflib.SequenceMatcher(None, ans_clean, exp_clean).ratio()
    score = round(min(1.0, max(recall, seq_ratio * 0.9)), 3)

    if score >= 0.70:
        reason = "Answer closely matches the recorded private detail."
    elif score >= 0.35:
        reason = "Answer partially matches the recorded private detail."
    else:
        reason = "Answer does not match the recorded private detail."
    return score, reason


def _infer_attr_key_for_question(
    question: str,
    populated_items: list[tuple[str, str]],
    used_keys: set[str],
    index: int,
) -> tuple[str, str] | None:
    """Match a verification question to the most relevant unused private attribute."""
    q_lower = question.lower()
    key_hints: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
        (("sticker", "decal", "logo"), ("stickers", "sticker", "case_sticker")),
        (("scratch", "dent", "wear", "damage", "crack"), ("scratches_or_damage", "scratch")),
        (("name", "initial", "engrav", "roll"), ("engravings_or_names", "engraving")),
        (("serial", "last characters", "tag"), ("serial_suffix", "other_unique_marks")),
        (("ear tip", "eartip", "inner accessories"), ("ear_tip_color", "contents")),
        (
            ("pocket", "compartment", "inside", "accessories", "parts"),
            ("contents", "pocket_item", "cap_inside"),
        ),
        (("back cover", "missing"), ("back_cover", "case_or_cover")),
        (("zipper",), ("zipper", "case_or_cover")),
        (
            ("keychain", "carabiner", "clip", "lanyard", "sleeve", "case", "cover"),
            ("case_or_cover", "keychain"),
        ),
        (("lock screen", "wallpaper", "homescreen"), ("lock_screen_or_wallpaper",)),
    ]
    by_key = {k.lower(): (k, v) for k, v in populated_items}
    for words, candidate_keys in key_hints:
        if any(w in q_lower for w in words):
            for ck in candidate_keys:
                if ck in by_key and by_key[ck][0] not in used_keys:
                    return by_key[ck]

    for key, val in populated_items:
        readable = key.replace("_", " ").lower()
        if readable in q_lower and key not in used_keys:
            return key, val

    if index < len(populated_items) and populated_items[index][0] not in used_keys:
        return populated_items[index]

    for key, val in populated_items:
        if key not in used_keys:
            return key, val
    return None


def mock_grade_answers(
    questions: list[str],
    answers: list[str],
    private_attrs: dict[str, Any],
) -> dict[str, Any]:
    """Deterministically grade 3 verification answers against private_attrs."""
    populated_items = [
        (str(k), str(v).strip())
        for k, v in private_attrs.items()
        if v is not None and str(v).strip()
    ]
    used_keys: set[str] = set()
    per_question: list[dict[str, Any]] = []

    for idx, answer in enumerate(answers):
        if not populated_items:
            ans_clean = re.sub(r"[^a-z0-9\s]", " ", answer.lower()).strip()
            non_answers = {
                "idk",
                "dont know",
                "do not know",
                "na",
                "n a",
                "unknown",
                "none",
                "nothing",
                "no idea",
                "nil",
            }
            score = 0.75 if (len(ans_clean) >= 4 and ans_clean not in non_answers) else 0.0
            reason = (
                "Descriptive answer provided with no conflicting attributes."
                if score > 0
                else "No verifiable detail provided."
            )
        else:
            target = _infer_attr_key_for_question(
                questions[idx] if idx < len(questions) else "",
                populated_items,
                used_keys,
                idx,
            )
            if target is not None:
                matched_key, expected_val = target
                used_keys.add(matched_key)
                score, reason = _score_answer_against_truth(answer, expected_val)
            else:
                best_score, best_reason = 0.0, "Answer does not match recorded details."
                for _k, candidate in populated_items:
                    s, r = _score_answer_against_truth(answer, candidate)
                    if s > best_score:
                        best_score, best_reason = s, r
                score, reason = best_score, best_reason

        per_question.append({"score": round(float(score), 3), "reason": reason})

    total = round(sum(item["score"] for item in per_question) / max(1, len(per_question)), 3)
    if total >= settings.VERIFY_THRESHOLD:
        reasoning = (
            f"Verification passed with mean score {total:.2f} across {len(per_question)} checks."
        )
    else:
        reasoning = (
            f"Verification failed with mean score {total:.2f}; "
            "key distinguishing details did not match."
        )

    return {
        "per_question": per_question,
        "total": total,
        "reasoning": reasoning,
    }


def mock_explain_match(
    lost_summary: str,
    found_summary: str,
    scores: dict[str, float],
) -> str:
    """Build a concise 1-sentence explanation citing the strongest scoring factors."""
    factor_labels = [
        ("visual similarity", float(scores.get("image_score", 0.0))),
        ("description match", float(scores.get("text_score", 0.0))),
        ("campus proximity", float(scores.get("location_score", 0.0))),
        ("time proximity", float(scores.get("time_score", 0.0))),
    ]
    top_factors = sorted(factor_labels, key=lambda pair: pair[1], reverse=True)[:2]
    total = float(scores.get("total_score", 0.0))
    return (
        f"Potential match ({total:.0%}) between '{lost_summary}' and '{found_summary}' "
        f"driven by strong {top_factors[0][0]} ({top_factors[0][1]:.0%}) and "
        f"{top_factors[1][0]} ({top_factors[1][1]:.0%})."
    )
