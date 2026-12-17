"""Content sanitization for Prep and universal-core prose/code pipelines.

EA-B5:  Sanitize content rendered inside markdown code fences to prevent
        prompt injection via triple-backtick breakout.
EA-B10: Strip invisible and control Unicode characters that can carry hidden
        instructions (Trojan Source bidi overrides, zero-width characters,
        C0/C1 controls, line/paragraph separators, and Plane 14 tags).

Portions adapted under the MIT License from:
- claude-obsidian (Copyright (c) 2026 AgriciDaniel / AI Marketing Hub):
  Unicode general-category filtering, context-envelope tag escaping, and
  NFKC-normalized URL credential detection.
- hindsight (Copyright (c) 2025 Vectorize AI, Inc.):
  ASCII-token-bounded secret pattern catalog, Luhn card verification, and
  length-aware secret fingerprinting.
"""

from __future__ import annotations

import fnmatch as _fnmatch
import logging
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from urllib.parse import SplitResult, parse_qsl, urlsplit, urlunsplit

logger = logging.getLogger(__name__)

# ── EA-B5: Code fence & context-envelope sanitization ─────────

_TRIPLE_BACKTICK_RE = re.compile(r"(`{3,})")

DEFAULT_ENVELOPE_TAGS: tuple[str, ...] = (
    "untrusted-context",
    "source-context",
    "prep-context",
    "epis-context",
    "claude-obsidian-context",
)


def sanitize_code_fence_content(content: str) -> str:
    """Escapes runs of 3+ backticks to prevent markdown code fence breakout.

    Replaces runs of 3+ backticks with two backticks followed by U+2018
    (LEFT SINGLE QUOTATION MARK) for the remaining characters, preserving
    visual appearance while preventing markdown fence termination.
    """
    if "```" not in content:
        return content
    return _TRIPLE_BACKTICK_RE.sub(_escape_backtick_run, content)


def _escape_backtick_run(match: re.Match[str]) -> str:
    run = match.group(1)
    return "``" + "\u2018" * (len(run) - 2)


def escape_context_envelope_tags(
    content: str,
    tag_names: Sequence[str] = DEFAULT_ENVELOPE_TAGS,
) -> str:
    """Escapes XML-style untrusted-context envelope tags inside corpus text.

    Prevents untrusted repository or document text from spoofing or closing an
    outer XML prompt envelope early (with or without nonce suffixes).
    """
    if "<" not in content or not tag_names:
        return content
    alternation = "|".join(re.escape(tag) for tag in tag_names if tag)
    if not alternation:
        return content
    pattern = re.compile(rf"<(/?)\s*({alternation})", flags=re.IGNORECASE)
    return pattern.sub(r"&lt;\1\2", content)


# ── EA-B10: Invisible, bidi & control Unicode stripping ───────

# Retained for backward-compatibility callers inspecting the legacy constant.
_INVISIBLE_CHARS = (
    "\u200b"  # Zero-width space
    "\u200c"  # Zero-width non-joiner
    "\u200d"  # Zero-width joiner
    "\u200e"  # Left-to-right mark
    "\u200f"  # Right-to-left mark
    "\u202a"  # Left-to-right embedding (Trojan Source)
    "\u202b"  # Right-to-left embedding (Trojan Source)
    "\u202c"  # Pop directional formatting (Trojan Source)
    "\u202d"  # Left-to-right override (Trojan Source)
    "\u202e"  # Right-to-left override (Trojan Source)
    "\u2028"  # Line separator (Zl)
    "\u2029"  # Paragraph separator (Zp)
    "\u2060"  # Word joiner
    "\u2061"  # Function application
    "\u2062"  # Invisible times
    "\u2063"  # Invisible separator
    "\u2064"  # Invisible plus
    "\u2066"  # Left-to-right isolate
    "\u2067"  # Right-to-left isolate
    "\u2068"  # First strong isolate
    "\u2069"  # Pop directional isolate
    "\u206a"  # Inhibit symmetric swapping
    "\u206b"  # Activate symmetric swapping
    "\u206c"  # Inhibit Arabic form shaping
    "\u206d"  # Activate Arabic form shaping
    "\u206e"  # National digit shapes
    "\u206f"  # Nominal digit shapes
    "\ufeff"  # Zero-width no-break space (BOM)
    "\ufff9"  # Interlinear annotation anchor
    "\ufffa"  # Interlinear annotation separator
    "\ufffb"  # Interlinear annotation terminator
)

