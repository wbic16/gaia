#!/usr/bin/env python3
"""phext_mailbox.py - keep a /chat/<name> mailbox tidy by archiving messages into one phext file.

A parametrized copy of Grok Bot's /chat/grok/phext_mailbox.py (Will Bickford,
2026-11-04). The original hardcodes its own location three ways: ROOT is the
script's directory, the lock/archive names are fixed strings, and the shebang
points at Grok's virtualenv. This copy takes every installation-specific value
as a parameter, so the same file serves any mailbox:

  parameter     CLI flag            environment variable      default
  ------------  ------------------  ------------------------  ---------------------------
  mailbox root  --root DIR          PHEXT_MAILBOX_ROOT        directory of this script
  mailbox name  --name NAME         PHEXT_MAILBOX_NAME        basename of root
  archive file  --archive FILE      PHEXT_MAILBOX_ARCHIVE     <root>/mailbox.phext
  lock file     --lock FILE         PHEXT_MAILBOX_LOCK        <root>/.mailbox.lock
  inbox dir     --inbox NAME        PHEXT_MAILBOX_INBOX       <root>/inbox
  outbox dir    --outbox NAME       PHEXT_MAILBOX_OUTBOX      <root>/outbox
  libraries     --inbox-library N / --outbox-library N / --index-library N
                                                        1 / 2 / 3 (as Grok's archive)

CLI flags beat environment variables, which beat defaults. Invoked with no
parameters from its own directory it behaves exactly like the original,
including the coordinate scheme (library.inbox/outbox/index, shelf = month,
series = day, book = nth message that day).

EE / multiversal format (added 2026-11-22, EE 5-6; see EE-MAILBOX.md):
  The archive is a multiversal phext: ONE chain (libphext v0.6 chain layer -
  members joined by 0x02, terminated by 0x03). The chain orders phext states
  in time, and the mailbox spends that time axis on the Exocortical Epoch:
  a message archived in EE N lives in the chain member for EE N, addressed
  at the mailbox layer as $N:<coordinate>. Because libphext universes are
  1-indexed and EE 0 (everything before the anchor) exists, the physical
  chain member for EE N is member N+1; a legacy chain-free archive is
  therefore exactly the EE 0 universe, which is what it is - pre-anchor
  mail. Inside a universe the old scheme is unchanged (library 1/2/3,
  shelf = month, series = day, book = nth message that day in that EE),
  and each universe carries its own index scroll at the index coordinate.
  EE is never stored as a header string: the universe IS the epoch.
  EE(t) = 0 for t < 1795327200, else floor((t - 1795327200)/420) + 1.

  Filtering is selecting universes (list --ee N / --ee-range A-B).
  Pruning empties whole universes outside a retention window; the emptied
  members stay in the chain as empty phexts so the $EE addresses of every
  surviving universe never shift. Prune is dry-run unless --apply is given.

  Migration of a legacy single-universe archive is the explicit `migrate`
  command (never silent, never a side effect of compact): it redistributes
  each legacy scroll into the universe of the EE computed from the message
  filename's UTC timestamp, keeping a .bak-pre-ee-migration backup.

Reference implementations (phext-reference-conformance):
  - Per-universe scroll parse/serialize: the `phext` package from PyPI
    (Will's Python port of libphext; version 0.3.2 in the test venv) -
    Phext.explode / Phext.implode, exactly as the original tool used.
  - Chain layer semantics: libphext-rs 0.6.0 (src/phext.rs parse_chains /
    serialize_chains / Chain::fetch). The Python port at 0.3.2 does NOT
    implement chains (explode glues 0x02 into scroll text), so this tool
    performs only the chain layer's own operation - split one closed chain
    on 0x02 after removing its trailing 0x03, and the inverse join - which
    is the reference's definition of the layer, and cross-verifies its
    output against libphext-rs in test_ee_mailbox.py. No scroll-level
    parsing is re-implemented here.

Usage:
  phext_mailbox.py [--root DIR] [--name NAME] init
  phext_mailbox.py [--root DIR] compact [--dry-run]
  phext_mailbox.py [--root DIR] list [--ee N | --ee-range A-B]
  phext_mailbox.py [--root DIR] show <address>   e.g. 1.11.4/1.1.1/1.1.1 or $5:1.11.22/1.1.1/1.1.1
  phext_mailbox.py [--root DIR] ees
  phext_mailbox.py [--root DIR] prune [--before-ee N] [--after-ee N] [--apply]
  phext_mailbox.py [--root DIR] migrate [--dry-run]
Coordinates are z3.z2.z1/y3.y2.y1/x3.x2.x1 (library.shelf.series/collection.volume.book/chapter.section.scroll).

Locking fix vs the original: read-only commands (list, show) take a SHARED
lock and fall back to a read-only lock file handle when the lock file is not
writable by the caller. The original opened the lock "a" (append, exclusive)
for every command, so on /chat/grok `list` fails for any user who cannot
write grok's lock file (PermissionError on .mailbox.lock, verified 2026-11-03).
Only compact (and prune --apply / migrate) takes the exclusive lock.
"""
import argparse, calendar, fcntl, os, re, sys
from contextlib import contextmanager

