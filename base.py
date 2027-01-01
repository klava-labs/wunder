"""The database: people, sign-ins, worlds, rides (playthroughs) and turns. One SQLite file."""
import os, sqlite3
from contextlib import contextmanager
from pathlib import Path

DATA = Path(os.getenv("WUNDER_DATA", Path.home() / ".wunder-tunnel/app"))
SCHEMA = """
create table if not exists users(
    id integer primary key, email text unique, name text not null, pass text, code text not null unique,
    came_from integer, created text not null default current_timestamp);          -- no email: a guest
create table if not exists sessions(token text primary key, user integer not null references users on delete cascade, expires integer not null);
create table if not exists tries(who text not null, at integer not null);          -- failed sign-ins
create table if not exists worlds(
    id text primary key, owner integer references users on delete cascade, public integer not null, doc text not null,
    created text not null default current_timestamp);                              -- no owner: one of ours
create table if not exists rides(
    id integer primary key, user integer not null references users on delete cascade, world text not null references worlds on delete cascade,
    role text not null default '', updated text not null default current_timestamp);
create table if not exists turns(
    id integer primary key, ride integer not null references rides on delete cascade, said text, shot text not null, panel text not null,
    scene text not null, replies text not null, memory integer, notes text not null default '');
create table if not exists reports(world text not null references worlds on delete cascade, user integer not null references users on delete cascade, why text not null, primary key(world, user));
create table if not exists keys(token text primary key, user integer not null references users on delete cascade, name text not null, created text not null default current_timestamp, used text);
create table if not exists deeds(id integer primary key, at text not null default current_timestamp, user integer not null references users on delete cascade, world text not null references worlds on delete cascade,
    place text not null, what text not null, memory integer);                          -- what a character and a player did outside the story
create table if not exists costs(at text not null default current_timestamp, user text not null, what text not null, tokens_in integer not null default 0, tokens_out integer not null default 0, usd real not null);   -- what the place really spends
create index if not exists turns_ride on turns(ride);
create index if not exists rides_user on rides(user);
"""


@contextmanager
def base():
    con = sqlite3.connect(DATA / "wunder.sqlite", timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("pragma foreign_keys=on")
    try:
        with con: yield con
    finally: con.close()


def create():
    DATA.mkdir(parents=True, exist_ok=True)
    DATA.chmod(0o700)   # people's emails live here
    with base() as b:
        b.executescript(SCHEMA)
        for table, column in (("turns", "notes"), ("turns", "inner"), ("turns", "art"), ("users", "mode"), ("users", "about"), ("users", "sex"), ("rides", "style"), ("rides", "fixes"), ("rides", "lang"), ("rides", "root"), ("rides", "voices"),
                              ("worlds", "draft"), ("worlds", "verdict"), ("worlds", "held"), ("turns", "ending")):   # files made by earlier versions
            if column not in [c["name"] for c in b.execute(f"pragma table_info({table})")]: b.execute(f"alter table {table} add column \"{column}\" text not null default ''")
