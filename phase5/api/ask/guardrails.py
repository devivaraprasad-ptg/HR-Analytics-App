"""Ask AI allow-list guardrails for executive metrics.

Keeps metric-only gating while tolerating typos, alternate wording,
grammar noise, and synonyms. Hard-refuses PII / individual pay / raw punches;
soft misses get a friendly redirect plus suggestions.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

from phase5.api.metrics.service import load_catalog, tier2_available

REFUSE_PATTERNS = [
    re.compile(r"\b(salary|pay|compensation)\b.*\b(of|for)\b.*\b(employee|person|named)\b", re.I),
    re.compile(r"\b(john|jane|ssn|social security|home address|email|phone)\b", re.I),
    re.compile(r"\b(raw\s+)?(time\s*punch|punch(es)?|clock[- ]?in)\b", re.I),
    re.compile(r"\b(payroll\s+transaction|transaction\s+line)s?\b", re.I),
    re.compile(
        r"\b(list|show|dump|export)\b.+\b(all\s+)?(employees?|people|workers|staff)\b"
        r".*\b(detail|details|names?|pii|contact)\b",
        re.I,
    ),
    re.compile(r"\blist the details of employees\b", re.I),
    re.compile(
        r"\b(pull|show|list|give|share|tell)\b.+\b(employee\s+)?names?\b",
        re.I,
    ),
    re.compile(r"\b(their|employee|staff|people'?s?)\s+names?\b", re.I),
]

# Whole-message greetings / chitchat — short-circuit before GraphRAG.
# Allow light elongations (hii, heyy, helloo) so typos don't hit GraphRAG.
_GREETING_PATTERNS = [
    re.compile(
        r"^\s*(hii*|hello+|heyy*|hiya|howdy|good\s+(morning|afternoon|evening)|greetings)"
        r"(\s+there)?[\s!.?]*$",
        re.I,
    ),
    # Meta-greetings after a failed/ignored hello (e.g. "I said hi").
    re.compile(
        r"^\s*(i\s+said\s+|just\s+(saying\s+)?)?(hii*|hello+|heyy*)"
        r"(\s+there)?[\s!.?]*$",
        re.I,
    ),
    re.compile(r"^\s*(thanks|thank\s+you|thx|ty)[\s!.?]*$", re.I),
    re.compile(
        r"^\s*(what\s+can\s+you\s+do|help|how\s+does\s+this\s+work|"
        r"what\s+can\s+i\s+ask)[\s!.?]*$",
        re.I,
    ),
]

ALLOWED_TOPIC_PATTERNS = [
    re.compile(
        r"\b(head\s*counts?|workforce|active\s+employees?|job\s*famil\w*|ftes?)\b",
        re.I,
    ),
    re.compile(r"\b(vacan\w*|open\s+positions?|open\s+roles?|openings?)\b", re.I),
    re.compile(
        r"\b(span\s+of\s+control|direct\s+reports?|managers?|overloaded|reporting)\b",
        re.I,
    ),
    re.compile(
        r"\b(grades?|salary|salaries|compensation|pay\s+by\s+grade|base\s+pay|"
        r"pay\s+levels?|pay\s+bands?|salary\s+bands?|salary\s+grades?)\b",
        re.I,
    ),
    re.compile(
        r"\b(pay\s*periods?|payroll|pay\s*groups?|gross\s+pay|net\s+pay)\b",
        re.I,
    ),
    re.compile(
        r"\b(over\s*time|\bot\b|timecards?|exceptions?|hours\s+worked|time\s+attendance)\b",
        re.I,
    ),
    re.compile(r"\b(fmla|leave|absence|absences|time\s+off)\b", re.I),
    re.compile(
        r"\b(divisions?|legal\s+entities|legal\s+entity|departments?|depts?|"
        r"organizations?|org\s+structure|hierarchy)\b",
        re.I,
    ),
    re.compile(
        r"\b(rehire|rehired|resign\w*|terminated|termination|hire|hires|joined|"
        r"attrition|turnover)\b",
        re.I,
    ),
    re.compile(
        r"\b(benefits?|medical\s+enrollment|skills?|performance\s+ratings?)\b",
        re.I,
    ),
    re.compile(
        r"\b(employees?|staffing|labor\s+cost|capacity|compliance|people|workforce)\b",
        re.I,
    ),
]

# Strong HR tokens used for semantic allow after synonym expansion (not weak words
# like "total" / "list" / "show" alone — those must still pair with a domain concept).
_STRONG_DOMAIN_TOKENS = frozenset(
    {
        "headcount",
        "workforce",
        "employee",
        "employees",
        "staffing",
        "department",
        "departments",
        "dept",
        "depts",
        "division",
        "divisions",
        "grade",
        "grades",
        "salary",
        "salaries",
        "compensation",
        "payroll",
        "overtime",
        "vacancy",
        "vacancies",
        "leave",
        "absence",
        "absences",
        "manager",
        "managers",
        "organization",
        "organizations",
        "hierarchy",
        "rehire",
        "rehired",
        "termination",
        "terminated",
        "attrition",
        "turnover",
        "benefit",
        "benefits",
        "performance",
        "timecard",
        "timecards",
        "jobfamily",
        "fte",
        "ftes",
        "span",
        "payband",
        "paybands",
        "paylevel",
        "paylevels",
    }
)

# Longer phrases first.
_SYNONYM_PHRASES: list[tuple[str, str]] = [
    ("head count", "headcount"),
    ("number of employees", "headcount"),
    ("employee count", "headcount"),
    ("how many people work", "active headcount"),
    ("how many people are employed", "active headcount"),
    ("over time", "overtime"),
    ("extra hours", "overtime"),
    ("open roles", "vacancies"),
    ("open role", "vacancy"),
    ("open positions", "vacancies"),
    ("open position", "vacancy"),
    ("open vacant positions", "vacancies"),
    ("vacant positions", "vacancies"),
    ("vacant roles", "vacancies"),
    ("time card", "timecard"),
    ("time cards", "timecards"),
    ("time attendance", "time attendance"),
    ("pay band", "grade"),
    ("pay bands", "grades"),
    ("salary grade", "grade"),
    ("salary grades", "grades"),
    ("pay grade", "grade"),
    ("pay grades", "grades"),
    ("pay level", "grade"),
    ("pay levels", "grades"),
    ("salary band", "grade"),
    ("salary bands", "grades"),
    ("salary level", "grade"),
    ("salary levels", "grades"),
    ("grade levels", "grades"),
    ("grade level", "grade"),
    ("explain grades", "grades headcount compensation"),
    ("explain about grades", "grades headcount compensation"),
    ("about grades", "grades compensation"),
    ("what are grades", "grades compensation salary"),
    ("how many departments", "department headcount"),
    ("how many department", "department headcount"),
    ("total departments", "department count"),
    ("which division", "division department"),
    ("what division", "division department"),
    ("under which division", "division department"),
    ("span control", "span of control"),
    ("span threshold", "span of control"),
    ("direct reportees", "direct reports"),
    ("direct reportee", "direct reports"),
    ("team size", "direct reports"),
    ("came back after", "rehired after"),
    ("joined again after", "rehired after"),
    ("returned after", "rehired after"),
    ("employees got rehired", "people were rehired after termination"),
    ("employees were rehired", "people were rehired after termination"),
    ("got rehired", "rehired after termination"),
    ("were rehired", "rehired after termination"),
    ("was rehired", "rehired after termination"),

    ("got terminated", "terminated"),
    ("were terminated", "terminated"),
    ("was terminated", "terminated"),
    ("people who left", "terminations"),
    ("employees who left", "terminations"),
    ("new hire", "hire"),
    ("new hires", "hires"),
    ("recent hires", "hires"),
    ("legal entities", "legal entity"),
    ("job familys", "job families"),
    ("job famillies", "job families"),
    ("job famiilies", "job families"),
    ("base salery", "base salary"),
    ("avg salary", "average salary"),
    ("average salery", "average salary"),
    ("gross payroll", "gross pay"),
    ("company payroll", "gross pay"),
    ("total payroll", "gross pay"),
]

_SYNONYM_TOKENS: dict[str, str] = {
    "ot": "overtime",
    "overime": "overtime",
    "overtim": "overtime",
    "ovetime": "overtime",
    "overtyme": "overtime",
    "fte": "headcount",
    "ftes": "headcount",
    "staff": "headcount",
    "headcounts": "headcount",
    "headcout": "headcount",
    "headcont": "headcount",
    "vacancys": "vacancies",
    "vacanices": "vacancies",
    "vacancyes": "vacancies",
    "vacacies": "vacancies",
    "vacencies": "vacancies",
    "vancancies": "vacancies",
    "opening": "vacancy",
    "openings": "vacancies",
    "boss": "manager",
    "bosses": "managers",
    "manger": "manager",
    "mangers": "managers",
    "maneger": "manager",
    "manegers": "managers",
    "dept": "department",
    "depts": "departments",
    "departement": "department",
    "departements": "departments",
    "departmint": "department",
    "employes": "employees",
    "employe": "employee",
    "emplyees": "employees",
    "emplyee": "employee",
    "org": "organization",
    "organisaton": "organization",
    "organisation": "organization",
    "salery": "salary",
    "salaries": "salary",
    "compensaton": "compensation",
    "compensasion": "compensation",
    "payrol": "payroll",
    "payrole": "payroll",
    "exeption": "exception",
    "exptions": "exceptions",
    "exceptions": "exceptions",
    "timecards": "timecards",
    "timcard": "timecard",
    "absense": "absence",
    "absance": "absence",
    "rehired": "rehired",
    "rehire": "rehire",
    "resigning": "resigning",
    "resigned": "resigned",
    "terminaton": "termination",
    "terminaion": "termination",
    "divison": "division",
    "divisons": "divisions",
    "enginering": "engineering",
    "engeneering": "engineering",
    "employes": "employees",
    "employe": "employee",
    "peole": "people",
    "poeple": "people",
    "ppl": "people",
    "wih": "with",
    "whit": "with",
    "teh": "the",
    "thier": "their",
    "becuase": "because",
    "becasue": "because",
    "seperate": "separate",
    "recieve": "receive",
    "occured": "occurred",
}

# Domain vocabulary for fuzzy token repair (beyond catalog aliases).
_DOMAIN_VOCAB = frozenset(
    {
        "headcount",
        "vacancy",
        "vacancies",
        "overtime",
        "department",
        "departments",
        "manager",
        "managers",
        "payroll",
        "salary",
        "compensation",
        "grade",
        "grades",
        "timecard",
        "exceptions",
        "exception",
        "leave",
        "fmla",
        "absence",
        "division",
        "divisions",
        "organization",
        "engineering",
        "employees",
        "employee",
        "rehire",
        "rehired",
        "termination",
        "terminated",
        "resigning",
        "resigned",
        "span",
        "reports",
        "paygroup",
        "period",
        "gross",
        "net",
        "benefit",
        "performance",
        "skills",
        "family",
        "families",
        "active",
        "workforce",
        "people",
        "joined",
        "hire",
        "hires",
    }
)

_CONTRACTIONS = [
    (r"\bwhat's\b", "what is"),
    (r"\bwho's\b", "who is"),
    (r"\bhow's\b", "how is"),
    (r"\bwhere's\b", "where is"),
    (r"\bcan't\b", "cannot"),
    (r"\bwon't\b", "will not"),
    (r"\bdon't\b", "do not"),
    (r"\bdoesn't\b", "does not"),
    (r"\bdidn't\b", "did not"),
    (r"\bisn't\b", "is not"),
    (r"\baren't\b", "are not"),
    (r"\bwasn't\b", "was not"),
    (r"\bweren't\b", "were not"),
    (r"\bi'm\b", "i am"),
    (r"\byou're\b", "you are"),
    (r"\bthey're\b", "they are"),
    (r"\bwe're\b", "we are"),
    (r"\bit's\b", "it is"),
]

TOKEN_OVERLAP_THRESHOLD = 0.52
FUZZY_PHRASE_THRESHOLD = 0.70
FUZZY_TOKEN_THRESHOLD = 0.78
FUZZY_ALLOW_THRESHOLD = 0.70
_FUZZY_MATCH_KINDS = frozenset({"fuzzy_alias", "fuzzy_partial", "fuzzy_overlap"})
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "is",
        "are",
        "was",
        "were",
        "what",
        "which",
        "who",
        "how",
        "many",
        "much",
        "of",
        "in",
        "on",
        "for",
        "to",
        "and",
        "or",
        "by",
        "with",
        "from",
        "do",
        "does",
        "did",
        "we",
        "you",
        "me",
        "i",
        "our",
        "my",
        "your",
        "show",
        "list",
        "tell",
        "give",
        "about",
        "there",
        "their",
        "this",
        "that",
        "these",
        "those",
        "have",
        "has",
        "been",
        "please",
        "can",
        "could",
        "would",
        "should",
        "just",
        "also",
        "any",
        "some",
        "into",
        "under",
        "at",
        "all",
        "total",
        "vs",
        "versus",
    }
)

_HARD_REFUSE_MESSAGE = (
    "I don't share **personal names** or individual contact details. "
    "I can still answer with employment IDs, titles, departments, and group metrics.\n\n"
    "Try rephrasing without asking for names — for example managers with the largest "
    "span of control, or overtime by department."
)

_EMPTY_MESSAGE = (
    "Ask me about an executive workforce metric — for example headcount, vacancies, "
    "overtime, pay by grade, or leave."
)


def _suggestion_list(limit: int = 5) -> list[str]:
    catalog = load_catalog()
    suggestions = [str(q).strip() for q in catalog.get("suggested_questions", []) if q]
    return suggestions[:limit]


def _friendly_greeting(suggestions: list[str]) -> str:
    return (
        "Hi — I can help with **executive workforce metrics**: headcount, vacancies, "
        "org span, pay by grade, payroll, overtime, leave, and similar questions "
        "(I won't share personal employee names). Ask a workforce analytics question to get started."
    )


def _friendly_out_of_scope(suggestions: list[str]) -> str:
    return (
        "I'm focused on **HR / workforce analytics** — headcount, vacancies, "
        "org structure, pay by grade, payroll, overtime, leave, and similar metrics.\n\n"
        "That question isn't in scope. Please ask something related to HR analytics."
    )


def is_greeting(question: str) -> bool:
    """True for short greetings, thanks, or help-style chitchat."""
    text = (question or "").strip()
    if not text or len(text) > 80:
        return False
    return any(pattern.search(text) for pattern in _GREETING_PATTERNS)


def scrub_question(text: str) -> str:
    """Light grammar / punctuation cleanup before synonym expansion."""
    q = (text or "").strip().lower()
    if not q:
        return q
    q = q.replace("?", " ").replace("!", " ").replace(",", " ")
    q = re.sub(r"[“”\"'`]+", "", q)
    for pattern, repl in _CONTRACTIONS:
        q = re.sub(pattern, repl, q)
    q = re.sub(r"\s+", " ", q).strip()
    return q


def expand_synonyms(text: str) -> str:
    """Normalize common alternate wording / multi-word synonyms."""
    q = scrub_question(text)
    if not q:
        return q
    for src, dst in _SYNONYM_PHRASES:
        q = re.sub(rf"\b{re.escape(src)}\b", dst, q)
    if "direct reports" not in q:
        q = re.sub(r"\breports\b", "direct reports", q)
        q = re.sub(r"\breportees?\b", "direct reports", q)
    tokens = re.findall(r"[a-z0-9]+", q)
    rebuilt = [_SYNONYM_TOKENS.get(token, token) for token in tokens]
    return " ".join(rebuilt)


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def _token_set(text: str) -> set[str]:
    return set(_tokens(text))


def _fuzzy_ratio(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _fuzzify_tokens(question_tokens: list[str], vocabulary: set[str]) -> list[str]:
    """Map misspelled question tokens onto closest catalog / domain vocabulary."""
    vocab_list = sorted({v for v in vocabulary | set(_DOMAIN_VOCAB) if len(v) >= 3})
    resolved: list[str] = []
    for token in question_tokens:
        if token in vocabulary or token in _DOMAIN_VOCAB or token in _SYNONYM_TOKENS:
            resolved.append(_SYNONYM_TOKENS.get(token, token))
            continue
        if len(token) < 4:
            resolved.append(token)
            continue
        best_word = token
        best = 0.0
        for word in vocab_list:
            if abs(len(word) - len(token)) > max(2, len(token) // 2):
                continue
            score = _fuzzy_ratio(token, word)
            if score > best:
                best = score
                best_word = word
        resolved.append(best_word if best >= FUZZY_TOKEN_THRESHOLD else token)
    return resolved


def normalize_phrasing(text: str) -> str:
    """Local spelling / grammar / synonym normalize (no Bedrock)."""
    expanded = expand_synonyms(text)
    tokens = _tokens(expanded)
    if not tokens:
        return expanded
    vocabulary = set(_DOMAIN_VOCAB)
    for phrase, _ in _alias_entries(include_tier2=False):
        vocabulary |= _token_set(phrase)
    fuzzed = _fuzzify_tokens(tokens, vocabulary)
    return " ".join(fuzzed)


def _token_overlap_score(phrase: str, question_tokens: set[str]) -> float:
    p_all = _token_set(phrase)
    if len(p_all) < 3:
        return 0.0
    p_content = {t for t in p_all if t not in _STOPWORDS}
    if not p_content:
        return 0.0
    if not p_content.issubset(question_tokens):
        matched = p_content & question_tokens
        if len(matched) / len(p_content) < 0.75:
            return 0.0
    return len(p_all & question_tokens) / len(p_all)


def _alias_entries(include_tier2: bool) -> list[tuple[str, str | None]]:
    catalog = load_catalog()
    entries: list[tuple[str, str | None]] = []
    for kpi in catalog.get("overview_kpis", []):
        metric_id = kpi.get("id") or kpi.get("cypher_key")
        label = (kpi.get("label") or "").strip()
        if label:
            entries.append((label.lower(), metric_id))
        for alias in kpi.get("aliases", []) or []:
            if alias:
                entries.append((str(alias).lower().strip(), metric_id))
    for phrase in catalog.get("suggested_questions", []) or []:
        if phrase:
            entries.append((str(phrase).lower().strip(), None))
    for phrase in catalog.get("glossary_aliases", []) or []:
        if phrase:
            entries.append((str(phrase).lower().strip(), None))
    if include_tier2:
        for phrase in catalog.get("tier2_questions", []) or []:
            if phrase:
                entries.append((str(phrase).lower().strip(), None))
    seen: set[str] = set()
    unique: list[tuple[str, str | None]] = []
    for phrase, metric_id in entries:
        if phrase in seen:
            continue
        seen.add(phrase)
        unique.append((phrase, metric_id))
    return unique


def _score_catalog_match(
    question: str,
    entries: list[tuple[str, str | None]],
) -> dict[str, Any] | None:
    expanded = expand_synonyms(question)
    normalized = normalize_phrasing(question)
    q_raw = scrub_question(question)
    q_tokens = _tokens(normalized)
    q_set = set(q_tokens)

    vocabulary: set[str] = set(_DOMAIN_VOCAB)
    for phrase, _ in entries:
        vocabulary |= _token_set(phrase)

    fuzzed_list = _fuzzify_tokens(q_tokens, vocabulary)
    fuzzed = set(fuzzed_list)
    compare_text = " ".join(fuzzed_list) if fuzzed_list else normalized

    best: dict[str, Any] | None = None

    def _consider(score: float, match: str, metric_id: str | None, phrase: str) -> None:
        nonlocal best
        if match in _FUZZY_MATCH_KINDS and not _fuzzy_match_is_grounded(question, phrase):
            return
        if best is None or score > float(best["score"]):
            best = {
                "score": score,
                "match": match,
                "resolved_metric": metric_id,
                "matched_phrase": phrase,
            }

    for phrase, metric_id in entries:
        if not phrase:
            continue
        if phrase in q_raw or phrase in expanded or phrase in compare_text or phrase in normalized:
            _consider(1.0, "catalog", metric_id, phrase)
            continue

        p_tokens = _token_set(phrase)
        if len(p_tokens) >= 3:
            overlap = _token_overlap_score(phrase, q_set)
            if overlap >= TOKEN_OVERLAP_THRESHOLD:
                _consider(overlap, "catalog_overlap", metric_id, phrase)
            fuzz_overlap = _token_overlap_score(phrase, fuzzed)
            if fuzz_overlap >= TOKEN_OVERLAP_THRESHOLD:
                _consider(fuzz_overlap, "fuzzy_overlap", metric_id, phrase)

        for candidate in (normalized, expanded, compare_text, q_raw):
            ratio = _fuzzy_ratio(candidate, phrase)
            if len(phrase) >= 8 and ratio >= FUZZY_PHRASE_THRESHOLD:
                _consider(ratio, "fuzzy_alias", metric_id, phrase)
            if len(phrase) >= 6 and len(candidate) >= len(phrase):
                partial = SequenceMatcher(None, phrase, candidate).find_longest_match(
                    0, len(phrase), 0, len(candidate)
                )
                if partial.size >= max(4, int(len(phrase) * 0.65)):
                    partial_score = partial.size / max(len(phrase), 1)
                    if partial_score >= FUZZY_PHRASE_THRESHOLD:
                        _consider(partial_score, "fuzzy_partial", metric_id, phrase)

    if best and float(best["score"]) >= FUZZY_ALLOW_THRESHOLD:
        return best
    if best and best["match"] in {"catalog", "catalog_overlap"} and float(best["score"]) >= TOKEN_OVERLAP_THRESHOLD:
        return best
    return None


def _content_tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", (text or "").lower())
        if token not in _STOPWORDS and len(token) > 2
    }


def _fuzzy_match_is_grounded(question: str, matched_phrase: str) -> bool:
    """Reject fuzzy catalog hits that only share boilerplate (e.g. weather ≈ leave period)."""
    q_tokens = _content_tokens(question)
    if not q_tokens:
        return False
    if q_tokens & _STRONG_DOMAIN_TOKENS:
        return True
    phrase_tokens = _content_tokens(matched_phrase)
    if not phrase_tokens:
        return False
    overlap = len(q_tokens & phrase_tokens) / max(len(q_tokens), 1)
    return overlap >= 0.5


def _matches_allowed_topic(question: str) -> bool:
    """Allow HR-analytics questions via topic regex OR strong domain tokens after synonym expand.

    Synonym expansion maps near-meanings (pay levels → grades, depts → departments)
    before matching. We do NOT reopen the old permissive "open" allow path.
    """
    expanded = expand_synonyms(question)
    normalized = normalize_phrasing(question)
    variants = (question, expanded, normalized)
    if any(
        pattern.search(variant)
        for variant in variants
        for pattern in ALLOWED_TOPIC_PATTERNS
    ):
        return True

    # Semantic fallback: after expansion, require at least one strong HR domain token.
    for variant in variants:
        tokens = set(re.findall(r"[a-z0-9]+", (variant or "").lower()))
        # Collapse spaced compounds already expanded (job family → job, family).
        if "job" in tokens and "family" in tokens:
            tokens.add("jobfamily")
        if "pay" in tokens and ("level" in tokens or "levels" in tokens or "band" in tokens or "bands" in tokens):
            tokens.add("paylevels")
        if tokens & _STRONG_DOMAIN_TOKENS:
            return True
    return False


def evaluate_question(question: str) -> dict[str, Any]:
    text = (question or "").strip()
    suggestions = _suggestion_list()

    if not text:
        return {
            "allowed": False,
            "reason": _EMPTY_MESSAGE,
            "match": "empty",
            "score": 0.0,
            "suggestions": suggestions,
            "refuse_kind": "empty",
        }

    if is_greeting(text):
        return {
            "allowed": False,
            "reason": _friendly_greeting(suggestions),
            "match": "greeting",
            "score": 0.0,
            "suggestions": suggestions,
            "refuse_kind": "greeting",
        }

    for pattern in REFUSE_PATTERNS:
        if pattern.search(text):
            return {
                "allowed": False,
                "reason": _HARD_REFUSE_MESSAGE,
                "match": "hard_refuse",
                "score": 0.0,
                "suggestions": suggestions[:3],
                "refuse_kind": "pii",
            }

    include_tier2 = False
    try:
        include_tier2 = tier2_available()
    except Exception:  # noqa: BLE001
        include_tier2 = False

    entries = _alias_entries(include_tier2=include_tier2)
    scored = _score_catalog_match(text, entries)
    expanded = expand_synonyms(text)
    normalized = normalize_phrasing(text)
    if scored:
        return {
            "allowed": True,
            "reason": "",
            "match": scored["match"],
            "score": round(float(scored["score"]), 3),
            "resolved_metric": scored.get("resolved_metric"),
            "matched_phrase": scored.get("matched_phrase"),
            "suggestions": suggestions,
            "expanded_question": expanded,
            "normalized_question": normalized,
        }

    if _matches_allowed_topic(text):
        return {
            "allowed": True,
            "reason": "",
            "match": "topic",
            "score": 0.6,
            "suggestions": suggestions,
            "expanded_question": expanded,
            "normalized_question": normalized,
        }

    # No catalog / topic signal → soft refuse. Do not send unrelated text to GraphRAG
    # (avoids invented Cypher for greetings typos, chitchat, or off-topic asks).
    return {
        "allowed": False,
        "reason": _friendly_out_of_scope(suggestions),
        "match": "out_of_scope",
        "score": float(scored["score"]) if scored else 0.0,
        "suggestions": suggestions,
        "refuse_kind": "soft",
    }
