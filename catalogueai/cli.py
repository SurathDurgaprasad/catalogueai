"""Command line: python -m catalogueai <command> ...

  template OUT.xlsx                      blank input workbook
  draft    --xlsx X --images DIR --out DIR [--ai]
  review   --out DIR                      list drafts and guard warnings
  approve  --out DIR SKU... | --all [--by NAME] [--accept-warnings]
  publish  --xlsx X --images DIR --out DIR
  serve    --xlsx X --images DIR --out DIR [--port 8765]
  serve-cloud                            hosted mode: CATALOGUEAI_DATA, PORT, CATALOGUEAI_PASSWORD
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .approval import ApprovalStore
from .excel_io import write_template
from .pipeline import Project, draft, publish


def _project(a) -> Project:
    return Project(Path(a.xlsx), Path(a.images), Path(a.out))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="catalogueai")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("template")
    t.add_argument("path")
    for name in ("draft", "publish", "serve"):
        s = sub.add_parser(name)
        s.add_argument("--xlsx", required=True)
        s.add_argument("--images", required=True)
        s.add_argument("--out", required=True)
        if name == "draft":
            s.add_argument("--ai", action="store_true", help="polish copy with the Claude API if configured")
        if name == "serve":
            s.add_argument("--port", type=int, default=8765)
    sub.add_parser("serve-cloud", help="container entry point; settings from environment")
    r = sub.add_parser("review")
    r.add_argument("--out", required=True)
    a = sub.add_parser("approve")
    a.add_argument("--out", required=True)
    a.add_argument("skus", nargs="*")
    a.add_argument("--all", action="store_true")
    a.add_argument("--by", default="owner")
    a.add_argument("--accept-warnings", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "template":
        write_template(Path(args.path))
        print(f"wrote {args.path}")
        return 0
    if args.cmd == "draft":
        res, events = draft(_project(args), use_llm=args.ai)
        for w in res.warnings:
            print("warning:", w)
        for e in res.errors:
            print("error:", e)
        for sku, ev in events.items():
            print(f"{sku}: {ev}")
        return 1 if res.errors else 0
    if args.cmd in ("review", "approve"):
        store = ApprovalStore(Path(args.out) / "approvals.json")
        if not store.data:
            print("No drafts yet; run draft first.")
            return 1
        if args.cmd == "review":
            for sku, e in store.data.items():
                c = e["copy"]
                print(f"[{e['status']}] {sku} {c['headline']}\n  {c['summary']}")
                for h in c["highlights"]:
                    print(f"   - {h}")
                for p in e["problems"]:
                    print(f"  ! {p}")
            return 0
        skus = list(store.data) if args.all else args.skus
        failed = 0
        for sku in skus:
            if sku not in store.data:
                print(f"{sku}: not found")
                failed += 1
                continue
            try:
                store.approve(sku, args.by, accept_warnings=args.accept_warnings)
                print(f"{sku}: approved")
            except ValueError as exc:
                print(f"{sku}: {exc}")
                failed += 1
        store.save()
        return 1 if failed else 0
    if args.cmd == "publish":
        try:
            rep = publish(_project(args))
        except ValueError as exc:
            print("error:", exc)
            return 1
        print(f"published {len(rep.published)} products, held back {len(rep.held_back)}: {', '.join(rep.held_back) or 'none'}")
        print(f"PDF pages: {rep.pages}")
        for f in rep.files:
            print("  ", f)
        return 0
    if args.cmd == "serve-cloud":
        from .webapp import serve_from_env
        serve_from_env()
        return 0
    if args.cmd == "serve":
        from .webapp import serve
        serve(_project(args), args.port)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
