"""Bedroom devices from the original Rose prototype (simulated state; wire real hardware here later)."""
from __future__ import annotations

from . import Ctx, Result, skill

ALLOWED = {
    "lights": {"state": {"on", "off"}, "brightness": range(0, 101),
               "color": {"warm", "cool", "blue", "pink", "green", "purple"}},
    "neons": {"state": {"on", "off"}, "color": {"cyan", "blue", "purple", "red", "green", "pink", "rainbow"},
              "effect": {"solid", "pulse", "wave", "breathe"}},
    "ac": {"state": {"on", "off"}, "temp": range(16, 31)},
    "curtains": {"position": {"open", "half", "closed"}},
    "projector": {"scene": {"off", "ocean", "galaxy", "sunrise", "fire", "forest", "party", "rain"}},
    "tv": {"state": {"on", "off"}},
}


@skill("device", "Set a bedroom device. lights{state,brightness 0-100,color}, neons{state,color,effect}, "
                 "ac{state,temp 16-30}, curtains{position}, projector{scene}, tv{state}.", 0,
       {"device": "lights|neons|ac|curtains|projector|tv", "set": "object of properties to change"})
def device(args, ctx: Ctx) -> Result:
    name = str(args.get("device", "")).lower()
    props = args.get("set") or {}
    if name not in ALLOWED or not isinstance(props, dict):
        return Result("Unknown device.", ok=False)
    applied = {}
    for k, v in props.items():
        rule = ALLOWED[name].get(k)
        if rule is None:
            continue
        if isinstance(rule, range):
            try:
                v = int(v)
            except (TypeError, ValueError):
                continue
            if v not in rule:
                v = min(max(v, rule.start), rule.stop - 1)
        elif v not in rule:
            continue
        applied[k] = v
    if not applied:
        return Result("Nothing valid to change.", ok=False)
    with ctx.state.lock:
        ctx.state.devices[name].update(applied)
    return Result(f"{name} updated.")
