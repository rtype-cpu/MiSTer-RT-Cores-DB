#!/usr/bin/env python3
"""Builds the two download lists: db.json (the main list) and issues.json (games with known issues).

.github/issues.csv decides: mra = game file name, list = "issues" (only in the second list) or "broken"
(in neither list), reason. A game that isn't named there is in the main list.
A core goes into every list that has a game for it.

The database itself is made by build_db.py of DB-Template_MiSTer. This script splits the result before it
is tested and pushed, so both lists always change in the same commit.
usage: build_lists.py PATH_OF_BUILD_DB_PY [--dry-run]"""
import csv
import importlib.util
import json
import os
import re
import sys

CSV = ".github/issues.csv"
SECOND_ID = "rtype-cpu/MiSTer-RT-Cores-DB-Issues"


def split(repo="."):
    with open(os.path.join(repo, "db.json"), encoding="utf-8") as f:
        db = json.load(f)
    files = db["files"]
    with open(os.path.join(repo, CSV), encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    lists = {r["mra"]: r["list"] for r in rows}
    if len(lists) != len(rows):
        sys.exit("issues.csv names a game twice")
    if set(lists.values()) - {"issues", "broken"}:
        sys.exit("issues.csv: the list must be issues or broken")
    games = [f for f in files if f.lower().endswith(".mra")]
    cores = {f for f in files if f.lower().endswith(".rbf")}
    unknown = set(lists) - {os.path.basename(g) for g in games}
    if unknown:
        sys.exit(f"issues.csv names games that don't exist: {sorted(unknown)}")

    def core_of(game):
        with open(os.path.join(repo, game), encoding="utf-8", errors="replace") as f:
            name = re.search(r"<rbf>\s*(.*?)\s*</rbf>", f.read())[1].lower()
        found = [c for c in cores if re.fullmatch(re.escape(name) + r"(_\d{8}\w*)?\.rbf", os.path.basename(c).lower())]
        if len(found) != 1:
            sys.exit(f"{game}: {len(found)} core files for {name}")
        return found[0]

    keep = {"main": set(files) - set(games) - cores, "issues": set(), "broken": set()}
    for game in games:
        keep[lists.get(os.path.basename(game), "main")].update((game, core_of(game)))
    for name in ("main", "issues"):
        folders = set()
        for path in keep[name]:
            while "/" in path:
                path = path.rsplit("/", 1)[0]
                folders.add(path)
        part = dict(db, files={f: v for f, v in files.items() if f in keep[name]},
                    folders={f: v for f, v in db["folders"].items() if f in folders})
        if name == "issues":
            part["db_id"] = SECOND_ID
            if "db_url" in part:
                part["db_url"] = part["db_url"].replace("db.json.zip", "issues.json.zip")
        with open(os.path.join(repo, "db.json" if name == "main" else "issues.json"), "w", encoding="utf-8") as f:
            json.dump(part, f, ensure_ascii=False)
        print(f"{name}: {sum(f in keep[name] for f in games)} games, {len(keep[name] & cores)} cores", flush=True)
    print("in neither list:", sorted(m for m, k in lists.items() if k == "broken"),
          "cores without a game:", sorted(cores - keep["main"] - keep["issues"]), flush=True)


def main():
    spec = importlib.util.spec_from_file_location("build_db", sys.argv[1])
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    # Both must exist under these names, or a changed template would push an unsplit list.
    test, drop_in = build.passes_db_tests, build.create_drop_in_database_files

    def test_both(db_id):
        split()
        if not test(db_id):
            return False
        os.rename("db.json", "main.json")
        os.rename("issues.json", "db.json")
        ok = test(SECOND_ID)
        os.rename("db.json", "issues.json")
        os.rename("main.json", "db.json")
        return ok

    def drop_in_both(db_id, db_url):
        build.run(["zip", "issues.json.zip", "issues.json"])
        return ["issues.json.zip", *drop_in(db_id, db_url),
                *drop_in(SECOND_ID, db_url.replace("db.json.zip", "issues.json.zip"))]

    build.passes_db_tests, build.create_drop_in_database_files = test_both, drop_in_both
    sys.argv = sys.argv[1:]
    build.main()


if __name__ == "__main__":
    main()
