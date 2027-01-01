"""For the one who runs the place. python review.py: worlds people complained about. python review.py <world> free | remove"""
import json, sys

import base, builder
from base import base as db

base.create()
if len(sys.argv) < 3:
    with db() as b:
        for w in b.execute("select worlds.*, count(reports.user) as n from worlds join reports on reports.world=worlds.id group by worlds.id order by n desc").fetchall():
            print(f"{w['id']}  {json.loads(w['doc']).get('title', '?')}  complaints: {w['n']}{'  OFF THE SHELF' if w['held'] else ''}")
            for r in b.execute("select why from reports where world=?", (w["id"],)): print("   ", r["why"] or "-")
elif sys.argv[2] == "free":
    with db() as b: b.execute("delete from reports where world=?", (sys.argv[1],)); b.execute("update worlds set held=0 where id=?", (sys.argv[1],))
elif sys.argv[2] == "remove":
    with db() as b: b.execute("update worlds set held=1, public=0 where id=?", (sys.argv[1],))
