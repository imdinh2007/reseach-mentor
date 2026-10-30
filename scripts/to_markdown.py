"""Convert supported documents to compact Markdown without network access."""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentor.config import load_config
from mentor.files.extract import UploadError
from mentor.files.markdown import to_markdown
from mentor.i18n import translate


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Convert documents to compact Markdown.")
    parser.add_argument("inputs", nargs="+", type=Path, metavar="INPUT")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("-o", "--out", type=Path, help="Output Markdown path (one input only).")
    output.add_argument("--out-dir", type=Path, help="Write each Markdown file into this directory.")
    parser.add_argument("--config", type=Path, help="Path to config.toml.")
    parser.add_argument("--max-chars", type=int, metavar="N", help="Truncate Markdown at N characters.")
    parser.add_argument(
        "--drop-references", action="store_true", help="Remove references and author biographies."
    )
    parser.add_argument("--stdout", action="store_true", help="Write converted Markdown to stdout.")
    parser.add_argument("--force", action="store_true", help="Allow overwriting an existing output file.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.stdout and len(args.inputs) != 1:
        _parser().error("--stdout accepts exactly one input file")
    if args.out and len(args.inputs) != 1:
        _parser().error("-o/--out accepts exactly one input file")
    try:
        cfg = load_config(args.config) if args.config else load_config()
    except Exception as error:
        print(str(error), file=sys.stderr)
        return 1
    failed = False
    for source in args.inputs:
        try:
            raw = source.read_bytes()
            result = to_markdown(
                str(source), raw, cfg, max_chars=args.max_chars,
                drop_references=args.drop_references,
            )
            destination = args.out or (
                args.out_dir / f"{source.stem}.md" if args.out_dir else source.with_suffix(".md")
            )
            if args.stdout:
                sys.stdout.write(result.text + "\n")
            else:
                if destination.exists() and not args.force:
                    print(f"{source} → {destination}: output exists (use --force)", file=sys.stderr)
                    failed = True
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text(result.text + "\n", encoding="utf-8")
            page_note = ""
            if result.kind == "pdf":
                from pypdf import PdfReader

                page_count = min(len(PdfReader(io.BytesIO(raw)).pages), cfg.upload.max_pdf_pages)
                page_note = f" · {page_count} pages"
            source_chars = result.stats["source_chars"]
            chars = result.stats["markdown_chars"]
            change = round((source_chars - chars) * 100 / source_chars) if source_chars else 0
            percent = f"−{change}" if change >= 0 else f"+{abs(change)}"
            target = "stdout" if args.stdout else str(destination)
            truncated_note = f" · truncated at {args.max_chars:,} chars" if result.stats["truncated"] else ""
            if args.drop_references and result.stats["references_dropped"]:
                reference_note = " · references dropped"
            elif not args.drop_references and result.stats["references_percent"]:
                reference_note = (
                    f" · references ≈{result.stats['references_percent']} % (use --drop-references)"
                )
            else:
                reference_note = ""
            print(
                f"{source} → {target}{page_note} · {source_chars:,} → {chars:,} chars "
                f"(~{result.stats['approx_tokens'] / 1000:.1f}k tokens, {percent} %){truncated_note}"
                f"{reference_note}",
                file=sys.stderr if args.stdout else sys.stdout,
            )
        except UploadError as error:
            print(f"{source}: {translate('en', error.message_key, **error.params)}", file=sys.stderr)
            failed = True
        except OSError as error:
            print(f"{source}: {error.strerror or 'Could not read or write file'}", file=sys.stderr)
            failed = True
        except Exception:
            print(f"{source}: Could not convert this file.", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