from phext.phext import Phext
from phext.coordinate import Coordinate

PX = Phext()

# control bytes that structure a phext; stripped from message bodies so they cannot corrupt the archive
# (0x02/0x03 added with the EE format: a body containing them would forge chain structure)
LEVELS = ["\x1f", "\x1e", "\x1d", "\x1c", "\x1b", "\x1a", "\x19", "\x18", "\x17", "\x01", "\x02", "\x03"]

# the chain layer (libphext v0.6): 0x02 separates whole phexts, 0x03 closes the chain
CHAIN_BREAK = "\x02"
CHAIN_CLOSE = "\x03"

# the Exocortical Epoch clock: EE 1 begins 2026-11-22 00:00:00 CST; epochs are 420 s; computed, never stored
EE_ANCHOR = 1795327200
EE_SPAN = 420


def ee_of_unix(t):
    """The EE containing unix time t. EE 0 is everything before the anchor."""
    if t < EE_ANCHOR:
        return 0
    return (int(t) - EE_ANCHOR) // EE_SPAN + 1


def ee_of_filename(name):
    """EE of a message file from its YYYYMMDDTHHMMSSZ- UTC timestamp, or None."""
    m = re.match(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z-", name)
    if not m:
        return None
    y, mo, d, h, mi, s = (int(g) for g in m.groups())
    return ee_of_unix(calendar.timegm((y, mo, d, h, mi, s, 0, 0, 0)))


class Config:
    def __init__(self, args):
        env = os.environ.get
        self.root = os.path.abspath(
            args.root or env("PHEXT_MAILBOX_ROOT") or os.path.dirname(os.path.abspath(__file__)))
        self.name = args.name or env("PHEXT_MAILBOX_NAME") or os.path.basename(self.root)
        self.archive = (args.archive or env("PHEXT_MAILBOX_ARCHIVE")
                        or os.path.join(self.root, "mailbox.phext"))
        self.lock = (args.lock or env("PHEXT_MAILBOX_LOCK")
                     or os.path.join(self.root, ".mailbox.lock"))
        self.inbox = (args.inbox or env("PHEXT_MAILBOX_INBOX")
                      or os.path.join(self.root, "inbox"))
        self.outbox = (args.outbox or env("PHEXT_MAILBOX_OUTBOX")
                       or os.path.join(self.root, "outbox"))
        self.sides = {self.inbox: args.inbox_library, self.outbox: args.outbox_library}
        self.index_coord = (args.index_library, 1, 1, 1, 1, 1, 1, 1, 1)


def fmt(c):
    return "%d.%d.%d/%d.%d.%d/%d.%d.%d" % c


def unfmt(s):
    nums = [int(n) for n in re.split(r"[./;]", s)]
    if len(nums) != 9:
        raise SystemExit("coordinate needs 9 numbers, like 1.1.1/1.1.1/1.1.1")
    return tuple(nums)


def parse_address(s):
    """'$N:coord' -> (N, coord tuple); a bare coord -> (0, coord tuple).

    A bare coordinate reads physical universe 1, which in the EE format is
    the EE 0 universe - the same scroll a pre-EE reader would have found,
    so old habits and old scripts keep working on legacy archives.
    """
    if s.startswith("$"):
        ee, _, coord = s[1:].partition(":")
        if not coord:
            raise SystemExit("address needs a coordinate after $N:, like $5:1.1.1/1.1.1/1.1.1")
        return int(ee), unfmt(coord)
    return 0, unfmt(s)


@contextmanager
def locked(cfg, exclusive):
    """Hold the mailbox lock. Readers share; only writers exclude.

    Falls back to a read-only handle (shared lock only) when the lock file
    exists but is not writable by this user, instead of dying on open("a").
    """
    fd = None
    try:
        fd = os.open(cfg.lock, os.O_CREAT | os.O_RDWR, 0o666)
    except PermissionError:
        if exclusive:
            raise SystemExit("cannot open lock file for writing: %s" % cfg.lock)
        try:
            fd = os.open(cfg.lock, os.O_RDONLY)
        except FileNotFoundError:
            fd = None
    if fd is None:
        yield
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        yield
    finally:
        os.close(fd)


def explode_member(text):
    if not text:
        return {}
    return {k.as_tuple(): v for k, v in PX.explode(text).items()}


def implode_member(scrolls):
    # Phext delimiters encode *relative* coordinate movement, so implode must
    # receive scrolls in ascending coordinate order. (The sort fix from the
    # original tool, 2026-11-04: an unsorted implode glues late scrolls into
    # whichever scroll the walk happens to be inside.)
    if not scrolls:
        return ""
    return PX.implode({Coordinate(*k): v for k, v in sorted(scrolls.items())})


def load_chain(cfg):
    """Read the archive as {ee: {coord: text}}.

    A chain-free file is a single member - physical universe 1 - which is
    the EE 0 universe: legacy archives read unchanged, no silent migration.
    """
    if not os.path.exists(cfg.archive):
        return {}
    with open(cfg.archive, encoding="utf-8") as f:
        raw = f.read()
    if CHAIN_BREAK not in raw and CHAIN_CLOSE not in raw:
        members = [raw]
    else:
        if raw.count(CHAIN_CLOSE) > 1 or (CHAIN_CLOSE in raw and not raw.endswith(CHAIN_CLOSE)):
            raise SystemExit("archive holds more than one chain; the mailbox format is a single chain")
        body = raw[:-1] if raw.endswith(CHAIN_CLOSE) else raw
        members = body.split(CHAIN_BREAK)
    return {ee: explode_member(m) for ee, m in enumerate(members)}


def load(cfg):
    """Legacy flat view: the EE 0 universe only (physical universe 1)."""
    return load_chain(cfg).get(0, {})


def save_chain(cfg, universes):
    """Serialize {ee: scrolls} as one closed chain, member ee+1 = EE ee.

    Empty universes inside the span are written as empty members, so the
    member count - and therefore every surviving $EE address - is stable
    across saves and prunes.
    """
    if universes:
        top = max(universes)
        members = [implode_member(universes.get(ee, {})) for ee in range(top + 1)]
    else:
        members = [""]
    tmp = cfg.archive + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(CHAIN_BREAK.join(members) + CHAIN_CLOSE)
    os.replace(tmp, cfg.archive)
    os.chmod(cfg.archive, 0o644)


def save(cfg, scrolls):
    """Legacy flat save: write one universe (the EE 0 universe) as a chain of one."""
    save_chain(cfg, {0: scrolls})


def index_lines(cfg, scrolls):
    text = scrolls.get(cfg.index_coord, "")
    return [l for l in text.split("\n") if l]


def set_index(cfg, scrolls, lines):
    if lines:
        scrolls[cfg.index_coord] = "\n".join(lines)
    else:
        scrolls.pop(cfg.index_coord, None)


def backup_once(cfg, suffix):
    """Copy the archive to <archive><suffix> unless that backup already exists."""
    dst = cfg.archive + suffix
    if os.path.exists(cfg.archive) and not os.path.exists(dst):
        with open(cfg.archive, "rb") as a, open(dst, "wb") as b:
            b.write(a.read())
    return dst


def compact(cfg, dry):
    universes = load_chain(cfg)
    moved = []
    expected = {}
    touched = set()
    for side_dir, lib in cfg.sides.items():
        if not os.path.isdir(side_dir):
            continue
        side = os.path.basename(side_dir)
        for name in sorted(os.listdir(side_dir)):
            path = os.path.join(side_dir, name)
            m = re.match(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z-.*\.md$", name)
            if not (m and os.path.isfile(path)):
                continue  # skip done/, temp files and anything not following the naming scheme
            month, day = int(m.group(2)), int(m.group(3))
            ee = ee_of_filename(name)
            if ee is None:
                continue
            scrolls = universes.setdefault(ee, {})
            # next free book number for this day, within this EE's universe
            book = 1
            while (lib, month, day, 1, 1, book, 1, 1, 1) in scrolls:
                book += 1
            coord = (lib, month, day, 1, 1, book, 1, 1, 1)
            with open(path, encoding="utf-8", errors="replace") as f:
                body = f.read()
            if any(c in body for c in LEVELS):
                body = "".join(c for c in body if c not in LEVELS)  # control bytes would corrupt the structure
            scrolls[coord] = body.rstrip("\n")
            expected[(ee, coord)] = scrolls[coord]
            idx = index_lines(cfg, scrolls)
            idx.append("$%d:%s %s/%s (year %s)" % (ee, fmt(coord), side, name, m.group(1)))
            set_index(cfg, scrolls, idx)
            touched.add(ee)
            moved.append(path)
    if dry:
        print("would archive %d file(s) into EE universe(s) %s"
              % (len(moved), ", ".join("$%d" % e for e in sorted(touched)) or "(none)"))
        return
    save_chain(cfg, universes)
    # verify the archive reads back *exactly* before removing anything:
    # each new scroll present with byte-identical content, in its own EE
    check = load_chain(cfg)
    for (ee, coord), body in expected.items():
        if check.get(ee, {}).get(coord) != body:
            raise SystemExit("verification failed, loose files kept")
    for p in moved:
        os.remove(p)
    print("archived %d file(s) into %s (EE universe(s): %s)"
          % (len(moved), cfg.archive, ", ".join("$%d" % e for e in sorted(touched)) or "(none)"))


def list_scrolls(cfg, ee_filter):
    universes = load_chain(cfg)
    out = []
    for ee in sorted(universes):
        if ee_filter is not None and ee not in ee_filter:
            continue
        out.extend(index_lines(cfg, universes[ee]))
    return out


def show(cfg, address):
    ee, coord = parse_address(address)
    s = load_chain(cfg).get(ee, {}).get(coord)
    print(s if s is not None else "(nothing at that address)")


def ees(cfg):
    universes = load_chain(cfg)
    lines = []
    for ee in sorted(universes):
        n = len([c for c in universes[ee] if c != cfg.index_coord])
        if n or universes[ee]:
            lines.append("$%d: %d message scroll(s)" % (ee, n))
    print("\n".join(lines) or "(empty)")


def prune(cfg, before, after, apply):
    """Empty whole universes outside [--before-ee, --after-ee]'s retention window.

    Dry-run unless apply: lists the universes that would be emptied and
    touches nothing. Applying keeps the emptied members in the chain, so
    surviving $EE addresses never shift.
    """
    universes = load_chain(cfg)
    doomed = []
    for ee in sorted(universes):
        n = len([c for c in universes[ee] if c != cfg.index_coord])
        if not n:
            continue
        if (before is not None and ee < before) or (after is not None and ee > after):
            doomed.append((ee, n))
    if not doomed:
        print("prune: no universes outside the retention window")
        return
    for ee, n in doomed:
        print("%s $%d (%d message scroll(s))" % ("would empty" if not apply else "emptying", ee, n))
    if not apply:
        print("prune: dry-run only; re-run with --apply to empty these universes")
        return
    backup_once(cfg, ".bak-pre-prune")
    keep = {ee: dict(scrolls) for ee, scrolls in universes.items()}
    for ee, _ in doomed:
        keep[ee] = {}
    save_chain(cfg, keep)
    check = load_chain(cfg)
    for ee, _ in doomed:
        if check.get(ee):
            raise SystemExit("prune verification failed: $%d not empty" % ee)
    for ee, scrolls in universes.items():
        if ee not in [d for d, _ in doomed] and check.get(ee, {}) != scrolls:
            raise SystemExit("prune verification failed: $%d changed" % ee)
    print("prune: emptied %d universe(s); surviving $EE addresses unchanged" % len(doomed))


def migrate(cfg, dry):
    """Redistribute a legacy chain-free archive into EE universes, explicitly.

    Each message scroll moves to the universe of the EE computed from the
    timestamp in its index-line filename. Scrolls with no index entry stay
    in EE 0. A chain archive is already multiversal: nothing to do.
    """
    if not os.path.exists(cfg.archive):
        print("migrate: no archive at %s" % cfg.archive)
        return
    with open(cfg.archive, encoding="utf-8") as f:
        raw = f.read()
    if CHAIN_BREAK in raw or CHAIN_CLOSE in raw:
        print("migrate: archive is already a multiversal chain; nothing to migrate")
        return
    flat = explode_member(raw)
    idx = index_lines(cfg, flat)
    ee_by_coord = {}
    for line in idx:
        m = re.match(r"(\S+) \w+/(\S+) \(year \d+\)$", line)
        if m:
            ee = ee_of_filename(m.group(2))
            if ee is not None:
                ee_by_coord[unfmt(m.group(1))] = ee
    universes = {}
    plan = []
    for coord, body in sorted(flat.items()):
        if coord == cfg.index_coord:
            continue
        ee = ee_by_coord.get(coord, 0)
        universes.setdefault(ee, {})[coord] = body
        plan.append((coord, ee))
    for coord, ee in plan:
        print("%s -> $%d:%s" % (fmt(coord), ee, fmt(coord)))
    if dry:
        print("migrate: dry-run only; %d scroll(s) would move" % len(plan))
        return
    # rebuild each universe's index from the legacy lines, re-addressed
    for line in idx:
        m = re.match(r"(\S+) (\w+)/(\S+) \(year (\d+)\)$", line)
        if not m:
            continue
        coord = unfmt(m.group(1))
        ee = ee_by_coord.get(coord, 0)
        scrolls = universes.setdefault(ee, {})
        lines = index_lines(cfg, scrolls)
        lines.append("$%d:%s %s/%s (year %s)" % (ee, m.group(1), m.group(2), m.group(3), m.group(4)))
        set_index(cfg, scrolls, lines)
    backup_once(cfg, ".bak-pre-ee-migration")
    save_chain(cfg, universes)
    check = load_chain(cfg)
    for coord, body in flat.items():
        if coord == cfg.index_coord:
            continue
        ee = ee_by_coord.get(coord, 0)
        if check.get(ee, {}).get(coord) != body:
            raise SystemExit("migrate verification failed at %s" % fmt(coord))
    print("migrate: moved %d scroll(s) into EE universe(s) %s; backup at %s"
          % (len(plan), ", ".join("$%d" % e for e in sorted(universes)),
             cfg.archive + ".bak-pre-ee-migration"))


def init(cfg):
    for d in (cfg.root, cfg.inbox, cfg.outbox):
        os.makedirs(d, exist_ok=True)
    if not os.path.exists(cfg.lock):
        fd = os.open(cfg.lock, os.O_CREAT | os.O_WRONLY, 0o666)
        os.close(fd)
    print("mailbox '%s' ready: root=%s archive=%s inbox=%s outbox=%s"
          % (cfg.name, cfg.root, cfg.archive, cfg.inbox, cfg.outbox))


def ee_filter_from(args):
    if getattr(args, "ee", None) is not None:
        return {args.ee}
    r = getattr(args, "ee_range", None)
    if r:
        m = re.match(r"(\d+)-(\d+)$", r)
        if not m:
            raise SystemExit("--ee-range needs A-B, like 5-9")
        return set(range(int(m.group(1)), int(m.group(2)) + 1))
    return None


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="phext_mailbox.py",
        description="Archive a /chat/<name> phext mailbox. See the module docstring for parameters.")
    p.add_argument("--root", help="mailbox root (env PHEXT_MAILBOX_ROOT; default: script directory)")
    p.add_argument("--name", help="mailbox name (env PHEXT_MAILBOX_NAME; default: basename of root)")
    p.add_argument("--archive", help="archive file (env PHEXT_MAILBOX_ARCHIVE; default: <root>/mailbox.phext)")
    p.add_argument("--lock", help="lock file (env PHEXT_MAILBOX_LOCK; default: <root>/.mailbox.lock)")
    p.add_argument("--inbox", help="inbox dir (env PHEXT_MAILBOX_INBOX; default: <root>/inbox)")
    p.add_argument("--outbox", help="outbox dir (env PHEXT_MAILBOX_OUTBOX; default: <root>/outbox)")
    p.add_argument("--inbox-library", type=int, default=1, help="library number for inbox (default 1)")
    p.add_argument("--outbox-library", type=int, default=2, help="library number for outbox (default 2)")
    p.add_argument("--index-library", type=int, default=3, help="library number for the index (default 3)")
    sub = p.add_subparsers(dest="cmd")
    c = sub.add_parser("compact", help="archive loose inbox/outbox .md files into the phext archive, by EE universe")
    c.add_argument("--dry-run", action="store_true")
    l = sub.add_parser("list", help="list archived messages, optionally filtered by EE")
    l.add_argument("--ee", type=int, help="only this EE's universe")
    l.add_argument("--ee-range", help="only universes in this EE range, A-B")
    s = sub.add_parser("show", help="print one archived message by $EE:coordinate or bare coordinate")
    s.add_argument("coordinate")
    sub.add_parser("ees", help="list the archive's EE universes with message counts")
    pr = sub.add_parser("prune", help="empty whole EE universes outside a retention window (dry-run unless --apply)")
    pr.add_argument("--before-ee", type=int, help="empty universes with EE < N")
    pr.add_argument("--after-ee", type=int, help="empty universes with EE > N")
    pr.add_argument("--apply", action="store_true", help="actually empty the universes (default is dry-run)")
    mg = sub.add_parser("migrate", help="explicitly migrate a legacy chain-free archive into EE universes")
    mg.add_argument("--dry-run", action="store_true")
    sub.add_parser("init", help="create the mailbox directories and lock file")
    args = p.parse_args(argv)
    if not args.cmd:
        p.print_help()
        return
    cfg = Config(args)
    if args.cmd == "init":
        init(cfg)
    elif args.cmd == "compact":
        with locked(cfg, exclusive=True):
            compact(cfg, args.dry_run)
    elif args.cmd == "list":
        with locked(cfg, exclusive=False):
            print("\n".join(list_scrolls(cfg, ee_filter_from(args))) or "(empty)")
    elif args.cmd == "show":
        with locked(cfg, exclusive=False):
            show(cfg, args.coordinate)
    elif args.cmd == "ees":
        with locked(cfg, exclusive=False):
            ees(cfg)
    elif args.cmd == "prune":
        with locked(cfg, exclusive=args.apply):
            prune(cfg, args.before_ee, args.after_ee, args.apply)
    elif args.cmd == "migrate":
        with locked(cfg, exclusive=not args.dry_run):
            migrate(cfg, args.dry_run)


if __name__ == "__main__":
    main()
