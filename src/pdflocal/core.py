"""PDFLocal core: metadatos, texto básico y renombrado por contenido.

Solo stdlib. Best-effort y honesto: lo que no está en el PDF se reporta
como ausente (None), nunca se inventa.
"""
import re
import unicodedata
import zlib
from pathlib import Path

INFO_KEYS = {
    "Title": "title",
    "Author": "author",
    "Creator": "creator",
    "Producer": "producer",
    "Subject": "subject",
    "Keywords": "keywords",
    "CreationDate": "creation_date",
    "ModDate": "mod_date",
}


class NotAPDFError(ValueError):
    """El archivo no empieza con la cabecera %PDF-."""


# ---------- cadenas PDF ----------

def _unescape_literal(raw: bytes) -> bytes:
    """Bytes dentro de ( ... ) -> bytes reales (escapes y octales)."""
    out = bytearray()
    i = 0
    simple = {ord("n"): 10, ord("r"): 13, ord("t"): 9,
              ord("b"): 8, ord("f"): 12,
              ord("("): 40, ord(")"): 41, ord("\\"): 92}
    while i < len(raw):
        c = raw[i]
        if c == 0x5C and i + 1 < len(raw):  # backslash
            nxt = raw[i + 1]
            if nxt in simple:
                out.append(simple[nxt]); i += 2
            elif 0x30 <= nxt <= 0x37:  # octal, hasta 3 dígitos
                j = i + 1
                digits = b""
                while j < len(raw) and len(digits) < 3 and 0x30 <= raw[j] <= 0x37:
                    digits += bytes([raw[j]]); j += 1
                out.append(int(digits, 8) & 0xFF); i = j
            elif nxt in (10, 13):  # continuación de línea
                i += 2
                if nxt == 13 and i < len(raw) and raw[i] == 10:
                    i += 1
            else:
                out.append(nxt); i += 2
        else:
            out.append(c); i += 1
    return bytes(out)


def _decode_pdf_text(raw: bytes) -> str:
    """UTF-16BE con BOM, o PDFDocEncoding ~ latin-1 como aproximación."""
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", errors="replace")
    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le", errors="replace")
    return raw.decode("latin-1", errors="replace")


def _scan_literal(data: bytes, start: int):
    """data[start] == '(' -> (texto_decodificado, índice tras el ')')."""
    depth = 1
    i = start + 1
    buf = bytearray()
    while i < len(data) and depth:
        c = data[i]
        if c == 0x5C and i + 1 < len(data):
            buf += data[i:i + 2]; i += 2; continue
        if c == 0x28:
            depth += 1
        elif c == 0x29:
            depth -= 1
            if depth == 0:
                i += 1
                break
        buf.append(c); i += 1
    return _decode_pdf_text(_unescape_literal(bytes(buf))), i


def _scan_hex(data: bytes, start: int):
    """data[start] == '<' (no '<<') -> (texto, índice tras el '>')."""
    end = data.find(b">", start)
    if end == -1:
        return "", len(data)
    hexpart = re.sub(rb"\s+", b"", data[start + 1:end])
    if len(hexpart) % 2:
        hexpart += b"0"
    try:
        raw = bytes.fromhex(hexpart.decode("ascii"))
    except ValueError:
        return "", end + 1
    return _decode_pdf_text(raw), end + 1


def _value_after_key(obj: bytes, key: str):
    """Valor cadena de /Key en un diccionario PDF, o None si no está."""
    m = re.search(rb"/" + key.encode() + rb"(?![A-Za-z0-9])\s*", obj)
    if not m:
        return None
    i = m.end()
    if i < len(obj) and obj[i:i + 1] == b"(":
        return _scan_literal(obj, i)[0]
    if i < len(obj) and obj[i:i + 1] == b"<" and obj[i:i + 2] != b"<<":
        return _scan_hex(obj, i)[0]
    return None


# ---------- metadatos ----------

def _objects(data: bytes):
    """{num: cuerpo} de objetos indirectos `N G obj ... endobj`."""
    objs = {}
    for m in re.finditer(rb"(?m)^(\d+)\s+(\d+)\s+obj\b(.*?)\bendobj\b",
                         data, re.DOTALL):
        objs[int(m.group(1))] = m.group(3)
    return objs


