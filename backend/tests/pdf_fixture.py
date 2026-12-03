"""Self-authored actual PDF bytes; no copyrighted paper or fabricated API response."""
from io import BytesIO
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject


def make_pdf(text='AstroPaperHub evidence fixture', pages=2, encrypted=False):
    writer=PdfWriter()
    font=writer._add_object(DictionaryObject({NameObject('/Type'):NameObject('/Font'),
        NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')}))
    for number in range(pages):
        page=writer.add_blank_page(width=400,height=500)
        if text is None:
            continue
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):font})})
        stream=DecodedStreamObject()
        escaped=text.replace('\\','\\\\').replace('(','\\(').replace(')','\\)')
        stream.set_data(f'BT /F1 14 Tf 30 450 Td ({escaped} page {number+1}) Tj ET'.encode('ascii'))
        page[NameObject('/Contents')]=writer._add_object(stream)
    if encrypted:writer.encrypt('test-password')
    buffer=BytesIO();writer.write(buffer)
    return buffer.getvalue()
