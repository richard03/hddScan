"""Zmapování disku: strom složek se součty velikostí podle důležitosti.

V paměti zůstávají jen složky (součty) a žebříček největších souborů; soubory jednotlivé složky se čtou znovu
z disku až při jejím otevření. Skener disk jen čte, nic nemění ani nemaže."""

import collections
import heapq
import itertools
import os
import sys
import threading
import time

import classify
from filesystem import fs

TOP_FILES = 500
WORKERS = 6
LIST_LIMIT = 2000     # kolik položek jedné složky poslat rozhraní
NESTED_DIRS = 40      # u kolika největších podsložek poslat i obsah (bloky uvnitř bloků)…
NESTED_ITEMS = 40     # …a kolik položek z každé
CLEANUP_LIMIT = 200
N = len(classify.LEVELS)


class Node:
    __slots__ = ("name", "parent", "children", "state", "sizes", "files", "dirs", "mtime", "error")

    def __init__(self, name, parent, state):
        self.name = name
        self.parent = parent
        self.state = state
        self.children = ()
        self.sizes = [0] * N   # místo na disku podle úrovní včetně (dosud přečtených) podsložek
        self.files = 0
        self.dirs = 0
        self.mtime = 0.0       # nejnovější změna souboru uvnitř
        self.error = False

    @property
    def total(self):
        return sum(self.sizes)

    @property
    def path(self):
        parts = []
        node = self
        while node:
            parts.append(node.name)
            node = node.parent
        parts.reverse()
        return os.path.join(*parts)

    def main_level(self):
        """Převládající důležitost obsahu; prázdná složka má tu, kterou určuje umístění."""
        best = max(range(N), key=self.sizes.__getitem__)
        return best if self.sizes[best] else self.state.level


def split_path(path: str):
    if sys.platform == "darwin":
        path = os.path.abspath(path)
        parts = []
        while not os.path.ismount(path):
            if os.path.dirname(path) == path:
                break
            path, name = os.path.split(path)
            parts.append(name)
        return path, parts[::-1]
    drive, rest = os.path.splitdrive(path)
    return drive + "\\", [p for p in rest.split("\\") if p]


