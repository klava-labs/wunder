"""Checks of the gateway against a fake model: no network, no money."""
import getpass, json, os, subprocess, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx, pytest

KEY = "sk-test"
URL = "http://127.0.0.1:4901"
DEEPSEEK, HAIKU = "deepseek/deepseek-v4.1-flash-1214", "anthropic/claude-haiku-5.5"
SONNET, GEMINI = "anthropic/claude-sonnet-5.6", "google/gemini-helium"
broken, seen, effort = set(), [], {}


class Fake(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.append(body["model"])
        effort[body["model"]] = (body.get("reasoning") or {}).get("effort")
        if body["model"] in broken:
            code, out = 503, {"error": {"message": "сломана", "code": 503}}
        else:
            code, out = 200, {
                "id": uuid.uuid4().hex, "object": "chat.completion", "created": 1, "model": body["model"],
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "Она обернулась."}}],
                "usage": {"prompt_tokens": 30000, "completion_tokens": 1000, "total_tokens": 31000,
                          "prompt_tokens_details": {"cached_tokens": 20000}}}
        data = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a): pass


@pytest.fixture(scope="session", autouse=True)
def tunnel(tmp_path_factory):
    fake = ThreadingHTTPServer(("127.0.0.1", 4902), Fake)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    tmp = tmp_path_factory.mktemp("t")
    (tmp / "env").write_text(
        f"DATABASE_URL=postgresql://{getpass.getuser()}@127.0.0.1:5432/wunder_tunnel_test\n"
        f"LITELLM_MASTER_KEY={KEY}\nLITELLM_SALT_KEY=sk-salt\nOPENROUTER_API_KEY=fake\n"
        "OPENROUTER_API_BASE=http://127.0.0.1:4902\n")
    log = open(tmp / "log", "w")
    here, env = Path(__file__).parent, {**os.environ, "TUNNEL_ENV": str(tmp / "env"), "TUNNEL_PORT": "4901"}
    p = subprocess.Popen([here / "run.sh"], stdout=log, stderr=log, env=env)
    try:
        for _ in range(90):
            try:
                if httpx.get(URL + "/health/readiness").status_code == 200: break
            except httpx.HTTPError: pass
            assert p.poll() is None, (tmp / "log").read_text()[-3000:]
            time.sleep(1)
        else: pytest.fail((tmp / "log").read_text()[-3000:])
        subprocess.run([here / "setup.sh", "0.05"], env=env, check=True)
        yield
    finally:
        p.terminate(); p.wait(20); fake.shutdown()


@pytest.fixture(autouse=True)
def clean():
    broken.clear(); seen.clear(); effort.clear()


def ask(role="move", player=None, key=KEY):
    body = {"model": role, "messages": [{"role": "user", "content": "Я беру её за руку."}]}
    if player: body["user"] = player
    return httpx.post(URL + "/chat/completions", json=body, headers={"Authorization": f"Bearer {key}"}, timeout=60)


def player(): return "test-" + uuid.uuid4().hex[:8]


def spent(p):
    for _ in range(40):
        r = httpx.get(URL + "/customer/info", params={"end_user_id": p}, headers={"Authorization": f"Bearer {KEY}"})
        if r.status_code == 200 and r.json()["spend"]: return r.json()["spend"]
        time.sleep(1)
    return 0


def test_move_answers_from_cheap_model():
    r = ask(player=player())
    assert r.status_code == 200, r.text
    assert r.json()["choices"][0]["message"]["content"] == "Она обернулась."
    assert seen == [DEEPSEEK]


@pytest.mark.parametrize("role,cost", [
    ("move", 10000 * 0.15e-6 + 20000 * 0.003e-6 + 1000 * 0.6e-6),
    ("scene", 10000 * 2e-6 + 20000 * 0.1e-6 + 1000 * 10e-6)])
def test_cost_of_move_is_exact(role, cost):
    r = ask(role, player())
    assert float(r.headers["x-litellm-response-cost"]) == pytest.approx(cost, rel=1e-3)


def test_backup_takes_over():
    broken.add(DEEPSEEK)
    r = ask(player=player())
    assert r.status_code == 200 and seen[-1] == HAIKU


def test_free_model_has_free_backup():
    broken.add("particle-ai/particle-1:free")
    r = ask("free", player())
    assert r.status_code == 200 and seen[-1].endswith(":free") and float(r.headers["x-litellm-response-cost"]) == 0


def test_scene_falls_back_to_move_when_both_dear_models_are_down():
    broken.update({SONNET, GEMINI})
    r = ask("scene", player())
    assert r.status_code == 200 and seen[-1] == DEEPSEEK


def test_models_do_not_think_for_long():
    """Otherwise reasoning eats the whole answer: once the player would have got an empty text after 83 seconds."""
    broken.update({DEEPSEEK, SONNET})
    ask(player=player()); ask("scene", player())
    assert effort == {DEEPSEEK: "none", HAIKU: "none", SONNET: "low", GEMINI: "minimal"}


def test_failed_model_is_not_charged():
    broken.update({DEEPSEEK, HAIKU})
    p = player()
    assert ask(player=p).status_code >= 500
    broken.clear()
    ask(player=p)
    assert spent(p) == pytest.approx(0.00216, rel=1e-3)


def test_spend_is_kept_per_player():
    a, b = player(), player()
    ask(player=a); ask("scene", b)
    assert spent(a) == pytest.approx(0.00216, rel=1e-3)
    assert spent(b) == pytest.approx(0.032, rel=1e-3)


def test_move_without_player_is_refused():
    r = ask()
    assert r.status_code == 401 and "'user' param" in r.text and not seen, r.text


def test_wrong_key_is_refused():
    assert ask(player=player(), key="sk-wrong").status_code in (400, 401) and not seen


def test_player_over_limit_is_stopped():
    p = player()
    for _ in range(40):
        r = ask("scene", p)
        if r.status_code != 200: break
        time.sleep(1)
    assert "udget" in r.text, r.text