def _info_object(data: bytes, objs: dict):
    """Cuerpo del diccionario Info referenciado por el trailer, o None."""
    ref = None
    for m in re.finditer(rb"/Info\s+(\d+)\s+\d+\s+R", data):
        ref = int(m.group(1))  # el último trailer manda
    if ref is not None and ref in objs:
        return objs[ref]
    return None


def _xmp_title(data: bytes):
    m = re.search(rb"<dc:title>.*?<rdf:li[^>]*>(.*?)</rdf:li>",
                  data, re.DOTALL)
    if m:
        return m.group(1).decode("utf-8", errors="replace").strip() or None
    return None


def _parse_pdf_date(raw):
    """'D:20261220120000+01\\'00\\'' -> '2026-12-20T12:00:00+01:00' o None."""
    if not raw:
        return None
    m = re.match(r"D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?"
                 r"(?:([+-])(\d{2})'?(\d{2})?'?|Z)?", raw.strip())
    if not m:
        return None
    y, mo, d, h, mi, s, sign, oh, om = m.groups()
    out = f"{y}-{mo or '01'}-{d or '01'}"
    if h:
        out += f"T{h}:{mi or '00'}:{s or '00'}"
        if sign:
            out += f"{sign}{oh}:{om or '00'}"
    return out


def _page_count(data: bytes, objs: dict):
    counts = []
    for body in objs.values():
        if re.search(rb"/Type\s*/Pages\b", body):
            m = re.search(rb"/Count\s+(\d+)", body)
            if m:
                counts.append(int(m.group(1)))
    if counts:
        return max(counts)  # la raíz /Pages tiene el total
    pages = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", data))
    return pages or None


def pdf_info(data: bytes) -> dict:
    """Metadatos best-effort. Ausente = None, nunca inventado."""
    head = data[:1024]
    m = re.search(rb"%PDF-(\d+\.\d+)", head)
    if not m:
        raise NotAPDFError("no es un PDF (falta la cabecera %PDF-)")
    objs = _objects(data)
    info = {v: None for v in INFO_KEYS.values()}
    info_obj = _info_object(data, objs)
    if info_obj is not None:
        for pdf_key, name in INFO_KEYS.items():
            value = _value_after_key(info_obj, pdf_key)
            if value is not None and value.strip() != "":
                info[name] = value.strip()
    if info["title"] is None:
        info["title"] = _xmp_title(data)
    return {
        "pdf_version": m.group(1).decode("ascii"),
        "pages": _page_count(data, objs),
        "encrypted": bool(re.search(rb"/Encrypt\s+\d+\s+\d+\s+R", data)),
        "title": info["title"],
        "author": info["author"],
        "creator": info["creator"],
        "producer": info["producer"],
        "subject": info["subject"],
        "keywords": info["keywords"],
        "creation_date": _parse_pdf_date(info["creation_date"]),
        "creation_date_raw": info["creation_date"],
        "mod_date": _parse_pdf_date(info["mod_date"]),
        "mod_date_raw": info["mod_date"],
        "size_bytes": len(data),
    }


# ---------- extracción de texto ----------

def _streams(data: bytes):
    """(diccionario_previo, bytes_del_stream) por cada stream/endstream."""
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.DOTALL):
        dict_start = data.rfind(b"<<", 0, m.start())
        dictionary = data[dict_start:m.start()] if dict_start != -1 else b""
        yield dictionary, m.group(1)


def _maybe_inflate(dictionary: bytes, payload: bytes):
    if b"FlateDecode" not in dictionary:
        return payload
    for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
        try:
            return zlib.decompress(payload, wbits)
        except zlib.error:
            continue
    return None  # no se pudo descomprimir: se salta, no se inventa