class Scan:
    """Jeden průchod disku nebo složky. Součty složek rostou už během něj, úplné jsou po status == "done"."""

    def __init__(self, path: str):
        self.path = os.path.realpath(path) if sys.platform == "darwin" else os.path.abspath(path)
        drive, parts = split_path(self.path)
        root = classify.ROOT
        if sys.platform == "darwin":
            root = classify.MAC_ROOT if drive == "/" else classify.MAC_VOLUME
        self.root = Node(self.path, None, classify.state_for(parts, root))
        self.whole_drive = not parts
        usage = fs.disk_usage(drive) if self.whole_drive else None
        self.used = usage[0] - usage[1] if usage else 0
        self.status = "running"
        self.message = ""
        self.files = self.dirs = self.bytes = self.errors = 0
        self.current = self.path
        self.started = time.monotonic()
        self.elapsed = 0.0
        self._top = []
        self._tick = itertools.count()  # rozliší stejně velké soubory v haldě
        self._seen = set()
        self._queue = collections.deque([self.root])  # po úrovních: průběžná mapa roste rovnoměrně
        self._busy = 0
        self._cond = threading.Condition()
        self._cancel = False

    def start(self):
        threading.Thread(target=self.run, name="scan", daemon=True).start()
        return self

    def cancel(self):
        with self._cond:
            self._cancel = True
            if self.status == "running":  # nečekat na vlákna, čtení jedné složky může trvat i sekundy
                self.status = "cancelled"
            self._cond.notify_all()

    def run(self):
        try:
            threads = [threading.Thread(target=self._worker, name=f"scan-{i}", daemon=True) for i in range(WORKERS)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self._seen = set()
            if self.message:
                self.status = "error"
            elif self._cancel:
                self.status = "cancelled"
            elif self.root.error:
                self.message = "Složku nelze přečíst. Zkontrolujte, že existuje a máte k ní přístup."
                self.status = "error"
            else:
                self.elapsed = time.monotonic() - self.started
                self.status = "done"
        except Exception as e:
            self.message = f"Skenování selhalo: {e}"
            self.status = "error"

    def _worker(self):
        while True:
            with self._cond:
                while not self._queue and self._busy and not self._cancel:
                    self._cond.wait()
                if self._cancel or not self._queue:
                    self._cond.notify_all()
                    return
                node = self._queue.popleft()
                self._busy += 1
            children = ()
            try:
                children = self._read(node)
            except Exception as e:  # chyba programu, ne disku: neukázat neúplný výsledek jako hotový
                with self._cond:
                    self.message = f"Skenování selhalo: {e}"
                    self._cancel = True
            finally:
                with self._cond:
                    self._queue.extend(children)
                    self._busy -= 1
                    self._cond.notify_all()

    def _read(self, node):
        path = node.path
        try:
            entries = fs.list_dir(path)
        except OSError:
            node.error = True
            with self._cond:
                self.errors += 1
                self.dirs += 1
            return ()
        state, sizes, seen = node.state, [0] * N, self._seen
        children, big = [], []
        count, newest, total = 0, 0.0, 0
        threshold = self._top[0][0] if len(self._top) >= TOP_FILES else 0
        for e in entries:
            if e.is_dir:
                if not e.is_link:  # cíl odkazu se započítá na svém skutečném místě
                    children.append(Node(e.name, node, classify.step(state, e.name)))
                continue
            count += 1
            newest = max(newest, e.mtime)
            alloc = e.alloc
            if not alloc:
                continue
            if e.file_id:
                with self._cond:
                    if e.file_id in seen:
                        continue
                    seen.add(e.file_id)
            level = classify.file_level(state, e.name)[0]
            sizes[level] += alloc
            total += alloc
            if alloc > threshold:
                big.append((alloc, e.name, e.size, e.mtime, level))
        with self._cond:
            node.children = children
            self._add(node, sizes, count, len(children), newest)
            self.files += count
            self.dirs += 1
            self.bytes += total
            self.current = path
            for alloc, name, size, mtime, level in big:
                item = (alloc, next(self._tick), node, name, size, mtime, level)
                if len(self._top) < TOP_FILES:
                    heapq.heappush(self._top, item)
                elif alloc > self._top[0][0]:
                    heapq.heapreplace(self._top, item)
        return children

    @staticmethod
    def _add(node, sizes, files, dirs, mtime):
        """Přičte obsah právě přečtené složky k ní i ke všem nadřazeným, součty tak platí už během skenování.
        Volat se zámkem _cond."""
        added = [(i, v) for i, v in enumerate(sizes) if v]
        while node:
            for i, v in added:
                node.sizes[i] += v
            node.files += files
            node.dirs += dirs
            if mtime > node.mtime:
                node.mtime = mtime
            node = node.parent

    # ---------------------------------------------------------------- dotazy na výsledek

    def progress(self):
        done = self.status != "running"
        out = {"status": self.status, "message": self.message, "path": self.path, "files": self.files,
               "dirs": self.dirs, "bytes": self.bytes, "errors": self.errors, "used": self.used,
               "current": self.current, "elapsed": self.elapsed if done else time.monotonic() - self.started,
               "root": self._dir_json(self.root)}
        return out

    def find(self, path: str):
        """Složka stromu podle cesty, None = není ve výsledku."""
        if not os.path.isabs(path):
            return None
        path = os.path.normcase(os.path.abspath(path))
        root = os.path.normcase(self.path)
        if path == root:
            return self.root
        base = os.path.join(root, "")
        if not path.startswith(base):
            return None
        node = self.root
        for part in path[len(base):].split(os.sep):
            node = next((c for c in node.children if os.path.normcase(c.name) == part), None)
            if node is None:
                return None
        return node

    @staticmethod
    def _dir_json(node, level=None):
        return {"type": "dir", "name": node.name, "path": node.path,
                "size": node.total if level is None else node.sizes[level], "sizes": node.sizes,
                "level": classify.LEVELS[node.main_level() if level is None else level], "reason": node.state.reason,
                "own_level": classify.LEVELS[node.state.level],
                "files": node.files, "dirs": node.dirs, "mtime": node.mtime, "error": node.error}

    @staticmethod
    def _file_json(path, name, size, alloc, mtime, level, reason):
        return {"type": "file", "name": name, "path": path, "size": alloc, "logical": size, "mtime": mtime,
                "level": classify.LEVELS[level], "reason": reason}

    def _items(self, node, level):
        """[(velikost, Node nebo (Entry, úroveň, důvod))] od největší a zda obsah nešel přečíst."""
        items = [(c.total if level is None else c.sizes[level], c) for c in node.children]
        error = node.error
        try:
            for e in fs.list_dir(node.path):
                if e.is_dir:
                    continue
                lv, reason = classify.file_level(node.state, e.name)
                if level is None or lv == level:
                    items.append((e.alloc, (e, lv, reason)))
        except OSError:
            error = True
        if level is not None:
            items = [i for i in items if i[0]]
        items.sort(key=lambda i: i[0], reverse=True)
        return items, error

    def _listing(self, node, level, limit):
        items, error = self._items(node, level)
        base, shown = node.path, []
        for _, it in items[:limit]:
            if isinstance(it, Node):
                shown.append(self._dir_json(it, level))
            else:
                e, lv, reason = it
                shown.append(self._file_json(os.path.join(base, e.name), e.name, e.size, e.alloc, e.mtime, lv, reason))
        rest = items[limit:]
        return {"items": shown, "rest_count": len(rest), "rest_size": sum(i[0] for i in rest), "error": error}

    def children(self, path: str, level=None):
        """Podsložky a soubory složky od největší, u největších podsložek i jejich obsah.
        level = počítat jen danou důležitost."""
        node = self.find(path)
        if node is None:
            return None
        out = self._listing(node, level, LIST_LIMIT)
        out["self"] = self._dir_json(node, level)
        by_name = {c.name: c for c in node.children}
        for j in [i for i in out["items"] if i["type"] == "dir" and i["size"]][:NESTED_DIRS]:
            j["inner"] = self._listing(by_name[j["name"]], level, NESTED_ITEMS)
        return out

    def top_files(self, level=None):
        out = []
        for alloc, _, node, name, size, mtime, lv in sorted(self._top, key=lambda i: i[:2], reverse=True):
            if level is None or lv == level:
                reason = classify.file_level(node.state, name)[1]
                out.append(self._file_json(os.path.join(node.path, name), name, size, alloc, mtime, lv, reason))
        return out

    def cleanup(self):
        """Největší celé složky, které lze obvykle smazat nebo stojí za kontrolu (vždy jen nejvyšší z nich)."""
        found, stack = [], [self.root]
        while stack:
            node = stack.pop()
            if node.state.level in (classify.TEMP, classify.REVIEW):
                if node.total:
                    found.append(node)
                if node.state.level == classify.TEMP:
                    continue
            stack.extend(node.children)
        found.sort(key=lambda n: n.total, reverse=True)
        # ve Stažených apod. ukázat jen horní složku, vnořené jen když jsou postradatelné
        out = [n for n in found if n.state.level == classify.TEMP
               or not (n.parent and n.parent.state.level == classify.REVIEW)]
        return [{**self._dir_json(n), "level": classify.LEVELS[n.state.level]} for n in out[:CLEANUP_LIMIT]]
