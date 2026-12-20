"""Genera examples/ejemplo.pdf (PDF mínimo válido, stream FlateDecode).

Uso: python3 examples/generar_ejemplo.py
"""
import zlib
from pathlib import Path

OPS = (b"BT /F1 14 Tf 72 720 Td "
       b"(Boleta de ejemplo PDFLocal) Tj T* "
       b"[(Total a pagar) -250 (42,50 euros)] TJ T* "
       b"(Vence el 24 de enero de 2026) Tj ET")


def build() -> bytes:
    payload = zlib.compress(OPS)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
         b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"),
        (b"<< /Length " + str(len(payload)).encode() +
         b" /Filter /FlateDecode >>\nstream\n" + payload + b"\nendstream"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (b"<< /Title (Boleta de ejemplo enero 2026) /Author (Gaston) "
         b"/Creator (PDFLocal) /Producer (PDFLocal) "
         b"/CreationDate (D:20260115103000+01'00') >>"),
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    n = len(objects) + 1
    out += f"xref\n0 {n}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {n} /Root 1 0 R /Info 6 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n").encode()
    return bytes(out)


if __name__ == "__main__":
    target = Path(__file__).with_name("ejemplo.pdf")
    target.write_bytes(build())
    print(f"escrito {target} ({target.stat().st_size} bytes)")
