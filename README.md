# PDFLocal

**ES** — Tus PDF sin subirlos a ningún sitio. Metadatos (título, autor,
creador, fechas, páginas), extracción de texto básico y renombrar por
contenido, todo en tu máquina o tu teléfono (Termux). Sin nube, sin
claves, sin dependencias: Python 3 stdlib, todo local. Lo que no está en
el PDF se reporta ausente, nunca se inventa.

**EN** — Your PDFs without uploading them anywhere. Metadata (title,
author, creator, dates, pages), basic text extraction and rename by
content, all on your machine or phone (Termux). No cloud, no API keys,
no dependencies: Python 3 stdlib, fully local. Whatever is not in the
PDF is reported missing, never invented.

**IT** — I tuoi PDF senza caricarli da nessuna parte. Metadati (titolo,
autore, creatore, date, pagine), estrazione di testo base e rinomina per
contenuto, tutto sulla tua macchina o sul telefono (Termux). Nessun
cloud, nessuna chiave, nessuna dipendenza: Python 3 stdlib, tutto in
locale. Ciò che non è nel PDF viene riportato assente, mai inventato.

## Uso / Usage / Uso

```bash
pip install .
pdflocal info examples/ejemplo.pdf
pdflocal text examples/ejemplo.pdf
pdflocal rename examples/ejemplo.pdf            # dry-run: solo sugiere
pdflocal rename examples/ejemplo.pdf --apply    # renombra (nunca sobrescribe)
pdflocal info archivo.pdf --json
# sin instalar / without installing / senza installare:
PYTHONPATH=src python3 -m pdflocal info examples/ejemplo.pdf
```

## Ejemplo / Example / Esempio

```text
$ pdflocal info examples/ejemplo.pdf
Versión PDF: 1.4
Páginas: 1
Título: Boleta de ejemplo enero 2026
Autor: Gaston
Creador: PDFLocal
Productor: PDFLocal
Asunto: (ausente)
Palabras clave: (ausente)
Creado: 2026-01-15T10:30:00+01:00
Modificado: (ausente)
Cifrado: False
Tamaño (bytes): 880

$ pdflocal text examples/ejemplo.pdf
Boleta de ejemplo PDFLocal
Total a pagar 42,50 euros
Vence el 24 de enero de 2026

$ pdflocal rename examples/ejemplo.pdf
Sugerido (dry-run, usá --apply): 2026-01-15_boleta-de-ejemplo-enero-2026.pdf
```

El PDF de ejemplo se regenera con `python3 examples/generar_ejemplo.py`.
Tests: `python3 -m unittest discover -s tests` (17 tests, PDFs mínimos
construidos en el propio test, incluido un stream FlateDecode).

## Límites honestos / Honest limits / Limiti onesti

Es un lector mínimo a propósito, no un motor PDF completo:

- Metadatos best-effort desde el diccionario Info del trailer (y título
  XMP como respaldo); páginas desde el `/Count` de la raíz `/Pages`.
  PDF con xref streams u object streams puede esconder el Info: en ese
  caso sale ausente, no inventado.
- Texto solo de streams sin comprimir o FlateDecode, operadores Tj/TJ.
  Sin OCR (un escaneo da texto vacío), sin mapas ToUnicode (fuentes con
  codificación propia pueden salir ilegibles), sin orden de lectura
  garantizado en layouts de varias columnas, sin descifrar PDF cifrados.
- Renombrar usa título o primera línea de texto; dry-run por defecto y
  nunca sobrescribe un archivo existente.

Creado con ARTGA, el sistema multiagente de Gaston, dirigido por Muse.
Licencia MIT.
