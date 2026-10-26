"""Information skills: web search and weather. Results are untrusted data."""
from __future__ import annotations

import httpx

from . import Ctx, Result, skill


@skill("web_search", "Search the web for current information (news, scores, facts).", 0, {"query": "search text"})
def web_search(args, ctx: Ctx) -> Result:
    q = str(args.get("query", "")).strip()
    if not q:
        return Result("What should I search for?", ok=False)
    try:
        from ddgs import DDGS
        rows = list(DDGS().text(q, max_results=5))
    except Exception as e:
        return Result(f"Search failed: {e}", ok=False)
    if not rows:
        return Result("No results.")
    out = "\n".join(f"- {r.get('title','')}: {r.get('body','')}" for r in rows)
    return Result(out, followup=True)


@skill("weather", "Current weather and today's forecast for a city.", 0, {"city": "city name (optional)"})
def weather(args, ctx: Ctx) -> Result:
    city = str(args.get("city") or ctx.cfg["timezone_city"]).strip()
    try:
        r = httpx.get(f"https://wttr.in/{city}", params={"format": "j1"}, timeout=10,
                      headers={"User-Agent": "rose-assistant"})
        r.raise_for_status()
        j = r.json()
        cur = j["current_condition"][0]
        today = j["weather"][0]
        txt = (f"{city}: {cur['weatherDesc'][0]['value']}, {cur['temp_C']}°C (feels {cur['FeelsLikeC']}°C), "
               f"humidity {cur['humidity']}%. Today {today['mintempC']}–{today['maxtempC']}°C.")
        return Result(txt, followup=True)
    except Exception as e:
        return Result(f"Couldn't get the weather: {e}", ok=False)
