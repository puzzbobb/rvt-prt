"""What a PDF/A-2b file holds beyond a PDF (print --pdfa): an sRGB output intent's ICC profile and
the XMP metadata packet that repeats the document information. Written here from the standards
(ISO 19005-2, ICC.1:2001-04 for a version 2 profile, IEC 61966-2-1 for sRGB), no file read: the
PDF writing is pdf.document_info's.
"""
import struct
from xml.sax.saxutils import escape

SRGB = "sRGB IEC61966-2.1"
_D50 = (0.9642, 1.0, 0.8249)  # the profile connection space's white
_D65 = (0.9505, 1.0, 1.0891)  # sRGB's white, as the media white point
_PRIMARIES = ((0.4361, 0.2225, 0.0139), (0.3851, 0.7169, 0.0971), (0.1431, 0.0606, 0.7141))  # red, green, blue, D50


def _s15(v):
    return struct.pack(">i", round(v * 65536))


def _xyz(x, y, z):
    return b"XYZ \0\0\0\0" + _s15(x) + _s15(y) + _s15(z)


def _srgb_curve(n=1024):
    """sRGB's transfer curve (IEC 61966-2-1) as `n` samples, encoded value to linear light."""
    out = []
    for i in range(n):
        v = i / (n - 1)
        lin = v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        out.append(min(65535, round(lin * 65535)))
    return b"curv\0\0\0\0" + struct.pack(f">I{n}H", n, *out)


def _desc(text):
    ascii_ = text.encode("ascii") + b"\0"
    return b"desc\0\0\0\0" + struct.pack(">I", len(ascii_)) + ascii_ + b"\0" * 4 + b"\0" * 4 + b"\0" * 2 + b"\0" + b"\0" * 67


def srgb_profile():
    """A version 2 display profile of sRGB: its primaries adapted to D50 and its transfer curve."""
    curve = _srgb_curve()
    tags = [(b"desc", _desc(SRGB)), (b"cprt", b"text\0\0\0\0No copyright, use freely\0"), (b"wtpt", _xyz(*_D65)),
            (b"rXYZ", _xyz(*_PRIMARIES[0])), (b"gXYZ", _xyz(*_PRIMARIES[1])), (b"bXYZ", _xyz(*_PRIMARIES[2])),
            (b"rTRC", curve), (b"gTRC", curve), (b"bTRC", curve)]
    table_size = 4 + 12 * len(tags)
    offset, entries, data, placed = 128 + table_size, [], b"", {}
    for sig, body in tags:
        if body not in placed:  # the three curves one tag's data
            placed[body] = offset + len(data)
            data += body + b"\0" * (-len(body) % 4)
        entries.append(struct.pack(">4sII", sig, placed[body], len(body)))
    size = 128 + table_size + len(data)
    header = (struct.pack(">I", size) + b"\0" * 4 + bytes([2, 0x10, 0, 0]) + b"mntrRGB XYZ "
              + struct.pack(">6H", 2000, 1, 1, 0, 0, 0) + b"acsp" + b"\0" * 24 + struct.pack(">I", 0)
              + _s15(_D50[0]) + _s15(_D50[1]) + _s15(_D50[2]) + b"\0" * 4 + b"\0" * 16 + b"\0" * 28)
    assert len(header) == 128
    return header + struct.pack(">I", len(tags)) + b"".join(entries) + data


def xmp(title, author, subject, keywords, creator, producer, date):
    """The XMP packet of a PDF/A-2b file: its part and conformance, and the document information
    (each value as the Info dictionary holds it; `date` an ISO 8601 time) that PDF/A requires the
    two to agree on."""
    e = lambda s: escape(s or "")
    alt = lambda tag, s: f"<{tag}><rdf:Alt><rdf:li xml:lang=\"x-default\">{e(s)}</rdf:li></rdf:Alt></{tag}>" if s else ""
    creator_ = f"<dc:creator><rdf:Seq><rdf:li>{e(author)}</rdf:li></rdf:Seq></dc:creator>" if author else ""
    keywords_ = f"<pdf:Keywords>{e(keywords)}</pdf:Keywords>" if keywords else ""
    tool = f"<xmp:CreatorTool>{e(creator)}</xmp:CreatorTool>" if creator else ""
    return ("<?xpacket begin=\"\ufeff\" id=\"W5M0MpCehiHzreSzNTczkc9d\"?>\n"
            "<x:xmpmeta xmlns:x=\"adobe:ns:meta/\"><rdf:RDF xmlns:rdf=\"http://www.w3.org/1999/02/22-rdf-syntax-ns#\">"
            "<rdf:Description rdf:about=\"\" xmlns:pdfaid=\"http://www.aiim.org/pdfa/ns/id/\" "
            "xmlns:dc=\"http://purl.org/dc/elements/1.1/\" xmlns:xmp=\"http://ns.adobe.com/xap/1.0/\" "
            "xmlns:pdf=\"http://ns.adobe.com/pdf/1.3/\">"
            "<pdfaid:part>2</pdfaid:part><pdfaid:conformance>B</pdfaid:conformance>"
            "<dc:format>application/pdf</dc:format>"
            + alt("dc:title", title) + creator_ + alt("dc:description", subject) + keywords_
            + f"<pdf:Producer>{e(producer)}</pdf:Producer>" + tool
            + f"<xmp:CreateDate>{date}</xmp:CreateDate><xmp:ModifyDate>{date}</xmp:ModifyDate>"
            "</rdf:Description></rdf:RDF></x:xmpmeta>\n" + " " * 2000 + "\n<?xpacket end=\"w\"?>")

