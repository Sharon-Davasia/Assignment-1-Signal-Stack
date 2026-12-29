"""Conservative normalization for source quotation matching, not fact checking."""
import html
import re
import unicodedata


def normalize_evidence(value: str) -> str:
    text = value or ''
    # Remove actual HTML tags before entity decoding; escaped angle brackets remain text.
    text = re.sub(r'<(?:/?[A-Za-z][^>]*|!--[\s\S]*?--)>', ' ', text)
    text = html.unescape(text)
    text = unicodedata.normalize('NFKC', text)
    return re.sub(r'\s+', ' ', text).strip()


def matches_evidence(quote: str, source: str, *, minimum: int = 15, casefold: bool = False) -> bool:
    needle, haystack = normalize_evidence(quote), normalize_evidence(source)
    if casefold:
        needle, haystack = needle.casefold(), haystack.casefold()
    return len(needle) >= minimum and needle in haystack
