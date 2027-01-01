"""What characters remember: the store and search of Klava Mind, without Hermes. Every player has a separate memory in every world."""
import sys
from pathlib import Path
from types import ModuleType

HOME = Path.home() / ".wunder-tunnel/klava-mind"
package = sys.modules.setdefault("klava_mind", ModuleType("klava_mind"))   # the plugin itself wants Hermes, we only need its parts
package.__path__ = [str(HOME / "code")]
from klava_mind.embed import Embedder      # noqa: E402
from klava_mind.search import Searcher     # noqa: E402
from klava_mind.store import Store, view   # noqa: E402

EMBEDDER = Embedder(HOME / "model")
BONDS = "Обещаю, клянусь, даю слово. Меня зовут, моё имя. I promise, I swear, my name is."   # characters always remember this


class Memory:
    def __init__(self, path):
        EMBEDDER.load()
        self.store = Store(path)
        self.searcher = Searcher(self.store, EMBEDDER)

    def add(self, player, play, said, scene):
        with self.store.visit() as store:
            turn = store.add(player, play, f"{said}\n{scene}")
            store.embed_pending(EMBEDDER)
            return turn

    def forget(self, player, turns=None):
        """Erase for good: these turns, or everything about this player in this world."""
        with self.store.visit() as store:
            if turns is None: turns = [i for i, in store.con().execute("select id from turns where person=?", (player,))]
            store.hide(player, turns); store.erase(turns)

    def recall(self, player, query, recent, undone=()):
        """Up to five past turns for this one: on the same subject, and promises and names. ``recent``: scenes the model sees anyway; ``undone``: turns the player went back from."""
        with self.store.visit() as store:
            found = {h.id: h for q, k in ((BONDS, 2), (query, 3 + len(recent) + len(undone))) for h in self.searcher.search(q, player, k)}
            texts = store.texts(player, list(found))
        fresh = [i for i in found if i not in undone and not any(scene in texts[i] for scene in recent)][:5]
        return [f"[{found[i].at[:10]}] {view(texts[i], 420, 120)}" for i in sorted(fresh)]

    def met(self, player):
        with self.store.visit() as store: return player in store.people()
