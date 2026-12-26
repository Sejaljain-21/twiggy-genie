"""Is this message a yes?

It is strict because a yes spends money. The whole message has to be made of the phrases below, and one of them has to
agree. "Yes but make it two", "yes?" and "my wife said yes" all contain a yes, and none of them is one.
"""

import re
from typing import Literal

from twiggy.domain.words import plain

Heard = Literal["yes", "no", "hold", "weak"]
"""hold: "wait". weak: "nice", "hmm", "ok thanks". Friendly, but not enough to order on."""

_PHRASES = {
    "yes": """yes, yep, yeah, yup, ya, y, yea, yess, sure, ok, okay, okk, okie, fine, done, works, that works, sounds
        good, sounds good to me, that is fine, that's fine, thats fine, that is right, that's right, thats right, that
        is correct, that's correct, correct, go, go on, go ahead, go for it, let's go, lets go, let's do it, lets do
        it, let's do this, lets do this, why not, proceed, do it, do this, i do, please do, you can, definitely,
        absolutely, of course, sure thing, i am sure, i'm sure, im sure, confirm, confirmed, confirm it, confirm this,
        confirm hai, i confirm, agreed, i agree, approved, accept, place it, place this, place order, place the order,
        place my order, place kar do, place kar dijiye, order it, order this, order now, order please, please order, i
        want to order, i want to order it, i would like to order, i'd like to order, book, book it, buy, buy it, buy
        now, get it, take it, i'll take it, i will take it, ill take it, i want it, i want this, send, send it, ship
        it, checkout, check out, haan, han, ha, hn, hanji, haanji, haan na, ji haan, ji bilkul, bilkul, pakka, sahi,
        sahi hai, theek, theek h, theek hai, chalega, karo, kar do, kardo, krdo, kr do, kar de, kar dena, kar do na,
        kar hi do, kar dalo, kar daalo, kar dijiye, kar dijiyega, de do, laga do, bhejo, bhej do, bhej de, bhej dena,
        bhej dijiye, manga do, manga lo, mangwa do, mangwa lo, mangwao, le lo, lelo, le aao, ho jaane do, ho jaye,
        manzoor hai, yahi chahiye""",
    "no": """
        no, nope, nah, nahi, na, mat, stop, stop it, stop this, abort, cancel, cancel it, cancel kar do, not now, no
        thanks, no thank you, don't, dont, don't order, do not order, don't place it, do not place it, don't do
        it, dont do it, do not do it, forget it, leave it, never mind, nevermind, rehne do, rehne de, rehne
        dijiye, kuch nahi, done with this, jaane do, chhodo, chodo, mat karo, mat karna, mat kar do, mat bhejo, order
        mat karo,
        nahi chahiye, nahi mangwana, nahi mangana, not this, not that, not hungry, i am not hungry, i'm not
        hungry, not interested, bhook nahi hai, bas karo, bas kar, bas kar do, bas kardo, band karo, band kar do""",
    "hold": """wait, hold, hold on, hold it, later, not yet, just a moment, let me think, asking my wife, i'll confirm
        later, will confirm later, confirm later, give me a minute, give me a moment, one second, one sec, 1 sec, 1
        second, 1 minutes, a second, a sec, a minute, a moment, ruk, ruko, ruk jao, rukiye, thoda ruko, sochne do, baad
        mein, abhi nahi, abhi mat karo
        """,
    "weak": """hm, hmm, hmmm, k, kk, nice, great, good, cool, perfect, awesome, wow, alright, accha, looks good, looks
        good to me, look good, looks nice, thanks, thank you, thx, ty, shukriya, dhanyavaad, ho, howdu, avunu, seri,
        sari, ha ha, i am fine, i'm fine, it is ok, it's ok, its ok, it is fine, it's fine, its fine""",
    "filler": """please, pls, plz, then, ab, with it, with this, with that, ye hi, yehi, now, right now, quickly,
        fast, abhi, jaldi, jaldi se, just, and, the, to, toh, chalo, order, for me, the order, my order, this order,
        ji, bhai, yaar, sir, madam, boss, bro, genie, mujhe, yeh, yeh sab, yahi, bas itna hi, all good, looks right,
        no changes, no problem, nothing else, aur kuch nahi, on second thought, on second thoughts""",
}
_KIND_OF = {
    " ".join(phrase.split()): kind for kind, phrases in _PHRASES.items() for phrase in phrases.split(",")
}  # fmt: skip
_MOST_WORDS = max(len(phrase.split()) for phrase in _KIND_OF)
_SIGNS = {" yes ": "[\U0001f44d\U0001f44c\u2705]", " no ": "[\U0001f44e\u274c\U0001f6ab]"}
_THANKS = re.compile(r"\b(?:thanks|thank you|thx|ty|shukriya|dhanyavaad)\b")
_CLEAR = re.compile(r"\b(?:yes|yeah|yep|haan|place|order|confirm|go|do|book|send|kar|bhej)\b")


def answer(text: str) -> Heard | None:
    """None when the message says more than yes, no or wait. It is then read like any other request."""
    if "?" in text or "？" in text:
        return None
    for word, signs in _SIGNS.items():
        text = re.sub(signs, word, text)
    message = re.sub(r"\bha(?: ?ha)+\b", "ha ha", plain(text))  # one "ha" is a yes, and more of them are a laugh
    message = re.sub(r"(?<=\b(?:do|de|lo)) na\b", "", message)  # "bhej do na" is polite, and this "na" is no no
    if re.search(r" (?:and|aur|or)$", message):  # there is more to come
        return None
    kinds, words = set(), message.split()
    while words:
        words[0] = _unstretched(words[0])
        for size in range(min(_MOST_WORDS, len(words)), 0, -1):
            if kind := _KIND_OF.get(" ".join(words[:size])):
                kinds.add(kind)
                words = words[size:]
                break
        else:
            return None
    if message == "ji":  # a yes when it stands alone, and only polite after another word
        return "yes"
    # "Haan ruko" and "yeah no" are not a yes. "Yes, thank you" is one, but "ok thanks" often just ends a chat.
    if "hold" in kinds:
        return "hold"
    if "no" in kinds:
        return "no"
    if "yes" in kinds and (_CLEAR.search(message) or not _THANKS.search(message)):
        return "yes"
    return "weak" if kinds & {"yes", "weak"} else None


def _unstretched(word: str) -> str:
    """ "Yesss" is yes and "haaaan" is haan."""
    guesses = word, re.sub(r"(.)\1{2,}", r"\1\1", word), re.sub(r"(.)\1+", r"\1", word)
    return next((guess for guess in guesses if guess in _KIND_OF), word)
