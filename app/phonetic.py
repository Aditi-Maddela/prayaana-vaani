"""
phonetic.py - lets "కోఠి", "कोठी", "Koti" and "Kothi" all mean the same stop.

Step 1  transliterate()  Telugu / Devanagari letters -> Latin letters
        కోఠి -> "kothi",  हनमकोंडा -> "hanamakondaa"
Step 2  key()            a rough "sound key", so spelling differences vanish:
        th->t, dh->d, sh->s, aa->a, ee->i, oo->u, double letters -> one,
        silent h dropped, last vowel dropped ("Aleru" = "Aler").
        "Kothi" -> "kot",  "Koti" -> "kot",  "Mehdipatnam" -> "medipatnam"

Telugu, Kannada and Devanagari share one Unicode layout (Telugu = Devanagari
+ 0x300, Kannada = Devanagari + 0x380), so ONE table of offsets covers all three.
"""

import re

DEVANAGARI, TELUGU, KANNADA = 0x0900, 0x0C00, 0x0C80

# Offsets inside a 128-character Indic block.
VOWELS = {0x05: "a", 0x06: "aa", 0x07: "i", 0x08: "ii", 0x09: "u", 0x0A: "uu",
          0x0B: "ru", 0x0D: "e", 0x0E: "e", 0x0F: "e", 0x10: "ai", 0x11: "o",
          0x12: "o", 0x13: "o", 0x14: "au"}
CONSONANTS = {0x15: "k", 0x16: "kh", 0x17: "g", 0x18: "gh", 0x19: "ng", 0x1A: "ch",
              0x1B: "chh", 0x1C: "j", 0x1D: "jh", 0x1E: "ny", 0x1F: "t", 0x20: "th",
              0x21: "d", 0x22: "dh", 0x23: "n", 0x24: "t", 0x25: "th", 0x26: "d",
              0x27: "dh", 0x28: "n", 0x29: "n", 0x2A: "p", 0x2B: "ph", 0x2C: "b",
              0x2D: "bh", 0x2E: "m", 0x2F: "y", 0x30: "r", 0x31: "r", 0x32: "l",
              0x33: "l", 0x34: "l", 0x35: "v", 0x36: "sh", 0x37: "sh", 0x38: "s",
              0x39: "h"}
VOWEL_SIGNS = {0x3E: "aa", 0x3F: "i", 0x40: "ii", 0x41: "u", 0x42: "uu", 0x43: "ru",
               0x45: "e", 0x46: "e", 0x47: "e", 0x48: "ai", 0x49: "o", 0x4A: "o",
               0x4B: "o", 0x4C: "au"}
VIRAMA, ANUSVARA, CANDRABINDU, VISARGA = 0x4D, 0x02, 0x01, 0x03


def transliterate(text):
    """Indic letters -> Latin. Other characters pass through unchanged.
    A consonant carries an 'a' unless a vowel sign or virama (్ / ्) follows.
    The anusvara (ం / ं) becomes 'M' and is decided in key()."""
    out, pending = [], False          # pending = consonant still waiting for its vowel
    for ch in text:
        cp = ord(ch)
        base = DEVANAGARI if DEVANAGARI <= cp < DEVANAGARI + 0x80 else \
            TELUGU if TELUGU <= cp < TELUGU + 0x80 else \
            KANNADA if KANNADA <= cp < KANNADA + 0x80 else None
        offset = cp - base if base is not None else None
        if offset in CONSONANTS:
            if pending:
                out.append("a")
            out.append(CONSONANTS[offset])
            pending = True
            continue
        if offset in VOWEL_SIGNS:
            out.append(VOWEL_SIGNS[offset])
        elif offset == VIRAMA:
            pass
        else:
            if pending:
                out.append("a")                       # inherent vowel
            if offset in VOWELS:
                out.append(VOWELS[offset])
            elif offset in (ANUSVARA, CANDRABINDU):
                out.append("M")
            elif offset == VISARGA:
                out.append("h")
            elif base is None:
                out.append(ch)
        pending = False
    if pending:
        out.append("a")
    return "".join(out)


SOUND_RULES = [("chh", "c"), ("ch", "c"), ("sh", "s"), ("th", "t"), ("dh", "d"),
               ("bh", "b"), ("ph", "f"), ("kh", "k"), ("gh", "g"), ("jh", "j"),
               ("aa", "a"), ("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"),
               ("ou", "u"), ("q", "k"), ("z", "j"), ("w", "v"), ("x", "ks")]


def key(text):
    """Sound key of a word or phrase (spaces ignored). Works on any script."""
    s = transliterate(text)
    s = re.sub(r"M(?=[pbmn]|$)", "m", s)             # ం before p/b/m/n or at the end = m
    s = s.replace("M", "n").lower()
    s = re.sub(r"[^a-z]", "", s)
    s = re.sub(r"c(?=[eiy])", "s", s)                 # English soft c: "Secunderabad"
    s = re.sub(r"c(?!h)", "k", s)                     # English hard c: "CBIT", "Koti"
    for old, new in SOUND_RULES:
        s = s.replace(old, new)
    if len(s) > 1:
        s = s[0] + s[1:].replace("h", "")             # silent h: "Mehdi" = "Medi"
    s = re.sub(r"(.)\1+", r"\1", s)                   # "Kukatpally" = "Kukatpaly"
    s = re.sub(r"y$", "i", s)                         # "Kompally" = "Kompalli"
    return s.rstrip("aeiou") or s                     # "Aleru" = "Aler"