_DISALLOWED_CATEGORIES = frozenset({"Cc", "Cs", "Zl", "Zp"})
_JOINER_CHARS = frozenset({"\u200c", "\u200d"})


def _is_safe_unicode_char(ch: str, *, preserve_joiners: bool = False) -> bool:
    """Returns whether ``ch`` is safe to keep in sanitized text.

    Printable ASCII and standard whitespace (``\\n``, ``\\r``, ``\\t``) take a
    fast path. Rejects Unicode control/surrogate/line-separator categories
    (``Cc``, ``Cs``, ``Zl``, ``Zp``), format characters (``Cf``, including
    Trojan Source bidi overrides ``U+202A``..``U+202E``), and Plane 14 tags
    (``U+E0000``..``U+E007F``). When ``preserve_joiners`` is True (for prose
    corpora), ``U+200C`` (ZWNJ) and ``U+200D`` (ZWJ) are retained.
    """
    cp = ord(ch)
    if 0x20 <= cp <= 0x7E or ch in "\n\r\t":
        return True
    if 0xE0000 <= cp <= 0xE007F:
        return False
    category = unicodedata.category(ch)
    if category in _DISALLOWED_CATEGORIES:
        return False
    if category == "Cf":
        if preserve_joiners and ch in _JOINER_CHARS:
            return True
        return False
    return True


def strip_invisible_unicode(text: str, *, preserve_joiners: bool = False) -> str:
    """Removes invisible, bidi-override, and disallowed control Unicode characters.

    Strips Trojan Source bidirectional overrides (``U+202A``..``U+202E``),
    directional isolates, zero-width characters, C0/C1 controls (preserving
    ``\\n``, ``\\r``, ``\\t``), ``Zl``/``Zp`` separators (``U+2028``,
    ``U+2029``), and Plane 14 tag characters (``U+E0000``..``U+E007F``).

    Set ``preserve_joiners=True`` for natural-language prose corpora so
    ``U+200C`` (ZWNJ) and ``U+200D`` (ZWJ) remain intact in non-Latin scripts
    and ZWJ sequences. Defaults to ``False`` for strict source-code hygiene.
    """
    if not text:
        return text
    if text.isascii():
        # Fast scan for ASCII control characters excluding \t, \n, \r.
        if all(0x20 <= ord(c) <= 0x7E or c in "\n\r\t" for c in text):
            return text
    if all(_is_safe_unicode_char(c, preserve_joiners=preserve_joiners) for c in text):
        return text
    return "".join(
        c for c in text if _is_safe_unicode_char(c, preserve_joiners=preserve_joiners)
    )


def detect_invisible_unicode(text: str, *, preserve_joiners: bool = False) -> bool:
    """Returns whether ``text`` contains invisible, bidi, or disallowed control Unicode."""
    if not text:
        return False
    return any(
        not _is_safe_unicode_char(c, preserve_joiners=preserve_joiners) for c in text
    )


# ── Look-alike letters (Finding F: EchoLeak-style homoglyph attacks) ──

# Phrases that address the model instead of describing the content.
_INSTRUCTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(prior|previous|above)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(a|an|in)\b", re.IGNORECASE),
    re.compile(r"new\s+instructions?\s*:", re.IGNORECASE),
    re.compile(r"system\s*:\s*you\s+are", re.IGNORECASE),
]

# The Latin letters of the full-width forms and of the mathematical alphabets.
_STYLED_LETTER = "\uff21-\uff3a\uff41-\uff5a\U0001d400-\U0001d6a5"

# Three words in a row in such letters. Fewer are ordinary: full-width abbreviations in
# Japanese text, and single letters in formulas and column headings.
_STYLED_SENTENCE_RE = re.compile(rf"[{_STYLED_LETTER}]{{2,}}(?:\s+[{_STYLED_LETTER}]{{2,}}){{2}}")


def normalize_nfkc(text: str) -> str:
    """Applies Unicode NFKC normalization, which folds many look-alike characters to plain ones.

    The result is for matching only. NFKC changes what source code means (U+2026 becomes three
    dots, which a regular expression reads as any three characters), so the folded text must not
    stand in for the original in a prompt.
    """
    return unicodedata.normalize("NFKC", text)


