"""Client engagement scoring — the anti-hallucination layer.

A deterministic score (0–100) of how interested the client actually is,
computed from observable signals only. When the score says the lead is cold,
the coaching engine is *forced* into qualify/exit mode and is never allowed
to invent closing tactics for a client who was never interested.
"""
import re

BUYING_SIGNALS = [
    r"\bhow much\b", r"\bpricing?\b", r"\bcost\b", r"\bdemo\b", r"\btrial\b",
    r"\bwhen can\b", r"\btimeline\b", r"\bcontract\b", r"\bnext steps?\b",
    r"\binterest(ed|ing)\b", r"\btell me more\b", r"\bsounds? (good|great)\b",
    r"\bhow (does|would) (it|this|that) work\b", r"\bintegrat", r"\bonboard",
]
REJECTION_SIGNALS = [
    r"\bnot interested\b", r"\bno thanks?\b", r"\bstop calling\b",
    r"\bremove (me|us)\b", r"\bdon'?t need\b", r"\bwe'?re (all set|good|fine)\b",
    r"\bno budget\b", r"\balready (have|use)\b", r"\bnot (right now|a priority|the right time)\b",
    r"\bsend (me )?an email\b", r"\bbusy\b", r"\bnot looking\b", r"\bwaste of time\b",
]


def _count(patterns: list[str], text: str) -> int:
    t = text.lower()
    return sum(1 for p in patterns if re.search(p, t))



def _count_buying_signals(text: str) -> int:
    """Count buying patterns that do not overlap rejection phrases."""
    t = text.lower()
    rejection_spans = [
        match.span()
        for pattern in REJECTION_SIGNALS
        for match in re.finditer(pattern, t)
    ]

    count = 0
    for pattern in BUYING_SIGNALS:
        for match in re.finditer(pattern, t):
            overlaps = any(
                match.start() < end and start < match.end()
                for start, end in rejection_spans
            )
            if not overlaps:
                count += 1
                break

    return count


class EngagementTracker:
    """Rolling engagement state, updated per client utterance."""

    def __init__(self):
        self.score = 50.0          # neutral start
        self.history = []          # [(time, score)]
        self.client_utterances = 0
        self.client_words = 0
        self.sales_words = 0
        self.buying_hits = 0
        self.rejection_hits = 0
        self.client_questions = 0
        self.early_rejections = 0  # rejections in first 3 client turns

    def update(self, utt: dict, is_client: bool) -> dict:
        text = utt["text"]
        words = len(text.split())
        if not is_client:
            self.sales_words += words
            return self.state(utt.get("end", 0))

        self.client_utterances += 1
        self.client_words += words
        delta = 0.0

        buys = _count_buying_signals(text)
        rejs = _count(REJECTION_SIGNALS, text)
        self.buying_hits += buys
        self.rejection_hits += rejs
        if rejs and self.client_utterances <= 3:
            self.early_rejections += rejs

        delta += buys * 9
        delta -= rejs * 14
        if "?" in text or re.search(r"\b(how|what|when|why|can|does|would)\b", text.lower()):
            self.client_questions += 1
            delta += 4
        # substantive answers signal engagement, one-word answers signal the opposite
        if words >= 12:
            delta += 3
        elif words <= 3:
            delta -= 4

        sent = utt.get("tone", {}).get("sentiment", 0)
        delta += sent * 5

        self.score = max(0.0, min(100.0, self.score + delta))
        self.history.append((utt.get("end", 0), round(self.score, 1)))
        return self.state(utt.get("end", 0))

    @property
    def talk_ratio(self) -> float:
        """Fraction of words spoken by the salesperson."""
        total = self.sales_words + self.client_words
        return self.sales_words / total if total else 0.5

    def state(self, t: float = 0) -> dict:
        return {
            "score": round(self.score, 1),
            "level": self.level(),
            "mode": self.coaching_mode(),
            "talk_ratio": round(self.talk_ratio, 2),
            "buying_signals": self.buying_hits,
            "rejection_signals": self.rejection_hits,
            "reasons": self.reasons(),
            "time": t,
        }

    def level(self) -> str:
        if self.score >= 70:
            return "hot"
        if self.score >= 45:
            return "warm"
        if self.score >= 25:
            return "cool"
        return "cold"

    def coaching_mode(self) -> str:
        """The gate that prevents hallucinated advice.
        - 'close': client shows real interest -> push toward commitment
        - 'nurture': lukewarm -> discovery and value building
        - 'qualify_or_exit': cold / rejected early -> respect the no,
          qualify honestly, leave the door open. NEVER pitch closes here.
        """
        if self.early_rejections >= 2 or (self.rejection_hits >= 3 and self.buying_hits == 0):
            return "qualify_or_exit"
        lvl = self.level()
        if lvl == "hot":
            return "close"
        if lvl == "cold":
            return "qualify_or_exit"
        return "nurture"

    def reasons(self) -> list[str]:
        r = []
        if self.early_rejections:
            r.append(f"Client pushed back {self.early_rejections}x within the first 3 turns")
        if self.rejection_hits:
            r.append(f"{self.rejection_hits} rejection signal(s) detected")
        if self.buying_hits:
            r.append(f"{self.buying_hits} buying signal(s) detected")
        if self.client_questions:
            r.append(f"Client asked ~{self.client_questions} question(s)")
        if self.talk_ratio > 0.72 and self.sales_words + self.client_words > 120:
            r.append(f"Salesperson dominating airtime ({int(self.talk_ratio*100)}%)")
        if not r:
            r.append("No strong signals yet")
        return r
