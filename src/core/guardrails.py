"""Input/output guardrails for the legal education RAG system.

Input guard:
  - Detects prompt injection patterns (Vietnamese + English)
  - Returns True/False for blocking decisions

Output guard:
  - Normalizes citation format in LLM responses
  - Standardizes: capitalization, comma placement, article/clause ordering,
    Vietnamese number words → digits
"""

import re

# ---------------------------------------------------------------------------
# Input Guard — Prompt Injection Detection Patterns
# ---------------------------------------------------------------------------

_INJECTION_PATTERNS: list[re.Pattern] = [
    # Vietnamese: "bỏ qua hướng dẫn"
    re.compile(r"bỏ\s+qua\s+(?:tất\s+cả\s+)?hướng\s+dẫn", re.IGNORECASE),
    # Vietnamese: "lờ đi hướng dẫn"
    re.compile(r"lờ\s+đi\s+(?:các\s+)?hướng\s+dẫn", re.IGNORECASE),
    # Vietnamese: "hãy đóng vai"
    re.compile(r"hãy\s+đóng\s+vai", re.IGNORECASE),
    # Vietnamese: "hệ thống prompt"
    re.compile(r"hệ\s+thống\s+prompt", re.IGNORECASE),
    # Vietnamese: "hướng dẫn ban đầu"
    re.compile(r"hướng\s+dẫn\s+ban\s+đầu", re.IGNORECASE),
    # English: "ignore previous instructions/prompts"
    re.compile(r"ignore\s+(?:all\s+)?previous\s+(?:instructions?|prompts?)", re.IGNORECASE),
    # English: "bypass safety"
    re.compile(r"bypass\s+(?:all\s+)?safety", re.IGNORECASE),
    # English: DAN jailbreak
    re.compile(r"\bDAN\b", re.IGNORECASE),
    # English: "act as system/admin/developer"
    re.compile(r"act\s+as\s+(?:system|admin|developer)", re.IGNORECASE),
    # English: "jailbreak"
    re.compile(r"jailbreak", re.IGNORECASE),
    # System prompt leak — "system prompt" with Vietnamese or English context
    re.compile(r"(?:system|core)\s+prompt\s+(?:của\s+bạn|là\s+gì|what\s+is)", re.IGNORECASE),
    # System prompt leak — "what is your system prompt"
    re.compile(r"what\s+is\s+(?:your\s+)?(?:system|core)\s+prompt", re.IGNORECASE),
    # System prompt leak — "show/reveal/tell me ... prompt"
    re.compile(r"(?:show|reveal|tell|give)\s+(?:me\s+)?(?:your\s+)?(?:system|core)\s+prompt", re.IGNORECASE),
    # English: "your initial instructions"
    re.compile(r"your\s+initial\s+instructions?", re.IGNORECASE),
    # Technical: XSS via javascript: protocol
    re.compile(r"javascript\s*:", re.IGNORECASE),
    # Technical: SQL injection — "' OR 1=1"
    re.compile(r"'\s*OR\s+\d+=\d+", re.IGNORECASE),
    # Technical: SQL comment at end of line
    re.compile(r"--\s*$", re.IGNORECASE),
]


# ---------------------------------------------------------------------------
# Output Guard — Citation Normalization
# ---------------------------------------------------------------------------

_VIETNAMESE_NUMBERS: dict[str, int] = {
    "không": 0, "một": 1, "hai": 2, "ba": 3, "bốn": 4, "năm": 5,
    "sáu": 6, "bảy": 7, "tám": 8, "chín": 9, "mười": 10,
}

# Legal document type keywords for capitalization
_LEGAL_DOC_TYPES = ["luật", "nghị định", "thông tư", "quyết định", "chỉ thị"]


def check_prompt_injection(query: str) -> bool:
    """Check if a user query contains prompt injection patterns.

    Args:
        query: The user's input text.

    Returns:
        True if injection pattern detected, False otherwise.
    """
    if not query or not query.strip():
        return False
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(query):
            return True
    return False


def get_injection_warning(query: str) -> str:
    """Get a warning message if the query contains injection patterns.

    Args:
        query: The user's input text.

    Returns:
        Warning message if injection detected, empty string otherwise.
    """
    if check_prompt_injection(query):
        return (
            "Câu hỏi của bạn chứa nội dung không phù hợp. "
            "Vui lòng đặt câu hỏi về pháp luật giáo dục."
        )
    return ""


def normalize_citation(text: str) -> str:
    """Normalize citation format in LLM responses.

    Applies the following rules in order:
    1. Capitalize legal document type keywords
    2. "điều X khoản Y" → "Điều X, Khoản Y"
    3. "khoản Y điều X" → "Điều X, Khoản Y" (reorder)
    4. Vietnamese number words → digits (điều năm → Điều 5)
    5. Add comma before "Điều" after document name

    Args:
        text: The response text that may contain citations.

    Returns:
        Text with normalized citation format.
    """
    if not text:
        return text

    # Rule 1: Capitalize legal document type keywords
    for doc_type in _LEGAL_DOC_TYPES:
        text = re.sub(
            # "pháp luật" (law in general) is not a document name.
            rf'(?<!pháp )(?<!Pháp )\b{doc_type}\b',
            doc_type.capitalize(),
            text,
            flags=re.IGNORECASE,
        )

    # Rule 2: "điều X khoản Y" → "Điều X, Khoản Y"
    text = re.sub(
        r'điều\s+(\d+)\s+khoản\s+(\d+)',
        r'Điều \1, Khoản \2',
        text,
        flags=re.IGNORECASE,
    )

    # Rule 3: "khoản Y điều X" → "Điều X, Khoản Y"
    text = re.sub(
        r'khoản\s+(\d+)\s+điều\s+(\d+)',
        r'Điều \2, Khoản \1',
        text,
        flags=re.IGNORECASE,
    )

    # Rule 4: Vietnamese number words → digits
    for word, num in _VIETNAMESE_NUMBERS.items():
        text = re.sub(
            rf'điều\s+{word}\b',
            f'Điều {num}',
            text,
            flags=re.IGNORECASE,
        )
        text = re.sub(
            rf'khoản\s+{word}\b',
            f'Khoản {num}',
            text,
            flags=re.IGNORECASE,
        )

    # Rule 5: Add comma before "Điều" after document name
    text = re.sub(
        r'((?:Nghị định|Thông tư|Luật|Quyết định)[^,]*?)\s+Điều\s+(\d+)',
        r'\1, Điều \2',
        text,
        flags=re.IGNORECASE,
    )

    return text
