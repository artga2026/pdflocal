# PDFLocal — skill para agentes

Usá esta skill cuando haya que mirar un PDF sin subirlo a ningún sitio:
metadatos, texto básico o un nombre de archivo con sentido.

## Cuándo
- El usuario tiene un PDF sensible (boleta, contrato, documento) y pide
  datos o texto.
- Hay PDFs con nombres tipo `scan001.pdf` para ordenar por contenido.

## Cómo
1. Metadatos: `PYTHONPATH=src python3 -m pdflocal info archivo.pdf --json`
2. Texto: `PYTHONPATH=src python3 -m pdflocal text archivo.pdf`
3. Renombrar: primero dry-run `... rename archivo.pdf`; solo con el OK
   del usuario, `... rename archivo.pdf --apply` (nunca sobrescribe).

Reportá lo ausente como ausente: si el título o el autor no están en el
PDF, PDFLocal devuelve `null`, no lo inventes vos tampoco. Si el texto
sale vacío, decilo: puede ser un escaneo (sin OCR) o una fuente con
codificación propia.

Sin nube, sin claves, sin enviar datos fuera de la máquina.
