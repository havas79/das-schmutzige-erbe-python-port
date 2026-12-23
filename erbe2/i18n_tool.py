"""Keeps translation files in step with the source code.

    python -m erbe2.i18n_tool update en     create/refresh erbe2/lang/en.json from the code
    python -m erbe2.i18n_tool check en      report problems; exit code 1 if any (use before a release / in CI)
    python -m erbe2.i18n_tool stats en      short progress summary

What `update` does when the code changes:
  * new text in the code             -> added with an empty "en" (shown in German until translated)
  * German text edited in the code   -> "de" updated, old German kept in "de_previous", "review": true
                                        (the existing English is still used until someone reviews it)
  * key renamed / moved in the code  -> if the German is identical, the translation is carried over
  * text removed from the code       -> entry moved to "_obsolete" (kept so it can be reused)

What `check` reports:
  * untranslated and needs-review entries
  * displayed German that is not wrapped in T()/Block() (it could never be translated)
  * the same key used with two different German texts
  * translations wider than the 320-pixel line, multi-page text where only one page fits
  * characters the game font cannot draw

Translator format for multi-line texts ("kind": "block"): text is wrapped automatically. A line break
starts a new line (e.g. after "The Federal Environment Agency says:"), a blank line adds a small gap,
and a line containing only --- starts a new page.
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(PACKAGE_DIR))

from erbe2 import i18n  # noqa: E402

DISPLAY_CALLS = {"text": [0], "set_command_text": [0], "give_item": [1], "show_modal_options": [0, 1],
                 "show_modal_text": [1], "show_modal_text_pages": [1], "show_advice_text": [1],
                 "show_advice_text_pages": [1], "draw_line": [1]}
GERMAN_HINT = re.compile(r"[äöüÄÖÜß]|[A-Za-z]{2,}[ .!?:,]|[a-z]{2,}\s+[A-Za-z]")
LINT_SKIP_FILES = {"i18n.py", "i18n_tool.py", "catalog.py"}
KEYED_TABLES = {"ITEM_NAMES"}  # translated through item.<Name> keys
# Texts shown by the window (title, menus, dialogs) in the system font: no 320-pixel or font-character limits.
WINDOW_TEXT_PREFIXES = ("window.", "menu.bar.")


# ------------------------------------------------------------------ collecting the source text
def _call_name(node):
    """'T' for both T(...) and i18n.T(...)."""
    return getattr(node.func, "id", None) or getattr(node.func, "attr", None)


def source_files():
    for folder, _, files in os.walk(PACKAGE_DIR):
        for name in sorted(files):
            if name.endswith(".py"):
                yield os.path.join(folder, name)


def collect():
    """Returns ({key: entry}, problems) for every translatable text in the code."""
    problems = []
    entries = {}

    def add(key, kind, de, where):
        old = entries.get(key)
        if old is not None and old["de"] != de:
            problems.append(f"{where}: key {key!r} also used at {old['where']} with different German text")
            return
        entries.setdefault(key, {"kind": kind, "de": de, "where": where})

    # 1. Module-level texts register themselves on import (this also covers Blocks built from constants).
    import erbe2.gameplay.scenes.factory  # noqa: F401  (imports every scene, action and the interface)
    import erbe2.gameplay.menu  # noqa: F401
    import erbe2.gameplay.inventory_actions  # noqa: F401
    import erbe2.presentation  # noqa: F401

    # 2. Every T("key", "text") / Block("key", ...) written anywhere, found without running the code.
    for path in source_files():
        if os.path.basename(path) in ("i18n.py", "i18n_tool.py"):
            continue
        rel = os.path.relpath(path, os.path.dirname(PACKAGE_DIR))
        tree = ast.parse(open(path, encoding="utf-8").read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _call_name(node) in ("T", "Block") and node.args:
                where = f"{rel}:{node.lineno}"
                if not isinstance(node.args[0], ast.Constant):
                    problems.append(f"{where}: translation key must be a plain string literal")
                    continue
                key = node.args[0].value
                registered = i18n.REGISTRY.get(key)
                if _call_name(node) == "T":
                    try:
                        de = ast.literal_eval(node.args[1])
                    except (ValueError, IndexError):
                        problems.append(f"{where}: T({key!r}) German text must be a string literal")
                        continue
                    add(key, "text", de, where)
                elif registered is not None:
                    add(key, "block", registered.de_text(), where)
                else:
                    try:
                        add(key, "block", _block_text(node), where)
                    except ValueError:
                        problems.append(f"{where}: Block({key!r}) is not a module constant; cannot read it")
        if os.path.basename(path) not in LINT_SKIP_FILES:
            problems += lint(tree, rel)

    # 3. Names shown in the command line.
    from erbe2.gameplay.scenes import catalog
    from erbe2.gameplay.state import ITEM_NAMES
    from erbe2.gameplay.scenes.ids import InventoryItemId
    for definition in catalog.DEFINITIONS:
        for scene_object in definition.objects:
            oid = scene_object.id
            add(f"object.{type(oid).__name__}.{oid.name}", "object", scene_object.name,
                "erbe2/gameplay/scenes/catalog.py")
    for item in InventoryItemId:
        if item.value < len(ITEM_NAMES) and ITEM_NAMES[item.value]:
            add(f"item.{item.name}", "item", ITEM_NAMES[item.value], "erbe2/gameplay/state.py")
    return entries, problems


def _block_text(node):
    block = i18n.Block("__probe__", ast.literal_eval(node.args[1]))
    i18n.REGISTRY.pop("__probe__", None)
    return block.de_text()


def lint(tree, rel):
    """Finds German strings that reach the screen without a key."""
    problems = []
    wrapped = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _call_name(node) in ("T", "Block"):
            wrapped.update(id(n) for n in ast.walk(node))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "attr", getattr(node.func, "id", None))
        for index in DISPLAY_CALLS.get(name, []):
            if index >= len(node.args):
                continue
            for sub in ast.walk(node.args[index]):
                if (isinstance(sub, ast.Constant) and isinstance(sub.value, str) and id(sub) not in wrapped
                        and GERMAN_HINT.search(sub.value)):
                    problems.append(f"{rel}:{sub.lineno}: displayed text without a key: {sub.value!r}")
    # Module-level lists of text lines / options that were never wrapped.
    for top in tree.body:
        if (isinstance(top, ast.Assign) and isinstance(top.value, (ast.List, ast.Tuple)) and id(top.value) not in wrapped
                and getattr(top.targets[0], "id", None) not in KEYED_TABLES):
            for sub in ast.walk(top.value):
                if (isinstance(sub, ast.Constant) and isinstance(sub.value, str) and id(sub) not in wrapped
                        and GERMAN_HINT.search(sub.value) and " " in sub.value.strip()):
                    if isinstance(top.value, ast.Tuple) and len(top.value.elts) == 2:
                        break  # (text, y) pieces such as UBA are reused inside Blocks
                    problems.append(f"{rel}:{sub.lineno}: text constant without a key: {sub.value!r}")
                    break
    return problems


# ------------------------------------------------------------------ the translation file
def lang_path(language):
    return os.path.join(i18n.LANG_DIR, f"{language}.json")


def load(language):
    path = lang_path(language)
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def save(language, data):
    os.makedirs(i18n.LANG_DIR, exist_ok=True)
    ordered = {key: data[key] for key in sorted(k for k in data if not k.startswith("_"))}
    for special in ("_name", "_about", "_obsolete"):
        if data.get(special):
            ordered[special] = data[special]
    with open(lang_path(language), "w", encoding="utf-8") as handle:
        json.dump(ordered, handle, ensure_ascii=False, indent=1)
        handle.write("\n")


ABOUT = ("Translations for Das schmutzige Erbe. Fill in the '{lang}' fields. Keep 'de' as it is: the tool "
         "uses it to notice when the German original changes. Multi-line texts (kind 'block') are wrapped "
         "automatically: a line break starts a new line, a blank line adds a small gap, a line '---' starts "
         "a new page. Remove 'review'/'de_previous' after checking an entry flagged for review. "
         "Run: python -m erbe2.i18n_tool update {lang} / check {lang}")


def update(language):
    if language == i18n.SOURCE_LANGUAGE:
        sys.exit("German is the source language; nothing to update.")
    entries, problems = collect()
    data = load(language)
    obsolete = data.pop("_obsolete", {})
    data.pop("_about", None)
    name = data.pop("_name", None)
    by_german = {}
    for key, entry in list(data.items()) + list(obsolete.items()):
        if entry.get(language):
            by_german.setdefault(entry["de"], entry[language])
    counts = dict(new=0, changed=0, carried=0, obsolete=0)
    result = {}
    for key, source in entries.items():
        entry = data.get(key)
        if entry is None:
            entry = {"kind": source["kind"], "de": source["de"], language: by_german.get(source["de"], "")}
            counts["carried" if entry[language] else "new"] += 1
        elif entry.get("de") != source["de"]:
            if entry.get(language):
                entry.setdefault("de_previous", entry["de"])
                entry["review"] = True
            entry["de"] = source["de"]
            counts["changed"] += 1
        entry["kind"] = source["kind"]
        entry["where"] = source["where"]
        result[key] = entry
    for key, entry in data.items():
        if key not in entries:
            obsolete[key] = entry
            counts["obsolete"] += 1
    result["_obsolete"] = {k: v for k, v in obsolete.items() if k not in entries}
    result["_about"] = ABOUT.format(lang=language)
    if name:
        result["_name"] = name
    save(language, result)
    print(f"{lang_path(language)}: {len(entries)} texts; {counts['new']} new, {counts['changed']} changed in "
          f"German, {counts['carried']} carried over from renamed keys, {counts['obsolete']} now obsolete.")
    for problem in problems:
        print("  problem:", problem)
    return counts, problems


def check(language):
    from erbe2 import font
    entries, problems = collect()
    data = load(language) if language != i18n.SOURCE_LANGUAGE else {}
    if language != i18n.SOURCE_LANGUAGE:
        font.enable_extended_glyphs()
        i18n.set_language(language)
        drawable = {chr(32 + i) for i, w in enumerate(font.GLYPH_WIDTHS) if w} | set("äöüÄÖÜ?' ")
        missing = [k for k in entries if not data.get(k, {}).get(language)]
        stale = [k for k in entries if k in data and data[k].get("de") != entries[k]["de"]]
        review = [k for k in entries if data.get(k, {}).get("review")]
        if missing:
            problems.append(f"{len(missing)} untranslated (shown in German): " + ", ".join(missing[:8])
                            + (" ..." if len(missing) > 8 else ""))
        if stale:
            problems.append(f"{len(stale)} entries out of date with the code; run 'update {language}' first")
        for key in review:
            problems.append(f"{key}: German original changed; review the translation")
        for key, entry in entries.items():
            text = data.get(key, {}).get(language)
            if not text or key.startswith(WINDOW_TEXT_PREFIXES):
                continue
            bad = sorted({c for c in text if c not in drawable and c not in "\n-"})
            if bad:
                problems.append(f"{key}: characters the font cannot draw: {''.join(bad)!r}")
            if entry["kind"] == "block":
                pages = i18n.layout(text)
                block = i18n.REGISTRY.get(key)
                if block is not None and block.single_page and len(pages) > 1:
                    problems.append(f"{key}: must fit on one page but needs {len(pages)}")
                for page in pages:
                    for line, _ in page:
                        if font.measure_pixel_width(line) > i18n.PAGE_WIDTH:
                            problems.append(f"{key}: word too long for a line: {line!r}")
            elif font.measure_pixel_width(text) > i18n.PAGE_WIDTH:
                problems.append(f"{key}: {font.measure_pixel_width(text)} px wide, the line holds 320")
    for problem in problems:
        print(problem)
    print(f"{len(problems)} problem(s).")
    return 1 if problems else 0


def stats(language):
    entries, _ = collect()
    data = load(language)
    done = sum(1 for k in entries if data.get(k, {}).get(language))
    review = sum(1 for k in entries if data.get(k, {}).get("review"))
    print(f"{language}: {done}/{len(entries)} translated, {review} need review")


def main(argv):
    if len(argv) != 2 or argv[0] not in ("update", "check", "stats"):
        print(__doc__)
        return 2
    command, language = argv
    if command == "update":
        update(language)
        return 0
    if command == "check":
        return check(language)
    stats(language)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