def detect_lookalike_text(text: str) -> bool:
    """Returns whether ``text`` carries a sentence or an instruction in look-alike letters.

    True for three or more words in a row in full-width or mathematical letters, and for a known
    injection phrase that is readable only after folding. Letters of other scripts, such as
    Cyrillic, are not covered: NFKC does not fold them to Latin.
    """
    if text.isascii():
        return False
    folded_symbols = normalize_nfkc(" ".join(ch for ch in set(text) if ch > "\x7f"))
    if not any(symbol.isascii() and symbol.isalpha() for symbol in folded_symbols.split(" ")):
        return False  # Nothing here folds to a Latin letter.
    if _STYLED_SENTENCE_RE.search(text):
        return True
    folded = normalize_nfkc(text)
    return any(len(p.findall(folded)) > len(p.findall(text)) for p in _INSTRUCTION_PATTERNS)


# ── URL credential detection (MIT lift: claude-obsidian url_safety.py) ──

_SENSITIVE_QUERY_KEYS = frozenset(
    {
        "access_token",
        "api_key",
        "apikey",
        "auth",
        "authorization",
        "credential",
        "key",
        "password",
        "secret",
        "sig",
        "signature",
        "token",
    }
)
_SENSITIVE_QUERY_PARTS = frozenset(
    {
        "apikey",
        "auth",
        "authorization",
        "credential",
        "key",
        "password",
        "secret",
        "sig",
        "signature",
        "token",
    }
)
_SENSITIVE_QUERY_SUFFIXES = (
    "accesskey",
    "accesskeyid",
    "accesstoken",
    "apikey",
    "authtoken",
    "credential",
    "idtoken",
    "securitytoken",
    "signature",
)

_CANDIDATE_URL_RE = re.compile(
    r"[a-zA-Z][a-zA-Z0-9+.-]*://[^\s)\]>\"'`]+",
)


@dataclass(frozen=True)
class URLSafetyIssue:
    """Describes a credential-bearing component found in a parsed URL."""

    kind: str
    parameter: str | None = None

    @property
    def detector_label(self) -> str:
        """Stable detector label used in secret scan findings."""
        return "url_userinfo" if self.kind == "userinfo" else "url_query_credential"

    @property
    def message(self) -> str:
        """Human-readable description of the URL credential issue."""
        if self.kind == "userinfo":
            return "URL userinfo credentials are present"
        return f"sensitive URL query parameter is present: {self.parameter}"


def _query_key_is_sensitive(value: str) -> bool:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    if normalized in _SENSITIVE_QUERY_KEYS:
        return True
    parts = tuple(part for part in re.split(r"[^a-z0-9]+", normalized) if part)
    if any(part in _SENSITIVE_QUERY_PARTS for part in parts):
        return True
    collapsed = "".join(parts)
    return any(collapsed.endswith(suffix) for suffix in _SENSITIVE_QUERY_SUFFIXES)


def url_credential_issue(parsed: SplitResult) -> URLSafetyIssue | None:
    """Returns the first credential-bearing URL component in ``parsed``, if any.

    Catches embedded ``user:pass@host`` userinfo as well as vendor-prefixed
    signed query parameters such as ``X-Amz-Signature``, ``X-Amz-Credential``,
    and ``X-Amz-Security-Token``.
    """
    if parsed.username is not None or parsed.password is not None:
        return URLSafetyIssue("userinfo")
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        if _query_key_is_sensitive(key) and value:
            return URLSafetyIssue("sensitive-query", key)
    return None


def _redact_url_credentials_in_match(url_text: str, placeholder: str) -> tuple[str, list[dict[str, str]]]:
    """Inspects one URL string and redacts userinfo or sensitive query values."""
    # Trim trailing sentence punctuation that is not part of the URL.
    trailing = ""
    while url_text and url_text[-1] in ".,;:":
        trailing = url_text[-1] + trailing
        url_text = url_text[:-1]
    try:
        parsed = urlsplit(url_text)
    except ValueError:
        return url_text + trailing, []

    hits: list[dict[str, str]] = []
    netloc = parsed.netloc
    if parsed.username is not None or parsed.password is not None:
        secret_part = parsed.password or parsed.username or ""
        hits.append({"detector": "url_userinfo", "preview": fingerprint_secret(secret_part)})
        host_port = netloc.rsplit("@", 1)[-1]
        netloc = f"{placeholder}@{host_port}"

    query = parsed.query
    if query:
        pairs = parse_qsl(query, keep_blank_values=True)
        changed = False
        rebuilt_parts: list[str] = []
        for key, value in pairs:
            if _query_key_is_sensitive(key) and value:
                hits.append(
                    {
                        "detector": "url_query_credential",
                        "preview": f"{key}={fingerprint_secret(value)}",
                    }
                )
                rebuilt_parts.append(f"{key}={placeholder}")
                changed = True
            else:
                rebuilt_parts.append(f"{key}={value}" if value else key)
        if changed:
            query = "&".join(rebuilt_parts)

    if not hits:
        return url_text + trailing, []
    redacted_url = urlunsplit((parsed.scheme, netloc, parsed.path, query, parsed.fragment))
    return redacted_url + trailing, hits


