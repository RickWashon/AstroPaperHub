"""Bounded PDF parsing subprocess. Input/output are local pipes, never network."""
import io
import json
import logging
import resource
import sys
import pypdf
from pypdf import PdfReader
from pypdf.errors import PdfReadError


def parse(content: bytes) -> dict:
    if not content.startswith(b'%PDF-'):
        return {'error':'File does not have a PDF header'}
    warnings=[]
    class CaptureWarnings(logging.Handler):
        def emit(self,record):
            warnings.append(record.getMessage())
    logger=logging.getLogger('pypdf')
    capture=CaptureWarnings(level=logging.WARNING)
    logger.addHandler(capture)
    try:
        reader = PdfReader(io.BytesIO(content), strict=True)
        if reader.is_encrypted:
            return {'error':'Encrypted PDFs are not supported'}
        count = len(reader.pages)
        if not 1 <= count <= 300:
            return {'error':'PDF must contain between 1 and 300 pages'}
        texts = []
        for page in reader.pages:
            text = page.extract_text() or ''
            # PostgreSQL text cannot represent NUL; preserve a stable replacement.
            text = text.replace('\x00', '\ufffd')
            if len(text) > 200000:
                return {'error':'Extracted page text exceeds the 200000-character limit'}
            texts.append(text)
        if sum(map(len,texts)) > 4000000:
            return {'error':'Extracted document text exceeds the 4000000-character limit'}
        return {'page_texts':texts, 'extraction_warnings':warnings, 'extractor':f'pypdf/{pypdf.__version__};plain;nul-replacement-v1'}
    except PdfReadError:
        return {'error':'Invalid or damaged PDF structure'}
    finally:
        logger.removeHandler(capture)


def main():
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CPU, (30,30))
    try:
        result = parse(sys.stdin.buffer.read())
    except MemoryError:
        result = {'error':'PDF parsing exceeded the memory limit'}
    print(json.dumps(result))


if __name__ == '__main__':
    main()
