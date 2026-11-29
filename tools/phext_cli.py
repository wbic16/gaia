#!/usr/bin/env python3
"""phext_cli — read-only coordinate-addressed access to .phext files.

The sanctioned way to read a phext: coordinate in, scroll out.
Never grep/head/tail a .phext file; use this instead.

Commands:
  get  <file.phext> <coordinate>   print exactly that scroll's text
  toc  <file.phext>                one line per scroll: coordinate, bytes, first line
  find <file.phext> <substring>    list coordinates whose text contains the substring

Read-only. No daemon, no SQ, no writes. Python stdlib + parse_phext only.
v1 is Python because it wraps the existing verified parser; a Rust port
follows Will's tooling rule (Rust-driven, then phst).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parse_phext import parse  # noqa: E402


def die(msg):
    print(f"phext_cli: {msg}", file=sys.stderr)
    return 1


def load(path):
    if not os.path.isfile(path):
        return None, die(f"no such file: {path}")
    return parse(path), None


def cmd_get(path, coord):
    scrolls, err = load(path)
    if err is not None:
        return err
    for c, text in scrolls:
        if c == coord:
            if not text.strip():
                return die(f"scroll at {coord} in {path} is empty")
            sys.stdout.write(text)
            return 0
    return die(f"coordinate {coord} not found in {path}")


def cmd_toc(path):
    scrolls, err = load(path)
    if err is not None:
        return err
    for c, text in scrolls:
        size = len(text.encode("utf-8"))
        first = ""
        for line in text.splitlines():
            if line.strip():
                first = line.strip()
                break
        if len(first) > 70:
            first = first[:67] + "..."
        print(f"{c} | {size} B | {first}")
    return 0


def cmd_find(path, needle):
    scrolls, err = load(path)
    if err is not None:
        return err
    hits = 0
    for c, text in scrolls:
        if needle in text:
            print(c)
            hits += 1
    if hits == 0:
        return die(f"no scroll in {path} contains: {needle}")
    return 0


USAGE = "usage: phext_cli.py {get <file.phext> <coordinate> | toc <file.phext> | find <file.phext> <substring>}"


def main(argv):
    if len(argv) < 2:
        print(USAGE, file=sys.stderr)
        return 2
    cmd, args = argv[1], argv[2:]
    if cmd == "get" and len(args) == 2:
        return cmd_get(args[0], args[1])
    if cmd == "toc" and len(args) == 1:
        return cmd_toc(args[0])
    if cmd == "find" and len(args) == 2:
        return cmd_find(args[0], args[1])
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
