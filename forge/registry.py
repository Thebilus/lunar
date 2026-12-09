"""Data registry: typed access, validation and the assumption/gap ledgers.

Every number used by the model comes from here. An entry that is not T1/T2, or
that is T1/T2 but was not opened and read, is class ASSUMPTION (tier A) and is
swept over its range. The registry is data, not code: adding a parameter means
adding a JSON entry with a source, never editing the physics.
"""

from __future__ import annotations

import copy
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
REGISTRY_PATH = os.path.join(_HERE, "data", "registry.json")

REQUIRED_FIELDS = ("id", "name", "group", "class", "value", "unit", "lo", "hi",
                   "dist", "tier", "source", "note")
VALID_TIERS = ("T1", "T2", "T3", "A")
VALID_CLASSES = ("DATA", "ASSUMPTION", "CRITERION", "METHOD", "DESIGN")


class RegistryError(ValueError):
    pass


class Registry:
    def __init__(self, path: str = REGISTRY_PATH):
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        self.path = path
        self._init_from(raw)

    def _init_from(self, raw):
        self.raw = raw
        self.version = raw.get("registry_version", "0")
        self.retrieved = raw.get("retrieved", "")
        self.tier_legend = raw.get("tier_legend", {})
        self.data_gaps = raw.get("data_gaps", [])
        self.entries = {}
        for entry in raw["entries"]:
            self._validate(entry)
            self.entries[entry["id"]] = entry

    def clone(self):
        """Deep copy, used by the assumption-critical sweep."""
        new = Registry.__new__(Registry)
        new.path = self.path
        new._init_from(copy.deepcopy(self.raw))
        return new

    # -- validation ------------------------------------------------------- #

    def _validate(self, e):
        for f in REQUIRED_FIELDS:
            if f not in e:
                raise RegistryError("entry %r is missing field %r" % (e.get("id"), f))
        if e["tier"] not in VALID_TIERS:
            raise RegistryError("entry %r: bad tier %r" % (e["id"], e["tier"]))
        if e["class"] not in VALID_CLASSES:
            raise RegistryError("entry %r: bad class %r" % (e["id"], e["class"]))
        if not isinstance(e["value"], (int, float)):
            raise RegistryError("entry %r: value is not numeric" % e["id"])
        if e["lo"] > e["hi"]:
            raise RegistryError("entry %r: lo > hi" % e["id"])
        if not (e["lo"] <= e["value"] <= e["hi"]):
            raise RegistryError("entry %r: value %r outside [%r, %r]"
                                % (e["id"], e["value"], e["lo"], e["hi"]))
        if e["class"] == "ASSUMPTION" and e["tier"] != "A":
            raise RegistryError("entry %r: ASSUMPTION must be tier A" % e["id"])
        if e["tier"] in ("T1", "T2") and not e["source"].get("url"):
            raise RegistryError("entry %r: tier %s needs a source URL"
                                % (e["id"], e["tier"]))
        if e["tier"] in ("T1", "T2") and not e.get("verified", False):
            # An unread T1/T2 value may not be a basis of a result. Demote it.
            e["class"] = "ASSUMPTION"
            e["tier"] = "A"

    # -- access ------------------------------------------------------------ #

    def __getitem__(self, key):
        return self.entries[key]

    def value(self, key):
        return self.entries[key]["value"]

    def range(self, key):
        e = self.entries[key]
        return e["lo"], e["hi"]

    def dist(self, key):
        return self.entries[key]["dist"]

    def is_assumption(self, key):
        return self.entries[key]["tier"] == "A"

    def assumptions(self):
        return [e for e in self.entries.values() if e["tier"] == "A"]

    def by_tier(self):
        out = {t: [] for t in VALID_TIERS}
        for e in self.entries.values():
            out[e["tier"]].append(e)
        return out

    def data_rows(self):
        """Rows for the report: one per entry, never a number without a source."""
        rows = []
        for e in sorted(self.entries.values(), key=lambda x: (x["group"], x["id"])):
            s = e["source"]
            rows.append({
                "id": e["id"], "name": e["name"], "group": e["group"],
                "value": e["value"], "unit": e["unit"],
                "range": [e["lo"], e["hi"]], "dist": e["dist"],
                "tier": e["tier"], "class": e["class"],
                "source": "%s (%s). %s. %s" % (s.get("authors", ""), s.get("year", ""),
                                               s.get("title", ""), s.get("locator", "")),
                "url": s.get("url", ""), "verified": bool(e.get("verified", False)),
                "note": e["note"],
            })
        return rows

    def counts(self):
        c = {t: 0 for t in VALID_TIERS}
        for e in self.entries.values():
            c[e["tier"]] += 1
        return c

    def digest(self):
        """Stable fingerprint of the registry contents (for reproducibility)."""
        payload = json.dumps(self.raw, sort_keys=True, separators=(",", ":"))
        h = 2166136261
        for ch in payload.encode("utf-8"):
            h ^= ch
            h = (h * 16777619) & 0xFFFFFFFF
        return "%08x" % h


def load(path: str = REGISTRY_PATH) -> Registry:
    return Registry(path)