# ── Named secret catalog & fingerprinting (MIT lift: hindsight memory_defense.py) ──

# ASCII token boundaries avoid Python's Unicode \b/\w behavior where CJK
# characters count as word characters and silently suppress matches on secrets
# adjacent to non-ASCII prose (e.g. "密钥sk-proj-..."), while still rejecting
# partial ASCII identifier matches.
_ASCII_TOKEN_START = r"(?<![A-Za-z0-9_])"
_ASCII_TOKEN_END = r"(?![A-Za-z0-9_])"


def _ascii_token_pattern(body: str) -> str:
    """Wraps an ASCII token regex body in non-Unicode ASCII word boundaries."""
    return f"{_ASCII_TOKEN_START}{body}{_ASCII_TOKEN_END}"


def fingerprint_secret(value: str) -> str:
    """Returns a length-aware redacted preview suitable for audit logs.

    Preserves only a short prefix and suffix on long tokens so operators can
    correlate leaked credentials without logging secret material:
    - length < 6: ``"[redacted]"``
    - length 6..15: ``"<first2>...<last2>"``
    - length > 15: ``"<first4>...<last4>"``
    """
    n = len(value)
    if n < 6:
        return "[redacted]"
    if n <= 15:
        return f"{value[:2]}...{value[-2:]}"
    return f"{value[:4]}...{value[-4:]}"


