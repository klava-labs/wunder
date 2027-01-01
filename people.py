"""Registration, sign-in, sessions. Passwords are kept as scrypt, session keys as sha256."""
import hashlib, hmac, re, secrets, time

from fastapi import HTTPException

from base import base

MONTH = 30 * 24 * 3600
COOKIE = "wunder"


def sha(token): return hashlib.sha256(token.encode()).hexdigest()


def scrypt(password, salt): return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5, maxmem=2**26).hex()


def lock(password):
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{scrypt(password, salt)}"


NOBODY = lock("никто")


def fits(password, stored):
    salt, right = (stored or NOBODY).split(":")
    return hmac.compare_digest(scrypt(password, bytes.fromhex(salt)), right) and bool(stored)


def no(code, text): raise HTTPException(code, text)


def clean_name(name):
    name = " ".join(name.split())
    return name if 2 <= len(name) <= 30 else no(400, "Имя: от 2 до 30 букв")


def clean_password(password): return password if 8 <= len(password) <= 200 else no(400, "Пароль: не короче 8 знаков")


def open_session(b, user):
    token = secrets.token_urlsafe(32)
    b.execute("delete from sessions where expires<?", (time.time(),))
    b.execute("insert into sessions values(?,?,?)", (sha(token), user, int(time.time()) + MONTH))
    return token


def who(token):
    if not token: return None
    with base() as b:
        return b.execute("select users.* from sessions join users on users.id=user where token=? and expires>?", (sha(token), time.time())).fetchone()


def newcomer(b, ref):
    """A guest plays without an account and keeps the stories after registering."""
    came = b.execute("select id from users where code=? and email is not null", (ref or "",)).fetchone()
    return b.execute("insert into users(name, code, came_from) values('Гость', ?, ?)", (secrets.token_hex(4), came and came["id"])).lastrowid


def register(me, email, name, password, adult, ref):
    email, name, password = email.strip().lower(), clean_name(name), clean_password(password)
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", email) or len(email) > 200: no(400, "Проверь адрес почты")
    if not adult: no(400, "Вундер только для тех, кому есть 18")
    if me and me["email"]: no(400, "Ты уже вошёл")
    with base() as b:
        if b.execute("select 1 from users where email=?", (email,)).fetchone(): no(409, "Такая почта уже есть. Попробуй войти")
        user = me["id"] if me else newcomer(b, ref)
        b.execute("update users set email=?, name=?, pass=? where id=?", (email, name, lock(password), user))
        b.execute("delete from sessions where user=?", (user,))
        return open_session(b, user)


def login(email, password, ip):
    email, now = email.strip().lower(), int(time.time())
    with base() as b:
        b.execute("delete from tries where at<?", (now - 900,))
        tries = lambda w: b.execute("select count(*) from tries where who=?", (w,)).fetchone()[0]  # noqa: E731
        if tries(email) >= 10 or tries(ip) >= 50: no(429, "Слишком много попыток. Подожди 15 минут")
        user = b.execute("select * from users where email=?", (email,)).fetchone()
        right = fits(password, user and user["pass"])
        if right: return open_session(b, user["id"])
        b.executemany("insert into tries values(?,?)", [(email, now), (ip, now)])
    no(401, "Почта или пароль не подходят")


def change(me, token, name, old, new):
    with base() as b:
        if name is not None: b.execute("update users set name=? where id=?", (clean_name(name), me["id"]))
        if new is not None:
            if not fits(old or "", me["pass"]): no(403, "Старый пароль не подходит")
            b.execute("update users set pass=? where id=?", (lock(clean_password(new)), me["id"]))
            b.execute("delete from sessions where user=? and token<>?", (me["id"], sha(token)))
