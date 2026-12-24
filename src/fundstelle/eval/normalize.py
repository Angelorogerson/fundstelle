"""Compare statements by their words (EV-05). Negation is not recognised."""

import re

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
_WORDS = """
    null eins zwei drei vier fuenf sechs sieben acht neun zehn elf zwoelf dreizehn vierzehn
    fuenfzehn sechzehn siebzehn achtzehn neunzehn zwanzig
"""
_NUMBERS = {word: str(number) for number, word in enumerate(_WORDS.split())} | {
    "dreissig": "30",
    "vierzig": "40",
    "sechzig": "60",
}


def normalize(text: str) -> str:
    words = re.sub(r"[^\w§]+", " ", text.lower().translate(_UMLAUTS)).split()
    return " ".join(_NUMBERS.get(word, word) for word in words)


def mentions(text: str, variants: list[str]) -> bool:
    """Tell whether one of the variants occurs in the text as whole words."""
    padded = f" {normalize(text)} "
    return any(f" {normalize(variant)} " in padded for variant in variants)
