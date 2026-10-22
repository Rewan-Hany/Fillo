"""Mamdani fuzzy inference (scikit-fuzzy): 4 inputs in [0,1] -> certainty in [0,1]."""
import numpy as np, skfuzzy as fuzz
from skfuzzy import control as ctrl

def _build():
    u = np.arange(0, 1.001, 0.01)
    a = {n: ctrl.Antecedent(u, n) for n in ("extraction", "completeness", "match", "compat")}
    out = ctrl.Consequent(u, "certainty")
    for v in [*a.values(), out]:
        v["low"] = fuzz.trimf(v.universe, [0, 0, 0.5])
        v["med"] = fuzz.trimf(v.universe, [0.2, 0.5, 0.8])
        v["high"] = fuzz.trimf(v.universe, [0.5, 1, 1])
    m, c, e, p = a["match"], a["compat"], a["extraction"], a["completeness"]
    rules = [
        ctrl.Rule(m["high"] & c["high"] & e["high"], out["high"]),
        ctrl.Rule(m["high"] & c["high"] & e["med"], out["high"]),
        ctrl.Rule(m["low"] | c["low"], out["low"]),
        ctrl.Rule(e["low"], out["low"]),
        ctrl.Rule(p["low"] & ~m["high"], out["low"]),
        ctrl.Rule(m["med"] | c["med"] | e["med"], out["med"]),
        ctrl.Rule(m["high"] & c["high"] & p["low"], out["med"]),
    ]
    return ctrl.ControlSystem(rules)

_SYS = _build()
SETS = {"low": [0, 0, 0.5], "med": [0.2, 0.5, 0.8], "high": [0.5, 1, 1]}
THRESHOLDS = {"auto": 0.7, "review": 0.4}
RULES_TEXT = [
    "IF match is high AND compat is high AND extraction is high THEN certainty is high",
    "IF match is high AND compat is high AND extraction is med THEN certainty is high",
    "IF match is low OR compat is low THEN certainty is low",
    "IF extraction is low THEN certainty is low",
    "IF completeness is low AND match is NOT high THEN certainty is low",
    "IF match is med OR compat is med OR extraction is med THEN certainty is med",
    "IF match is high AND compat is high AND completeness is low THEN certainty is med",
]

def model_info() -> dict:
    return {"sets": SETS, "rules": RULES_TEXT, "thresholds": THRESHOLDS,
            "inputs": {"extraction": "How reliable the data extraction was", "completeness": "How much of your profile is filled",
                       "match": "How well the field label matches the data type", "compat": "Whether the value fits the field (format/options)"}}


def memberships(x: float) -> dict:
    arr = np.array([x])
    return {t: round(float(fuzz.trimf(arr, abc)[0]), 2) for t, abc in SETS.items()}

def assess(extraction: float, completeness: float, match: float, compat: float) -> dict:
    sim = ctrl.ControlSystemSimulation(_SYS)
    clip = lambda x: float(min(1, max(0, x)))
    ins = {"extraction": clip(extraction), "completeness": clip(completeness), "match": clip(match), "compat": clip(compat)}
    for k, v in ins.items(): sim.input[k] = v
    try:
        sim.compute(); score = float(sim.output["certainty"])
    except Exception:
        score = 0.0
    status = "auto" if score >= THRESHOLDS["auto"] else "review" if score >= THRESHOLDS["review"] else "skip"
    return {"certainty": round(score, 3), "status": status,
            "inputs": {k: round(v, 2) for k, v in ins.items()}, "memberships": {k: memberships(v) for k, v in ins.items()}}
