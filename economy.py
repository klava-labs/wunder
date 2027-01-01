"""What a move really costs, and what it has to cost so that the place lives.

Every call of a model writes its tokens and price into the database. python economy.py: the real costs of the last 30 days and the price list."""
import re, sys
from pathlib import Path

import base
from base import base as db

HERE = Path(__file__).parent
PICTURE = 0.055   # dollars for a take: 1024 x 1024 at 30 dollars a million output tokens, and three reference pictures


def prices():
    """role -> dollars for a token in and out, from the one file that decides about models."""
    out, role = {}, None
    for line in (HERE / "tunnel/config.yaml").read_text().split("\n"):
        if m := re.match(r"\s*- model_name: (\S+)", line): role = m[1]; out[role] = {"in": 0.0, "out": 0.0, "cached": 0.0}
        if role and (m := re.match(r"\s*(input_cost_per_token|output_cost_per_token|cache_read_input_token_cost): (\S+)", line)): out[role][{"i": "in", "o": "out", "c": "cached"}[m[1][0]]] = float(m[2])
    return out


PRICES = prices()


def spent(user, role, usage):
    p = PRICES.get(role, {"in": 0, "out": 0, "cached": 0}); cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    a, b = usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
    note(user, role, (a - cached) * p["in"] + cached * p["cached"] + b * p["out"], a, b)


def note(user, what, usd, a=0, b=0):
    try:
        with db() as con: con.execute("insert into costs(user, what, tokens_in, tokens_out, usd) values(?,?,?,?,?)", (str(user), what, a, b, usd))
    except Exception as e: print("economy:", type(e).__name__, str(e)[:100], flush=True)   # a story does not stop because of bookkeeping


if __name__ == "__main__":
    base.create()
    with db() as b:
        rows = b.execute("select what, count(*) as n, avg(tokens_in) as a, avg(tokens_out) as o, sum(usd) as usd from costs where at>datetime('now','-30 days') group by what order by usd desc, n desc").fetchall()
        moves = b.execute("select count(*) from turns where said is not null").fetchone()[0]
    for r in rows: print(f"{r['what']:12} {r['n']:6} calls  {r['a']:6.0f} in {r['o']:6.0f} out  ${r['usd']:.4f}")
    print(f"moves played: {moves}, spent ${sum(r['usd'] for r in rows):.4f}")
