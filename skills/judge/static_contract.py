"""The static CSS contract: finite, deterministic comparison of computed-style
observations against approved facts. Not visual-quality scoring.

``family()`` normalises a CSS ``font-family`` list; ``compare()`` turns an
observation of bound elements into per-property pass/fail/unknown rows, failing
closed (``unknown``) on any missing, ambiguous or unsettled observation. Pure
stdlib; the browser-driven producer is out of scope here.
"""

import json
import re


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("utf-8")


VERSION = "static-source-contract-app/1"
FAMILY_NORMALIZER = "css-computed-family-list/1"
GENERICS = (
    "serif",
    "sans-serif",
    "monospace",
    "cursive",
    "fantasy",
    "system-ui",
    "ui-serif",
    "ui-sans-serif",
    "ui-monospace",
    "ui-rounded",
    "math",
    "fangsong",
)
RESERVED = ("inherit", "initial", "unset", "revert", "revert-layer", "default", "emoji")
_IDENT = r"(?:[A-Za-z_]|-[A-Za-z_])[A-Za-z0-9_-]*"


def family(value):
    """APP/1 grammar; source C0 remains owned by the pinned producer."""
    require(
        type(value) is str
        and value.isascii()
        and all(ord(c) >= 32 or c == "\t" for c in value)
        and "\\" not in value,
        "unsupported APP family grammar",
    )
    result = []
    for part in value.split(","):
        token = part.strip(" \t")
        if re.fullmatch(r"""(["'])[A-Za-z][A-Za-z0-9 -]*\1""", token):
            result.append({"kind": "named", "value": token[1:-1]})
            continue
        require(
            re.fullmatch(_IDENT + r"(?:[ \t]+" + _IDENT + r")*", token) is not None,
            "unsupported APP family token: " + token,
        )
        words = token.split()
        require(
            not any(word.lower() in RESERVED for word in words),
            "reserved/unsupported APP family token: " + token,
        )
        generic = token.lower() in GENERICS
        require(
            len(words) == 1 or not any(word.lower() in GENERICS for word in words),
            "generic inside multiword APP family",
        )
        result.append(
            {
                "kind": "generic" if generic else "named",
                "value": token.lower() if generic else " ".join(words),
            }
        )
    return result


APP_NORMALIZERS = {
    "presence": "unique-scoped-visible-presence-app/1",
    "text": "text-content-exact-visible-app/1",
    "background-color": "rgba8-exact-v0",
    "color": "rgba8-exact-v0",
    "font-family": FAMILY_NORMALIZER,
    "font-size": "css-scalar-v0",
    "font-weight": "css-scalar-v0",
    "width": "dom-bounds-csspx-v0",
    "height": "dom-bounds-csspx-v0",
}
RAW_KEYS = {
    "presence": None,
    "text": "text",
    "width": "width",
    "height": "height",
    "background-color": "backgroundColor",
    "color": "color",
    "font-family": "fontFamily",
    "font-size": "fontSize",
    "font-weight": "fontWeight",
}


def compare(core, observation, producer):
    policies, targets, ids = core["policy"], core["facts"], core["inventory"]
    require(
        ids == sorted(set(ids))
        and [r["id"] for r in policies] == ids
        and [r["id"] for r in targets] == ids,
        "static required inventory mismatch",
    )
    result = []
    for policy, target in zip(policies, targets):
        prop = policy["property"]
        node = observation["elements"].get(policy["element"])
        value, raw = None, None
        settlement = observation.get("settlement") or {}
        if policy["id"] in settlement.get("unstable_ids", []):
            status, reason = "unknown", "required observation/correspondence did not settle"
        elif node is None or type(node.get("count")) is not int or node["count"] not in (0, 1):
            status, reason = (
                "unknown",
                node.get("error")
                if node and node.get("error")
                else "missing/ambiguous approved bound-element observation",
            )
        elif node.get("error"):
            status, reason = "unknown", node["error"]
        elif node.get("count") == 0 or node.get("visible") is False:
            status, reason = "fail", "approved bound element absent or not visible"
        elif type(node.get("visible")) is not bool:
            status, reason = "unknown", "missing explicit bound-element visibility observation"
        elif prop == "text" and type(node.get("raw", {}).get("textVisible")) is not bool:
            status, reason = "unknown", "missing explicit text-paint observation"
        elif (
            prop == "text"
            and type(node["raw"].get("text")) is str
            and node["raw"]["text"].strip()
            and not node["raw"]["textVisible"]
        ):
            status, reason = (
                "fail",
                "approved bound text lacks a positive-area witness for each non-whitespace range",
            )
        else:
            try:
                require(prop in APP_NORMALIZERS, "unsupported static property")
                raw = True if prop == "presence" else node["raw"][RAW_KEYS[prop]]
                if prop == "font-family":
                    value = family(raw)
                elif prop in ("presence", "text"):
                    require(
                        type(raw) is (bool if prop == "presence" else str),
                        "invalid static observation type",
                    )
                    value = raw
                else:
                    require(producer is not None, "source normalizer unavailable")
                    value = producer.normalize(prop, raw)
                require(type(policy.get("tolerance")) is str, "missing explicit tolerance")
                if policy["comparison"] in ("exact", "present"):
                    require(policy["tolerance"] == "0", "unsupported exact tolerance")
                    matches = canonical(value) == canonical(target["value"])
                elif policy["comparison"] == "absolute-inclusive":
                    require(producer is not None, "source scalar comparator unavailable")
                    matches = producer.within(str(value), str(target["value"]), policy["tolerance"])
                else:
                    raise ValueError("unsupported static comparison")
                status = "pass" if matches else "fail"
                reason = "approved comparison satisfied" if matches else "observed value differs"
            except (ValueError, KeyError, TypeError) as exc:
                status, reason = "unknown", str(exc)
        acquisition_error = observation.get("acquisition_error", observation.get("error"))
        if acquisition_error and status != "fail":
            status, reason = "unknown", acquisition_error
        result.append(
            {
                **policy,
                "required": True,
                "app_normalizer": APP_NORMALIZERS.get(prop),
                "raw": raw,
                "actual": value,
                "expected": target["value"],
                "observation": {
                    "path": "observations.json",
                    "role": policy["element"],
                    "property": prop,
                },
                "status": status,
                "reason": reason,
            }
        )
    return result
