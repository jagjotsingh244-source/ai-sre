"""Can it reach this? Follows the code from the pages that fail to one change.

Only "no path" clears a change. So whenever it isn't sure, it says that there may be a way: a wrong "no path" would hide the guilty one.
What it can't follow, such as a change to the database's tables, is never cleared.

ponytail: it follows names, settings and database tables. Load that one page puts on another through the shared database
isn't in the code, so a note says that this wasn't looked at.
"""

import ast
import re
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache

from aisre.changes.settings_file import SETTINGS, changed_settings
from aisre.changes.shop import Shop
from aisre.foundation.forms import Answer
from aisre.foundation.refused import Refused

CAN, CANNOT, UNSURE = "can reach", "no path", "can't follow"
# What every request passes through, before and after its own page. The class is set up once, so it's followed by name only.
MOST_NAMES = 30
PAGES, PAGE_CLASS = "server.ROUTES", "server.App"
EVERY_PAGE = ("server.App.handle", "server.serve")
# What runs when the shop starts. If that crashes, no page works
AT_THE_START = {"server.<start>"}
# These never run in the live shop
NOT_RUNNING = re.compile(r"(?:tests|docs|tools|\.github)/.*|[^/]*\.md|CODEOWNERS|\.gitignore|loadgen\.py|requirements-dev\.txt")
READS = re.compile(r"\b(?:FROM|JOIN)\s+(\w+)", re.I)
WRITES = re.compile(r"\b(?:INSERT\s+(?:OR\s+\w+\s+)?INTO|UPDATE|DELETE\s+FROM|REPLACE\s+INTO)\s+(\w+)", re.I)


@dataclass
class Code:
    """One version of the shop: every named part, what it says, and which other parts it uses."""
    text: dict[str, str] = field(default_factory=dict)
    uses: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    words: dict[str, set[str]] = field(default_factory=dict)  # the fixed texts in it, such as names of settings
    pages: list[tuple[str, tuple[str, ...], str, str]] = field(default_factory=list)
    logs_as: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))  # service -> the parts that write its log lines


def _module(file: str) -> str:
    return file.removeprefix("app/").removesuffix(".py").replace("/", ".")


FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _parts(module: str, tree: ast.Module) -> dict[str, ast.AST]:
    """Every named part of a file: functions, methods, classes, fixed values and imports. The rest is <start>."""
    parts: dict[str, ast.AST] = {}
    start = []
    for part in tree.body:
        if isinstance(part, FUNCTIONS):
            parts[f"{module}.{part.name}"] = part
        elif isinstance(part, ast.ClassDef):
            methods = [inside for inside in part.body if isinstance(inside, FUNCTIONS)]
            parts |= {f"{module}.{part.name}.{method.name}": method for method in methods}
            rest = [inside for inside in part.body if inside not in methods] or [ast.Pass()]
            parts[f"{module}.{part.name}"] = ast.ClassDef(part.name, part.bases, part.keywords, rest, part.decorator_list, type_params=[])
        elif isinstance(part, ast.Import | ast.ImportFrom):
            for one in part.names:  # each name alone, so a new name in the line doesn't change the others
                alone = ast.Import([one]) if isinstance(part, ast.Import) else ast.ImportFrom(part.module, [one], part.level)
                parts[f"{module}.{one.asname or one.name.split('.')[0]}"] = alone
        elif isinstance(part, ast.Assign | ast.AnnAssign):
            targets = part.targets if isinstance(part, ast.Assign) else [part.target]
            for name in (inside.id for target in targets for inside in ast.walk(target) if isinstance(inside, ast.Name)):
                parts[f"{module}.{name}"] = part
        elif not (isinstance(part, ast.Expr) and isinstance(part.value, ast.Constant)):  # not the text at the top
            start.append(part)
    if start:
        parts[f"{module}.<start>"] = ast.Module(start, [])
    return parts


