"""Command line: catalogueai sample|template|validate|build|approve|list|publish|serve|serve-cloud."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .copywriter import TemplateCopyWriter, get_copy_writer
from .loader import load_rows
from .publishing import (ApprovalError, PublishRefused, ValidationFailed, approve, create_build,
                         list_builds, publish)
from .sample import generate_sample, write_template
from .validate import format_report, validate


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="catalogueai", description="Product sheet + photos -> sales material.")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("sample", help="write a made-up sample products.xlsx and photos/")
    s.add_argument("dest")
    s.add_argument("--with-errors", action="store_true", help="seed the sheet with validation problems")

    t = sub.add_parser("template", help="write a blank input workbook (header row + 'How to fill' sheet)")
    t.add_argument("path")

    v = sub.add_parser("validate", help="check the sheet and print a row-numbered report")
    v.add_argument("xlsx")
    v.add_argument("--photos", required=True)

    b = sub.add_parser("build", help="validate, write copy, render all outputs into drafts/<build-id>")
    b.add_argument("xlsx")
    b.add_argument("--photos", required=True)
    b.add_argument("--workspace", default=".")
    b.add_argument("--copy-mode", choices=["auto", "template"], default="auto",
                   help="auto uses the LLM writer when ANTHROPIC_API_KEY is set")

    a = sub.add_parser("approve", help="record approver and time for a draft build")
    a.add_argument("build_id")
    a.add_argument("--by", default=os.environ.get("CATALOGUEAI_APPROVER", ""))
    a.add_argument("--workspace", default=".")

    l_ = sub.add_parser("list", help="list builds and their status")
    l_.add_argument("--workspace", default=".")

    pub = sub.add_parser("publish", help="copy an approved, unmodified build to published/")
    pub.add_argument("build_id", nargs="?")
    pub.add_argument("--workspace", default=".")

    sv = sub.add_parser("serve", help="local web UI on 127.0.0.1 (upload, build, approve, publish)")
    sv.add_argument("--workspace", default=".")
    sv.add_argument("--port", type=int, default=8765)
    sv.add_argument("--host", default="127.0.0.1",
                    help="any address other than localhost needs CATALOGUEAI_PASSWORD")

    sub.add_parser("serve-cloud", help="hosted mode: CATALOGUEAI_DATA, PORT and CATALOGUEAI_PASSWORD from the environment")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.cmd == "sample":
            xlsx, photos = generate_sample(args.dest, with_errors=args.with_errors)
            print(f"Wrote {xlsx} and {photos}")
            return 0
        if args.cmd == "template":
            print(f"Wrote {write_template(args.path)}")
            return 0
        if args.cmd == "serve":
            from .webapp import serve
            serve(args.workspace, args.port, args.host)
            return 0
        if args.cmd == "serve-cloud":
            from .webapp import serve_from_env
            serve_from_env()
            return 0
        if args.cmd == "validate":
            issues = validate(load_rows(args.xlsx), args.photos)
            print(format_report(issues))
            return 1 if issues else 0
        if args.cmd == "build":
            writer = TemplateCopyWriter() if args.copy_mode == "template" else get_copy_writer()
            try:
                result = create_build(args.xlsx, args.photos, args.workspace, writer=writer)
            except ValidationFailed as e:
                print(str(e))
                print("\nBuild stopped. Fix the rows above and run build again.")
                return 1
            print(f"Built {result.build_id} (copy writer: {writer.name})")
            print(f"Draft: {result.path}")
            print(f"Next: catalogueai approve {result.build_id} --by NAME --workspace {args.workspace}")
            return 0
        if args.cmd == "approve":
            rec = approve(args.workspace, args.build_id, args.by)
            print(f"Approved {rec['build_id']} by {rec['approved_by']} at {rec['approved_at']}")
            return 0
        if args.cmd == "list":
            builds = list_builds(args.workspace)
            if not builds:
                print("No builds yet. Run 'catalogueai build' to create one.")
            for b in builds:
                by = f" by {b['approved_by']}" if b["approved_by"] else ""
                print(f"{b['build_id']}  {b['status']}{by}  {b['products']} products  created {b['created_at']}")
            return 0
        if args.cmd == "publish":
            dest = publish(args.workspace, args.build_id)
            print(f"Published to {dest}")
            return 0
    except (ApprovalError, PublishRefused) as e:
        print(f"Refused: {e}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