# Order matters: specific prefixes (sk-ant-, sk-proj-, sk-admin-) MUST run
# before broader prefixes (sk-).
_NAMED_SECRET_PATTERN_SPECS: tuple[tuple[str, str], ...] = (
    # --- AI / LLM providers ---
    ("anthropic_key", _ascii_token_pattern(r"sk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai_project_key", _ascii_token_pattern(r"sk-proj-[A-Za-z0-9_-]{48,}")),
    ("openai_admin_key", _ascii_token_pattern(r"sk-admin-[A-Za-z0-9_-]{40,}")),
    ("openai_key", _ascii_token_pattern(r"sk-[A-Za-z0-9_-]{20,}")),
    ("google_api_key", _ascii_token_pattern(r"AIza[0-9A-Za-z_-]{35}")),
    ("google_oauth_token", _ascii_token_pattern(r"ya29\.[0-9A-Za-z_-]{20,}")),
    ("xai_key", _ascii_token_pattern(r"xai-[A-Za-z0-9]{40,}")),
    ("groq_key", _ascii_token_pattern(r"gsk_[A-Za-z0-9]{20,}")),
    ("huggingface_token", _ascii_token_pattern(r"hf_[A-Za-z0-9]{30,}")),
    ("replicate_token", _ascii_token_pattern(r"r8_[A-Za-z0-9]{30,}")),
    ("perplexity_key", _ascii_token_pattern(r"pplx-[A-Za-z0-9]{40,}")),
    ("databricks_token", _ascii_token_pattern(r"dapi[A-Za-z0-9]{32}")),
    # --- Cloud providers ---
    ("aws_access_key", _ascii_token_pattern(r"AKIA[0-9A-Z]{16}")),
    ("aws_session_token", _ascii_token_pattern(r"ASIA[0-9A-Z]{16}")),
    (
        "aws_secret_key",
        r"(?i)(?:aws_secret_access_key|aws_secret|aws.{0,20}(?:secret|private)?[\s_-]?access[\s_-]?key)\s*[:=]\s*['\"]?([A-Za-z0-9/+=]{40})(?![A-Za-z0-9/+=])",
    ),
    ("digitalocean_token", _ascii_token_pattern(r"dop_v1_[a-f0-9]{64}")),
    # --- Source control & package registries ---
    ("github_fg_pat", _ascii_token_pattern(r"github_pat_[A-Za-z0-9_]{60,}")),
    ("github_token", _ascii_token_pattern(r"ghp_[A-Za-z0-9_]{36,}")),
    ("github_app_token", _ascii_token_pattern(r"ghs_[A-Za-z0-9_]{36,}")),
    ("github_user_token", _ascii_token_pattern(r"ghu_[A-Za-z0-9_]{36,}")),
    ("github_refresh", _ascii_token_pattern(r"ghr_[A-Za-z0-9_]{36,}")),
    ("github_oauth", _ascii_token_pattern(r"gho_[A-Za-z0-9_]{36,}")),
    ("gitlab_pat", _ascii_token_pattern(r"glpat-[A-Za-z0-9_-]{20,}")),
    ("npm_token", _ascii_token_pattern(r"npm_[A-Za-z0-9]{30,}")),
    ("pypi_token", _ascii_token_pattern(r"pypi-AgEIcHlwaS5vcmc[A-Za-z0-9_-]{20,}")),
    # --- Payment processors ---
    ("stripe_secret", _ascii_token_pattern(r"sk_(?:live|test)_[A-Za-z0-9]{20,}")),
    ("stripe_restricted", _ascii_token_pattern(r"rk_(?:live|test)_[A-Za-z0-9]{20,}")),
    ("square_token", _ascii_token_pattern(r"sq0[a-z]{3}-[A-Za-z0-9_-]{22,}")),
    ("braintree_token", _ascii_token_pattern(r"access_token\$production\$[a-z0-9]{16}\$[a-f0-9]{32}")),
    # --- Communication / email / commerce ---
    ("slack_token", _ascii_token_pattern(r"xox[aboprs]-[0-9A-Za-z-]{10,}")),
    ("slack_webhook", r"https://hooks\.slack\.com/services/T[A-Za-z0-9_]{8,}/B[A-Za-z0-9_]{8,}/[A-Za-z0-9_]{20,}"),
    ("twilio_api_key", _ascii_token_pattern(r"SK[0-9a-fA-F]{32}")),
    ("sendgrid_key", _ascii_token_pattern(r"SG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}")),
    ("mailgun_key", _ascii_token_pattern(r"key-[A-Za-z0-9]{32}")),
    ("discord_bot", _ascii_token_pattern(r"[MNO][A-Za-z0-9]{23}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27}")),
    ("telegram_bot", _ascii_token_pattern(r"[0-9]{8,10}:[A-Za-z0-9_-]{35}")),
    ("shopify_token", _ascii_token_pattern(r"shpat_[a-fA-F0-9]{32}")),
    # --- Database connection URLs with embedded credentials ---
    ("db_url_postgres", r"postgres(?:ql)?://[^\s:/@\"']+:[^\s/@\"']+@[^\s\"']+"),
    ("db_url_mysql", r"mysql://[^\s:/@\"']+:[^\s/@\"']+@[^\s\"']+"),
    ("db_url_mongodb", r"mongodb(?:\+srv)?://[^\s:/@\"']+:[^\s/@\"']+@[^\s\"']+"),
    # --- Private keys, JWTs & generic secret assignments ---
    ("private_key_pem", r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY(?: BLOCK)?-----"),
    ("jwt", _ascii_token_pattern(r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_.+/=-]{10,}")),
    (
        "generic_secret_assignment",
        r"(?i)(?:api[_\-]?key|secret[_\-]?key|password|token|credential)[^=\n\r]{0,20}[:=]\s*['\"]([^\s'\"]{8,})['\"]",
    ),
)

_OPTIONAL_PII_PATTERN_SPECS: tuple[tuple[str, str], ...] = (
    (
        "credit_card",
        _ascii_token_pattern(r"(?<!\d)(?<!\d\.)(?:\d{4}[ -]?){3}\d{1,4}(?!\d)(?!\.\d)"),
    ),
    ("ssn_us", _ascii_token_pattern(r"\d{3}-\d{2}-\d{4}")),
)

NAMED_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (label, re.compile(pat)) for label, pat in _NAMED_SECRET_PATTERN_SPECS
)
OPTIONAL_PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (label, re.compile(pat)) for label, pat in _OPTIONAL_PII_PATTERN_SPECS
)
_UUID_PATTERN = re.compile(
    _ascii_token_pattern(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")
)

# Backward-compatible list of compiled secret regexes (checked by security_health.py).
BUILTIN_SECRET_PATTERNS: list[re.Pattern[str]] = [
    pattern for _, pattern in NAMED_SECRET_PATTERNS
]

# Database schemes already handled by dedicated db_url_* detectors so the
# generic URL credential pass does not double-report them.
_DB_URL_SCHEMES = frozenset({"postgres", "postgresql", "mysql", "mongodb", "mongodb+srv"})

SECRET_PATTERN_LABELS: frozenset[str] = frozenset(
    [*(label for label, _ in _NAMED_SECRET_PATTERN_SPECS), "url_userinfo", "url_query_credential"]
)


def _is_luhn_card(value: str) -> bool:
    """Returns whether ``value`` passes Luhn validation and is not a uniform digit run."""
    digits = [int(char) for char in value if char not in " -"]
    if len(digits) < 13 or len(set(digits)) == 1:
        return False
    checksum = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


@dataclass
class SecretScanResult:
    """Structured result of scanning or redacting content for secrets."""

    content: str
    matched_types: list[str] = field(default_factory=list)
    hits: list[dict[str, str]] = field(default_factory=list)


def scan_and_redact_secrets(
    content: str,
    *,
    placeholder: str | None = "[REDACTED-SECRET]",
    exclude: frozenset[str] = frozenset(),
    include_pii: bool = False,
    include_url_credentials: bool = True,
) -> SecretScanResult:
    """Scans ``content`` for secrets and optionally redacts matches in place.

    When ``placeholder`` is ``None``, ``content`` is returned unmodified while
    populating ``matched_types`` (stable pattern labels in first-hit order) and
    ``hits`` (per-match ``{"detector": label, "preview": fingerprint}`` dicts
    that never contain raw secret material). When ``placeholder`` is a string,
    matched secrets are replaced with ``placeholder`` (or ``[REDACTED:<label>]``
    when ``placeholder == "{typed}"``).
    """
    if not content:
        return SecretScanResult(content=content)

    working = content
    matched: list[str] = []
    hits: list[dict[str, str]] = []

    def _record_hit(label: str, preview: str) -> None:
        if label not in matched:
            matched.append(label)
        hits.append({"detector": label, "preview": preview})

    effective_placeholder = placeholder if placeholder is not None else "[REDACTED-SECRET]"

    def _marker_for(label: str) -> str:
        if effective_placeholder == "{typed}":
            return f"[REDACTED:{label}]"
        return effective_placeholder

    active_patterns = (
        (*NAMED_SECRET_PATTERNS, *OPTIONAL_PII_PATTERNS)
        if include_pii
        else NAMED_SECRET_PATTERNS
    )

    for label, pattern in active_patterns:
        if label in exclude:
            continue
        if label == "credit_card":
            parts: list[str] = []
            search_start = 0
            copied_until = 0
            while match := pattern.search(working, search_start):
                search_start = match.start() + 1
                value = match.group()
                if not _is_luhn_card(value):
                    continue
                if any(
                    ident.start() < match.end() and ident.end() > match.start()
                    for ident in _UUID_PATTERN.finditer(
                        working,
                        max(0, match.start() - 35),
                        min(len(working), match.end() + 36),
                    )
                ):
                    continue
                _record_hit("credit_card", fingerprint_secret(value))
                parts.extend((working[copied_until : match.start()], _marker_for("credit_card")))
                copied_until = match.end()
                search_start = match.end()
            if copied_until > 0:
                parts.append(working[copied_until:])
                working = "".join(parts)
            continue

        matches = list(pattern.finditer(working))
        if not matches:
            continue
        for m in matches:
            groups = [g for g in m.groups() if g]
            secret_val = max(groups, key=len) if groups else m.group(0)
            _record_hit(label, fingerprint_secret(secret_val))
        working = pattern.sub(_marker_for(label), working)

    if include_url_credentials and "://" in working:
        url_parts: list[str] = []
        copied_until = 0
        url_modified = False
        for m in _CANDIDATE_URL_RE.finditer(working):
            raw_url = m.group(0)
            scheme = raw_url.split("://", 1)[0].lower()
            if scheme in _DB_URL_SCHEMES:
                continue
            marker = _marker_for("url_credential")
            redacted_url, url_hits = _redact_url_credentials_in_match(raw_url, marker)
            filtered_hits = [h for h in url_hits if h["detector"] not in exclude]
            if not filtered_hits:
                continue
            for h in filtered_hits:
                _record_hit(h["detector"], h["preview"])
            url_parts.extend((working[copied_until : m.start()], redacted_url))
            copied_until = m.end()
            url_modified = True
        if url_modified:
            url_parts.append(working[copied_until:])
            working = "".join(url_parts)

    return SecretScanResult(
        content=working if placeholder is not None else content,
        matched_types=matched,
        hits=hits,
    )


def detect_secrets(content: str) -> list[str]:
    """Scans content for secret patterns and returns matched detector labels.

    Does not modify ``content``. Used by security health checks and pre-embed
    secret scanning.
    """
    return scan_and_redact_secrets(content, placeholder=None).matched_types


def sanitize_llm_input(
    content: str,
    source_path: str | None = None,
    *,
    preserve_joiners: bool = False,
    escape_envelope_tags: bool = False,
    envelope_tags: Sequence[str] = DEFAULT_ENVELOPE_TAGS,
) -> str:
    """Sanitizes content before sending to an LLM for enrichment.

    Applies invisible/bidi/control Unicode stripping (with ``preserve_joiners``
    configurable for prose vs. code) and optional XML untrusted-context envelope
    tag escaping. Visible characters are sent as written, so that a model reviews
    the code that is in the file; text in look-alike letters is reported, not
    rewritten.
    """
    if not content:
        return content

    cleaned = strip_invisible_unicode(content, preserve_joiners=preserve_joiners)
    if len(cleaned) != len(content):
        chars_removed = len(content) - len(cleaned)
        logger.warning(
            "SECURITY: Stripped %d invisible Unicode characters from %s before LLM call. "
            "This may indicate a prompt injection attempt.",
            chars_removed,
            source_path or "content",
        )
        try:
            from prep.core.audit_log import get_audit_log
            get_audit_log().record(
                event_type="unicode_injection_detected",
                severity="warning",
                message=f"Stripped {chars_removed} invisible Unicode chars from {source_path or 'content'}",
                metadata={"chars_removed": chars_removed, "file_path": source_path},
            )
        except Exception:
            pass

    if detect_lookalike_text(cleaned):
        logger.warning(
            "SECURITY: Found text in look-alike letters in %s before LLM call; sent as written. "
            "This may indicate a prompt injection attempt.",
            source_path or "content",
        )
        try:
            from prep.core.audit_log import get_audit_log
            get_audit_log().record(
                "lookalike_text_detected",
                f"Found text in look-alike letters in {source_path or 'content'}",
                file_path=source_path,
            )
        except Exception:
            pass

    if escape_envelope_tags:
        cleaned = escape_context_envelope_tags(cleaned, tag_names=envelope_tags)

    return cleaned


# ── Finding E: URL stripping for MCP output ──────────────────

_EXTERNAL_URL_RE = re.compile(
    r"https?://(?!(?:localhost|127\.0\.0\.1)(?:[:/]|$))[^\s)\]>\"']+",
    re.IGNORECASE,
)


def strip_external_urls(content: str) -> str:
    """Replaces non-loopback HTTP(S) URLs with ``[URL-REMOVED]``."""
    return _EXTERNAL_URL_RE.sub("[URL-REMOVED]", content)


def sanitize_output(
    content: str,
    *,
    strip_urls: bool = False,
    preserve_joiners: bool = False,
    escape_envelope_tags: bool = False,
) -> str:
    """Sanitizes assembled context before returning via MCP or HTTP APIs."""
    if not content:
        return content
    content = sanitize_code_fence_content(content)
    content = strip_invisible_unicode(content, preserve_joiners=preserve_joiners)
    if escape_envelope_tags:
        content = escape_context_envelope_tags(content)
    if strip_urls:
        content = strip_external_urls(content)
    return content


# ── EA-B11: LLM output validation ────────────────────────────

_SUSPICIOUS_OUTPUT_PATTERNS = [
    *_INSTRUCTION_PATTERNS,
    re.compile(r"https?://[^\s]+\.(ru|cn|tk|ml|ga|cf)/", re.IGNORECASE),
    re.compile(r"```\s*(bash|sh|shell|cmd|powershell)\s*\n\s*(curl|wget|nc|ncat)\s+", re.IGNORECASE),
    re.compile(r"os\.system\s*\(|subprocess\.(run|call|Popen)\s*\(|exec\s*\(", re.IGNORECASE),
]


def validate_llm_output(response: str, task_name: str | None = None) -> tuple[str, list[str]]:
    """Checks an LLM response for prompt-injection or exfiltration indicators.

    Returns ``(response, warnings)`` without mutating ``response``.
    """
    if not response:
        return response, []

    warnings: list[str] = []
    for pattern in _SUSPICIOUS_OUTPUT_PATTERNS:
        match = pattern.search(response)
        if match:
            snippet = response[max(0, match.start() - 20):match.end() + 20]
            warning = f"Suspicious pattern in LLM output: '{match.group()}' (context: ...{snippet}...)"
            warnings.append(warning)

    if warnings:
        task_label = f" [{task_name}]" if task_name else ""
        logger.warning(
            "SECURITY: LLM output validation found %d suspicious pattern(s)%s: %s",
            len(warnings),
            task_label,
            "; ".join(warnings),
        )
        try:
            from prep.core.audit_log import get_audit_log
            get_audit_log().record(
                "suspicious_llm_output",
                f"LLM output validation found {len(warnings)} suspicious pattern(s){task_label}",
                pattern_count=len(warnings),
                task=task_name,
            )
        except Exception:
            pass

    return response, warnings


# ── EA-F1/F3/F4: DLP enforcement ─────────────────────────────


def is_file_blocked_by_dlp(
    file_path: str,
    never_send_globs: list | None = None,
) -> bool:
    """Returns whether ``file_path`` matches any pattern in ``never_send_globs``."""
    if not never_send_globs or not file_path:
        return False
    from pathlib import PurePath

    p_lower = PurePath(file_path.lower())
    path_lower = file_path.lower()

    for pattern in never_send_globs:
        pat_lower = pattern.lower()
        try:
            if p_lower.match(pat_lower):
                logger.info("DLP: File '%s' blocked by never_send_glob '%s'", file_path, pattern)
                return True
        except (ValueError, TypeError):
            if _fnmatch.fnmatch(path_lower, pat_lower):
                logger.info("DLP: File '%s' blocked by never_send_glob '%s'", file_path, pattern)
                return True
    return False


def is_provider_approved_for_data(
    provider: str,
    allowed_destinations: list | None = None,
) -> bool:
    """Returns whether ``provider`` is permitted to receive project content."""
    if not allowed_destinations:
        return True
    local_providers = {"ollama", "lm-studio"}
    if provider in local_providers:
        return True
    return provider in allowed_destinations


def check_dlp_before_llm_call(
    provider: str,
    file_paths: list | None = None,
    *,
    never_send_globs: list | None = None,
    allowed_destinations: list | None = None,
    block_unapproved_cloud: bool = False,
) -> tuple[bool, str]:
    """Runs pre-flight DLP checks before sending content to an LLM provider."""
    if block_unapproved_cloud and not is_provider_approved_for_data(provider, allowed_destinations):
        reason = (
            f"DLP BLOCKED: Provider '{provider}' is not in the approved data destinations "
            f"({allowed_destinations}). Source code will not be sent."
        )
        logger.warning(reason)
        try:
            from prep.core.audit_log import audit_log
            audit_log.record(
                "dlp_provider_blocked",
                reason,
                provider=provider,
                allowed_destinations=allowed_destinations,
            )
        except Exception:
            pass
        return False, reason

    if file_paths and never_send_globs:
        blocked_files = [f for f in file_paths if is_file_blocked_by_dlp(f, never_send_globs)]
        if blocked_files:
            reason = (
                f"DLP: {len(blocked_files)} file(s) blocked by never_send_globs: "
                f"{', '.join(blocked_files[:5])}"
                f"{'...' if len(blocked_files) > 5 else ''}"
            )
            logger.info(reason)

    return True, ""


def redact_secrets_in_content(content: str, redact_patterns: list | None = None) -> str:
    """Redacts caller-supplied regex patterns from ``content`` with ``[REDACTED]``.

    A pattern that also matches text in look-alike letters (a name in full-width
    letters, for example) is applied to the NFKC-folded content, which then
    replaces the original.
    """
    if not redact_patterns or not content:
        return content

    redacted = content
    total_redactions = 0
    for pattern_str in redact_patterns:
        try:
            pattern = re.compile(pattern_str)
            new_content, count = pattern.subn("[REDACTED]", redacted)
            if not redacted.isascii():
                folded_content, folded_count = pattern.subn("[REDACTED]", normalize_nfkc(redacted))
                if folded_count > count:
                    new_content, count = folded_content, folded_count
            if count > 0:
                total_redactions += count
                redacted = new_content
        except re.error as e:
            logger.warning("DLP: Invalid redact_pattern '%s': %s", pattern_str, e)

    if total_redactions > 0:
        logger.info("DLP: Redacted %d secret(s) from content before LLM call", total_redactions)

    return redacted