_TEXT_OP = re.compile(
    rb"(?P<str>\((?:\\.|[^\\()])*(?:\((?:\\.|[^\\()])*\)(?:\\.|[^\\()])*)*\))"
    rb"\s*(?:Tj|'|\")"
    rb"|(?P<hex><[0-9A-Fa-f\s]+>)\s*(?:Tj|'|\")"
    rb"|(?P<arr>\[(?:[^\]])*\])\s*TJ"
    rb"|(?P<nl>T\*|\bTd\b|\bTD\b|\bET\b)",
    re.DOTALL,
)
_ARR_TOKEN = re.compile(
    rb"\((?:\\.|[^\\()])*(?:\((?:\\.|[^\\()])*\)(?:\\.|[^\\()])*)*\)"
    rb"|<[0-9A-Fa-f\s]+>|-?\d+(?:\.\d+)?",
    re.DOTALL,
)


def _content_text(content: bytes) -> str:
    if b"Tj" not in content and b"TJ" not in content:
        return ""
    parts = []
    for m in _TEXT_OP.finditer(content):
        if m.group("str") is not None:
            parts.append(_scan_literal(m.group("str"), 0)[0])
        elif m.group("hex") is not None:
            parts.append(_scan_hex(m.group("hex"), 0)[0])
        elif m.group("arr") is not None:
            for tok in _ARR_TOKEN.finditer(m.group("arr")[1:-1]):
                t = tok.group(0)
                if t.startswith(b"("):
                    parts.append(_scan_literal(t, 0)[0])
                elif t.startswith(b"<"):
                    parts.append(_scan_hex(t, 0)[0])
                elif float(t) < -100:  # kerning grande = espacio
                    parts.append(" ")
        elif m.group("nl") is not None:
            parts.append("\n")
    text = "".join(parts)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text(data: bytes) -> str:
    """Texto de streams sin comprimir o FlateDecode (operadores Tj/TJ).

    Honesto: sin OCR, sin fuentes con codificación propia (ToUnicode),
    sin orden de lectura garantizado en layouts complejos.
    """
    if not re.search(rb"%PDF-\d+\.\d+", data[:1024]):
        raise NotAPDFError("no es un PDF (falta la cabecera %PDF-)")
    chunks = []
    for dictionary, payload in _streams(data):
        if b"/Subtype" in dictionary and b"/Image" in dictionary:
            continue
        content = _maybe_inflate(dictionary, payload)
        if content is None:
            continue
        text = _content_text(content)
        if text:
            chunks.append(text)
    return "\n".join(chunks)


# ---------- renombrar por contenido ----------

def slugify(text: str, max_len: int = 60) -> str:
    norm = unicodedata.normalize("NFKD", text)
    ascii_text = norm.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-").lower()
    return slug[:max_len].strip("-")


def suggest_name(data: bytes):
    """Nombre sugerido desde título o primera línea de texto, o None."""
    info = pdf_info(data)
    base = None
    if info["title"]:
        base = slugify(info["title"])
    if not base:
        for line in extract_text(data).splitlines():
            if len(line.strip()) >= 4:
                base = slugify(line.strip())
                break
    if not base:
        return None
    prefix = ""
    if info["creation_date"]:
        prefix = info["creation_date"][:10] + "_"
    return f"{prefix}{base}.pdf"


def rename_by_content(path, apply: bool = False) -> dict:
    """Dry-run por defecto. Con apply=True renombra; nunca sobrescribe."""
    p = Path(path)
    data = p.read_bytes()
    suggested = suggest_name(data)
    result = {"original": str(p), "suggested": suggested,
              "applied": False, "new_path": None, "reason": None}
    if suggested is None:
        result["reason"] = "sin título ni texto utilizable: no se inventa nombre"
        return result
    target = p.with_name(suggested)
    if target == p:
        result["reason"] = "ya tiene ese nombre"
        return result
    if target.exists():
        stem, suffix, n = target.stem, target.suffix, 2
        while target.exists():
            target = p.with_name(f"{stem}-{n}{suffix}")
            n += 1
        result["suggested"] = target.name
        result["reason"] = "el nombre sugerido ya existía; se usa sufijo"
    if apply:
        p.rename(target)
        result["applied"] = True
        result["new_path"] = str(target)
    return result
