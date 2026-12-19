"""Distinguish CRLF-only drift from actual changes in generated text trees."""
import argparse
import json
import os
from pathlib import Path
import stat
import sys

LIMIT = 8 * 1024 * 1024


def read_tree(root, suffixes):
    def refuse_link(path):
        s = path.lstat()
        if stat.S_ISLNK(s.st_mode) or getattr(s, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024):
            raise ValueError(f"links and reparse points are outside scope: {path.name}")

    refuse_link(root)
    if not root.is_dir():
        raise ValueError("expected a directory")
    out = {}
    errors = []
    for base, dirs, files in os.walk(root, onerror=errors.append, followlinks=False):
        if ".git" in dirs:
            dirs.remove(".git")
        for name in dirs:
            refuse_link(Path(base) / name)
        for name in files:
            if any(name.endswith(suffix) for suffix in suffixes):
                path = Path(base) / name
                refuse_link(path)
                if not path.is_file():
                    raise ValueError(f"not a regular file: {name}")
                out[path.relative_to(root).as_posix()] = path
    if errors:
        raise errors[0]
    return out


def read(path):
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT or b"\0" in data:
        raise ValueError(f"file not within supported text bounds: {path.name}")
    return data.decode("utf-8")


def compare(left, right, suffixes):
    before, after = read_tree(left, suffixes), read_tree(right, suffixes)
    if not (before or after):
        raise ValueError("no matching generated files")
    changes = {"only_left": sorted(before.keys() - after.keys()),
               "only_right": sorted(after.keys() - before.keys()),
               "eol_only": [], "changed": [], "identical": 0}
    for key in sorted(before.keys() & after.keys()):
        a, b = read(before[key]), read(after[key])
        if a == b:
            changes["identical"] += 1
        elif a.replace("\r\n", "\n") == b.replace("\r\n", "\n"):
            changes["eol_only"].append(key)
        else:
            changes["changed"].append(key)
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    parser.add_argument("--suffix", action="append", required=True, help="file suffix (e.g. .ts)")
    parser.add_argument("--ignore-eol-only", action="store_true")
    args = parser.parse_args()
    if any(not s.startswith(".") or len(s) == 1 for s in args.suffix):
        parser.error("suffixes must start with a dot")
    try:
        results = compare(args.left, args.right, args.suffix)
    except (OSError, UnicodeError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 2
    print(json.dumps(results, indent=2))
    meaningful = any(results[k] for k in ("only_left", "only_right", "changed"))
    return int(meaningful or (bool(results["eol_only"]) and not args.ignore_eol_only))


if __name__ == "__main__":
    sys.exit(main())
