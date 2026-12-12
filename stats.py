"""Accuracy statistics: how often each type of suggestion is accepted, rejected or edited by you.

Only counts are stored (no document text) in `stats.json`. Only decisions you make one by one are counted;
bulk buttons are not evidence of accuracy.
"""
import json
import os
from pathlib import Path


class StatsStore:
    def __init__(self, path):
        self.path = Path(path)
        self.data = {}
        self.load()

    def load(self):
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self.data = {}

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass

    def record(self, category, status, edited=False):
        row = self.data.setdefault(category, {"accepted": 0, "rejected": 0, "edited": 0})
        if status == "Accepted":
            row["accepted"] += 1
            if edited:
                row["edited"] += 1
        elif status == "Rejected":
            row["rejected"] += 1
        self.save()

    def reset(self):
        self.data = {}
        self.save()

    def rows(self):
        """[(category, reviewed, accepted, rejected, edited, accept_rate, advice)] sorted by reviewed."""
        out = []
        for cat, r in self.data.items():
            total = r["accepted"] + r["rejected"]
            if not total:
                continue
            rate = r["accepted"] / total
            if total >= 10 and rate < 0.4:
                advice = "mostly rejected - consider switching this rule off or narrowing it"
            elif total >= 10 and rate > 0.9:
                advice = "very reliable - safe to use Accept all for this type"
            elif total < 10:
                advice = "not enough decisions yet (need 10)"
            else:
                advice = "review as usual"
            out.append((cat, total, r["accepted"], r["rejected"], r["edited"], rate, advice))
        return sorted(out, key=lambda x: -x[1])
