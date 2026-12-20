"""Distinguish CRLF-only drift from actual changes in generated text trees."""
import argparse
import json
import os
from pathlib import Path
import re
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


def integer_field_only(left, right, prefix, token):
    # Preserve record boundaries, spacing and every byte outside the value.
    before, after = left.split("\n"), right.split("\n")
    if len(before) != len(after):
        return False
    for a, b in zip(before, after):
        if a == b:
            continue
        if not (a.startswith(prefix) and b.startswith(prefix)):
            return False
        a_hits, b_hits = list(token.finditer(a, len(prefix))), list(token.finditer(b, len(prefix)))
        if len(a_hits) != 1 or len(b_hits) != 1:
            return False
        if any(not re.fullmatch(r"-?[0-9]+", m[0].group(1)) for m in (a_hits, b_hits)):
            return False
        x, y = a_hits[0].span(1), b_hits[0].span(1)
        if a[:x[0]] != b[:y[0]] or a[x[1]:] != b[y[1]:]:
            return False
    return True


def compare(left, right, suffixes, *, integer_field=None, record_prefix=None):
    before, after = read_tree(left, suffixes), read_tree(right, suffixes)
    if not (before or after):
        raise ValueError("no matching generated files")
    changes = {"only_left": sorted(before.keys() - after.keys()),
               "only_right": sorted(after.keys() - before.keys()),
               "eol_only": [], "changed": [], "identical": 0}
    if integer_field is not None:
        token = re.compile(r"(?<![^ \t])" + re.escape(integer_field) + r"=([^ \t\r]*)")
        changes["field_only"] = []
    for key in sorted(before.keys() & after.keys()):
        a, b = read(before[key]), read(after[key])
        if a == b:
            changes["identical"] += 1
        elif a.replace("\r\n", "\n") == b.replace("\r\n", "\n"):
            changes["eol_only"].append(key)
        elif integer_field is not None and integer_field_only(a, b, record_prefix, token):
            changes["field_only"].append(key)
        else:
            changes["changed"].append(key)
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    parser.add_argument("--suffix", action="append", required=True, help="file suffix (e.g. .ts)")
    parser.add_argument("--ignore-eol-only", action="store_true")
    parser.add_argument("--integer-field", help="report changes confined to one integer key=value token per record")
    parser.add_argument("--record-prefix", help="literal prefix for records eligible for --integer-field")
    args = parser.parse_args()
    if any(not s.startswith(".") or len(s) == 1 for s in args.suffix):
        parser.error("suffixes must start with a dot")
    if ((args.integer_field is None) != (args.record_prefix is None)
            or (args.integer_field is not None and
                (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", args.integer_field)
                 or not args.record_prefix or any(c in args.record_prefix for c in "\r\n")))):
        parser.error("--integer-field and a nonempty single-line --record-prefix must be supplied together")
    try:
        results = compare(args.left, args.right, args.suffix,
                          integer_field=args.integer_field, record_prefix=args.record_prefix)
    except (OSError, UnicodeError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 2
    print(json.dumps(results, indent=2))
    meaningful = any(results[k] for k in ("only_left", "only_right", "changed")) or bool(results.get("field_only"))
    return int(meaningful or (bool(results["eol_only"]) and not args.ignore_eol_only))


if __name__ == "__main__":
    sys.exit(main())