@lru_cache(maxsize=16)  # a few cases' worth. The server runs for weeks and mustn't keep them all
def _code(shop: Shop, version: str) -> Code:
    code, trees = Code(), {}
    for file, text in shop.code(version).items():
        try:
            trees[_module(file)] = ast.parse(text)
        except SyntaxError:
            raise Refused(f"{file} can't be read as code") from None
    parts = {module: _parts(module, tree) for module, tree in trees.items()}
    every = {name: part for inside in parts.values() for name, part in inside.items()}
    code.text = {name: ast.unparse(part) for name, part in every.items()}

    methods, classes = defaultdict(set), {name for name, part in every.items() if isinstance(part, ast.ClassDef)}
    for name in every:
        if name.rpartition(".")[0] in classes:
            methods[name.rpartition(".")[2]].add(name)
    makers, readers, writers = defaultdict(set), defaultdict(set), defaultdict(set)

    for module, inside in parts.items():
        meant = _imports(trees[module])
        for name, part in inside.items():
            uses = code.uses[name]
            own_class = name.rpartition(".")[0] if name.rpartition(".")[0] in classes else None
            if isinstance(part, ast.ImportFrom):
                uses |= {target for target in (meant.get(name.rpartition(".")[2]),) if target in every}
            for node in ast.walk(part):
                if isinstance(node, ast.Name):
                    uses |= {f"{module}.{node.id}"} & every.keys()
                elif isinstance(node, ast.Attribute):
                    base = node.value.id if isinstance(node.value, ast.Name) else None
                    exact = f"{own_class}.{node.attr}" if base in ("self", "cls") else f"{meant.get(base)}.{node.attr}"
                    uses |= {exact} if exact in every else methods[node.attr]
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name | ast.Attribute):
                    called = ast.unparse(node.func).split(".")
                    first = own_class if called[0] == "cls" and own_class else meant.get(called[0], f"{module}.{called[0]}")
                    made = ".".join([first, *called[1:]])
                    if made in classes:
                        makers[made].add(name)
                    if made == "log.emit" and node.args and isinstance(node.args[0], ast.Constant):
                        code.logs_as[str(node.args[0].value)].add(name)
            texts = {node.value for node in ast.walk(part) if isinstance(node, ast.Constant) and isinstance(node.value, str)}
            code.words[name] = texts
            for text in texts:
                for table in READS.findall(text):
                    readers[table.lower()].add(name)
                for table in WRITES.findall(text):
                    writers[table.lower()].add(name)

    for name in classes:
        code.uses[name] |= {f"{name}.__init__"} & every.keys()
    for name in every:  # whoever uses a method also depends on how its object was made
        home = name.rpartition(".")[0]
        if home in classes and home != PAGE_CLASS:
            code.uses[name] |= {home} | makers[home]
    for table, who in readers.items():  # what a page reads from a table was put there by somebody
        for name in who:
            code.uses[name] |= writers[table]
    routes = every.get(PAGES)
    if isinstance(routes, ast.Assign):
        try:
            code.pages = [(method, tuple(path), module, name) for method, path, module, name in ast.literal_eval(routes.value)]
        except (ValueError, TypeError):
            raise Refused("The list of pages can't be read from the code") from None
    return code


def _imports(tree: ast.Module) -> dict[str, str]:
    """What each imported name stands for: cartmod -> cart, CardDeclined -> payment.CardDeclined"""
    meant = {}
    for part in ast.walk(tree):
        if isinstance(part, ast.ImportFrom) and part.module and part.module.split(".")[0] == "app":
            before = part.module.partition(".")[2]
            meant |= {one.asname or one.name: f"{before}.{one.name}" if before else one.name for one in part.names}
    return meant


def _starts(code: Code, where: str) -> dict[str, tuple[set[str], str | None]]:
    """Where to start for "POST /checkout" or "checkout": each page with its parts, and the pool of connections it uses."""
    method, _, path = where.partition(" ")
    if path:
        asked = tuple(piece for piece in path.split("/") if piece)
        found = [page for page in code.pages if page[0] == method and len(page[1]) == len(asked)
                 and all(mine in ("*", theirs) for mine, theirs in zip(page[1], asked, strict=True))][:1]
    else:
        found = [page for page in code.pages if page[2] == where]
    if found:
        return {f"{one[0]} /{'/'.join(one[1]).replace('*', '#')}": ({f"{PAGE_CLASS}.r_{one[3]}", *EVERY_PAGE}, one[2]) for one in found}
    parts = set() if path else code.logs_as.get(where, set())  # no pages: start at whatever writes its log lines
    return {where: (parts | {f"{part.split('.')[0]}.<start>" for part in parts}, None)} if parts else {}


