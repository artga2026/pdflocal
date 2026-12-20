"""Tests de PDFLocal: PDFs mínimos construidos acá mismo, sin fixtures."""
import io
import json
import sys
import tempfile
import unittest
import zlib
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pdflocal.cli import main
from pdflocal.core import (NotAPDFError, extract_text, pdf_info,
                           rename_by_content, slugify, suggest_name)


def build_pdf(objects, info_num=None):
    """objects: lista de cuerpos (bytes) numerados desde 1. xref real."""
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    n = len(objects) + 1
    out += f"xref\n0 {n}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    trailer = f"<< /Size {n} /Root 1 0 R"
    if info_num:
        trailer += f" /Info {info_num} 0 R"
    trailer += " >>"
    out += f"trailer\n{trailer}\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def content_stream(text_ops: bytes, compress=False) -> bytes:
    if compress:
        payload = zlib.compress(text_ops)
        return (b"<< /Length " + str(len(payload)).encode() +
                b" /Filter /FlateDecode >>\nstream\n" + payload +
                b"\nendstream")
    return (b"<< /Length " + str(len(text_ops)).encode() +
            b" >>\nstream\n" + text_ops + b"\nendstream")


def sample_pdf(compress=False, with_info=True):
    ops = (b"BT /F1 12 Tf 72 720 Td "
           b"(Factura de luz enero) Tj T* "
           b"[(Total) -250 (42,50 euros)] TJ ET")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /Contents 4 0 R >>",
        content_stream(ops, compress=compress),
    ]
    info_num = None
    if with_info:
        objects.append(
            b"<< /Title (Factura Enercom enero 2026) /Author (Gaston) "
            b"/Creator (ARTGA) /CreationDate (D:20260115103000+01'00') >>")
        info_num = len(objects)
    return build_pdf(objects, info_num=info_num)


class TestInfo(unittest.TestCase):
    def test_metadata_from_info_dict(self):
        info = pdf_info(sample_pdf())
        self.assertEqual(info["pdf_version"], "1.4")
        self.assertEqual(info["pages"], 1)
        self.assertEqual(info["title"], "Factura Enercom enero 2026")
        self.assertEqual(info["author"], "Gaston")
        self.assertEqual(info["creator"], "ARTGA")
        self.assertEqual(info["creation_date"], "2026-01-15T10:30:00+01:00")
        self.assertFalse(info["encrypted"])

    def test_missing_metadata_is_none_not_invented(self):
        info = pdf_info(sample_pdf(with_info=False))
        self.assertIsNone(info["title"])
        self.assertIsNone(info["author"])
        self.assertIsNone(info["creation_date"])

    def test_page_count_from_pages_root(self):
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 7 >>",
            b"<< /Type /Page /Parent 2 0 R >>",
            b"<< /Type /Pages /Kids [] /Count 3 >>",
        ]
        self.assertEqual(pdf_info(build_pdf(objects))["pages"], 7)

    def test_utf16be_title(self):
        title = "Boleta ñandú".encode("utf-16-be")
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [] /Count 0 >>",
            b"<< /Title <FEFF" + title.hex().upper().encode() + b"> >>",
        ]
        self.assertEqual(pdf_info(build_pdf(objects, info_num=3))["title"],
                         "Boleta ñandú")

    def test_not_a_pdf_raises(self):
        with self.assertRaises(NotAPDFError):
            pdf_info(b"esto no es un pdf")


class TestText(unittest.TestCase):
    def test_uncompressed_tj_and_tj_array(self):
        text = extract_text(sample_pdf())
        self.assertIn("Factura de luz enero", text)
        self.assertIn("Total 42,50 euros", text)  # kerning -250 = espacio

    def test_flatedecode_stream(self):
        text = extract_text(sample_pdf(compress=True))
        self.assertIn("Factura de luz enero", text)
        self.assertIn("Total 42,50 euros", text)

    def test_escaped_parens_and_hex_string(self):
        ops = rb"BT (Total \(con IVA\)) Tj <486F6C61> Tj ET"
        objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
                   b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                   b"<< /Type /Page /Parent 2 0 R /Contents 4 0 R >>",
                   content_stream(ops)]
        text = extract_text(build_pdf(objects))
        self.assertIn("Total (con IVA)", text)
        self.assertIn("Hola", text)

    def test_no_text_returns_empty(self):
        objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
                   b"<< /Type /Pages /Kids [] /Count 0 >>"]
        self.assertEqual(extract_text(build_pdf(objects)), "")


class TestRename(unittest.TestCase):
    def test_suggest_from_title_and_date(self):
        self.assertEqual(suggest_name(sample_pdf()),
                         "2026-01-15_factura-enercom-enero-2026.pdf")

    def test_suggest_falls_back_to_first_text_line(self):
        self.assertEqual(suggest_name(sample_pdf(with_info=False)),
                         "factura-de-luz-enero.pdf")

    def test_slugify_strips_accents(self):
        self.assertEqual(slugify("Boleta ñandú ¡2026!"), "boleta-nandu-2026")

    def test_dry_run_does_not_rename_and_apply_does(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "scan001.pdf"
            p.write_bytes(sample_pdf())
            result = rename_by_content(p)  # dry-run
            self.assertFalse(result["applied"])
            self.assertTrue(p.exists())
            result = rename_by_content(p, apply=True)
            self.assertTrue(result["applied"])
            self.assertFalse(p.exists())
            self.assertTrue(Path(result["new_path"]).exists())

    def test_never_overwrites_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "scan001.pdf"
            p.write_bytes(sample_pdf())
            existing = Path(tmp) / "2026-01-15_factura-enercom-enero-2026.pdf"
            existing.write_bytes(b"%PDF-1.4 no tocar")
            result = rename_by_content(p, apply=True)
            self.assertTrue(result["applied"])
            self.assertTrue(result["new_path"].endswith("-2.pdf"))
            self.assertEqual(existing.read_bytes(), b"%PDF-1.4 no tocar")


class TestCli(unittest.TestCase):
    def _run(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(argv)
        return code, buf.getvalue()

    def test_info_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "a.pdf"
            p.write_bytes(sample_pdf(compress=True))
            code, out = self._run(["info", str(p), "--json"])
            self.assertEqual(code, 0)
            data = json.loads(out)
            self.assertEqual(data["title"], "Factura Enercom enero 2026")
            self.assertEqual(data["pages"], 1)

    def test_text_and_rename_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "scan.pdf"
            p.write_bytes(sample_pdf())
            code, out = self._run(["text", str(p)])
            self.assertEqual(code, 0)
            self.assertIn("Factura de luz enero", out)
            code, out = self._run(["rename", str(p)])
            self.assertEqual(code, 0)
            self.assertIn("dry-run", out)
            self.assertTrue(p.exists())

    def test_missing_file_exit_2(self):
        code, _ = self._run(["info", "/no/existe.pdf"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
