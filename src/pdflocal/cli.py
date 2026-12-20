"""CLI: pdflocal info|text|rename archivo.pdf [--json] [--apply]"""
import argparse
import json
import sys
from pathlib import Path

from .core import NotAPDFError, extract_text, pdf_info, rename_by_content

_LABELS = [
    ("pdf_version", "Versión PDF"),
    ("pages", "Páginas"),
    ("title", "Título"),
    ("author", "Autor"),
    ("creator", "Creador"),
    ("producer", "Productor"),
    ("subject", "Asunto"),
    ("keywords", "Palabras clave"),
    ("creation_date", "Creado"),
    ("mod_date", "Modificado"),
    ("encrypted", "Cifrado"),
    ("size_bytes", "Tamaño (bytes)"),
]


def _print_info(info: dict) -> None:
    for key, label in _LABELS:
        value = info.get(key)
        shown = "(ausente)" if value is None else value
        print(f"{label}: {shown}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="pdflocal",
        description="PDF local sin nube: metadatos, texto básico y "
                    "renombrar por contenido. Stdlib, sin claves.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name, help_text in [
            ("info", "metadatos del PDF (ausente = se dice ausente)"),
            ("text", "extrae texto básico (Tj/TJ, FlateDecode)")]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("file")
        p.add_argument("--json", action="store_true")
    p = sub.add_parser("rename", help="sugiere nombre por contenido "
                                      "(dry-run salvo --apply)")
    p.add_argument("file")
    p.add_argument("--apply", action="store_true",
                   help="renombra de verdad (nunca sobrescribe)")
    p.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    path = Path(args.file)
    if not path.is_file():
        print(f"error: no existe {path}", file=sys.stderr)
        return 2
    try:
        if args.cmd == "info":
            info = pdf_info(path.read_bytes())
            if args.json:
                print(json.dumps(info, ensure_ascii=False, indent=2))
            else:
                _print_info(info)
        elif args.cmd == "text":
            text = extract_text(path.read_bytes())
            if args.json:
                print(json.dumps({"text": text, "chars": len(text)},
                                 ensure_ascii=False, indent=2))
            elif text:
                print(text)
            else:
                print("(sin texto extraíble con el método básico)",
                      file=sys.stderr)
        elif args.cmd == "rename":
            result = rename_by_content(path, apply=args.apply)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            elif result["suggested"] is None:
                print(f"Sin sugerencia: {result['reason']}")
            elif result["applied"]:
                print(f"Renombrado: {result['original']} -> "
                      f"{result['new_path']}")
            else:
                print(f"Sugerido (dry-run, usá --apply): "
                      f"{result['suggested']}")
                if result["reason"]:
                    print(f"Nota: {result['reason']}")
    except NotAPDFError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