def _way(code: Code, starts: set[str], goals: set[str]) -> list[str] | None:
    """The shortest way from one of the starts to one of the goals."""
    came_from: dict[str, str | None] = dict.fromkeys(sorted(starts & code.text.keys()))
    line = list(came_from)
    for part in line:  # the list grows while it's read
        if part in goals:
            way = [part]
            while (before := came_from[way[-1]]) is not None:
                way.append(before)
            return way[::-1]
        for following in sorted(code.uses[part]):
            if following not in came_from:
                came_from[following] = part
                line.append(following)
    return None


def can_reach(shop: Shop, change: str, where: list[str]) -> Answer:
    """The value is "can reach", "no path" or "can't follow". where: the pages that fail, or services."""
    full, before = shop.version(change), shop.before(change)
    notes, unsure, parts, settings = [], [], set(), []
    # The page may run code from before the change, after it, or what became of it in the live version. Any way counts.
    try:
        versions = [_code(shop, version) for version in dict.fromkeys(v for v in (full, before, shop.live) if v)]
    except Refused as no:
        versions = []
        unsure.append(str(no))

    for file in shop.changed_files(full):
        if file == SETTINGS:
            try:
                settings = changed_settings(shop, full)
            except Refused as no:
                unsure.append(str(no))
        elif file.startswith("app/") and file.endswith(".py"):
            if versions:
                new, old = versions[0].text, versions[1].text if before else {}
                parts |= {name for name in new.keys() | old.keys() if name.startswith(_module(file) + ".") and new.get(name) != old.get(name)}
        elif not NOT_RUNNING.fullmatch(file):
            unsure.append(f"{file} can't be followed through the code")

    for one in settings:
        name = one["setting"]
        if not name.startswith("db.pools.") and not any(name.rpartition(".")[2] in words for code in versions for words in code.words.values()):
            unsure.append(f"No code names the setting {name}")

    rows = []
    for start in where:
        found = [(code, page, *begin) for code in versions for page, begin in _starts(code, start).items()]
        if versions and not found:
            unsure.append(f"No page and no code is known for {start}")
        for code, page, begin, pool in found:
            if page in {row["from"] for row in rows}:
                continue
            ways = [(way, way[-1]) for way in [_way(code, begin, parts)] if way]
            if not ways and pool is not None:
                ways = [(["the start of the shop", *way], way[-1]) for way in [_way(code, AT_THE_START, parts)] if way]
            for one in settings:
                name = one["setting"]
                if name.startswith("db.pools."):  # one pool of connections for each part of the shop, see app/db.py
                    ways += [([f"the connections of {pool}"], name)] if name == f"db.pools.{pool}" else []
                else:
                    readers = {part for part, words in code.words.items() if name.rpartition(".")[2] in words}
                    ways += [(way, name) for way in [_way(code, begin, readers)] if way]
            if ways:
                way, touched = min(ways, key=lambda one: len(one[0]))
                rows.append({"from": page, "path": [page, *way], "touched": touched})

    touched = sorted(parts) + [one["setting"] for one in settings]
    notes.append(f"It touched {', '.join(touched[:MOST_NAMES])}{' and more' * (len(touched) > MOST_NAMES)}" if touched else "It touched nothing that runs in the shop" if not unsure else "What it touched isn't clear")
    notes += dict.fromkeys(unsure)
    if rows:
        value = CAN
        notes.append("\"Can reach\" doesn't mean guilty. It only means that this change isn't cleared")
    elif unsure:
        value = UNSURE
        notes.append("So it isn't cleared")
    else:
        value = CANNOT
        notes.append("Followed the code, the settings and the tables. Not looked at: whether it slowed down the shared database")
    went = shop.time(full)
    return Answer(tool="can_reach", question=f"Can change {full[:7]} reach {', '.join(where)}?"[:500], file=f"shop {full}",
                  sources=["the shop's code"], fields=shop.changed_files(full), data_from=went, data_to=went, value=value,
                  total=len(rows), rows=rows[:MOST_NAMES], notes=notes)
