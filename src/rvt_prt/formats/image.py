"""Sheets as image files, as Revit's Export Image writes them: `rvt-prt print -f png|jpg|tif`.

Each sheet's finished PDF page (render.write's pages) is drawn at the print's pixels an inch
(DEFAULT_DPI without one) on white, grey where the print's colours are black or grey. PNG and TIFF
are written here from the page drawn in strips (pdf.page_strips), each deflated as it is made, so
that a large sheet's whole image is never in memory at once (Snowdon's 42 x 30 in at 300 dpi: 113
megapixels, 340 MB as RGB). MuPDF antialiases an edge a little differently in a strip than in the
page drawn whole: Snowdon's M101 at 300 dpi, 65,095 of its 340 million samples by up to 11 levels
of 255, along edges across rows 3672 to 8650, not gathered at the strips' joins. JPEG is written by
PyMuPDF from the page drawn whole. Each file records its resolution (PNG pHYs, TIFF XResolution),
so it prints at the sheet's size.
"""
import pathlib
import struct
import zlib

from .. import pdf

FORMATS = {"png": "png", "jpg": "jpg", "tif": "tif"}  # format: file extension
DEFAULT_DPI = 150  # Revit's Export Image's resolution choices run 72 to 600; 150 a sheet's lines kept legible
JPEG_QUALITY = 90


def write(page_bytes, path, fmt, dpi=None, grey=False, strip_pixels=16_000_000):
    """The first page of the PDF `page_bytes` to the image file `path` in `fmt` ("png", "jpg",
    "tif") at `dpi` (DEFAULT_DPI without one), PNG and TIFF drawn in strips of at most
    `strip_pixels`."""
    dpi = dpi or DEFAULT_DPI
    path = pathlib.Path(path)
    if fmt == "jpg":
        path.write_bytes(pdf.page_jpeg(page_bytes, dpi, grey, JPEG_QUALITY))
        return
    # each strip deflated as it is drawn: PNG one stream across them, TIFF a stream each
    width, height, deflated = 0, 0, []
    z = zlib.compressobj(6)
    for w, h, samples in pdf.page_strips(page_bytes, dpi, grey, strip_pixels):
        width, height = w, height + h
        deflated.append((h, z.compress(_png_rows(samples, w * (1 if grey else 3))) if fmt == "png"
                         else zlib.compress(samples, 6)))
    if fmt == "png":
        path.write_bytes(_png(width, height, grey, dpi, b"".join(d for _h, d in deflated) + z.flush()))
    else:
        path.write_bytes(_tiff(width, height, grey, dpi, deflated))


def _png_rows(samples, stride):
    """A strip's rows as PNG's image data takes them: each led by its filter byte (0, none)."""
    return b"".join(b"\0" + samples[i:i + stride] for i in range(0, len(samples), stride))


def _chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def _png(width, height, grey, dpi, data):
    """A PNG file of 8-bit RGB or grey rows, `data` their deflated image data (each row led by
    its filter byte)."""
    per_metre = round(dpi / 0.0254)
    return (b"\x89PNG\r\n\x1a\n"
            + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0 if grey else 2, 0, 0, 0))
            + _chunk(b"pHYs", struct.pack(">IIB", per_metre, per_metre, 1))
            + _chunk(b"IDAT", data) + _chunk(b"IEND", b""))


def _tiff(width, height, grey, dpi, strips):
    """A baseline TIFF (little-endian) of 8-bit RGB or grey pixels, a Deflate-compressed strip
    (Compression 8) for each of `strips` ((rows, deflated pixels)), RowsPerStrip the first's rows."""
    samples = 1 if grey else 3
    body = [d for _h, d in strips]
    offset = 8
    offsets = []
    for b in body:
        offsets.append(offset)
        offset += len(b)
    extra = bytearray()  # values too big for their tag: after the strips, before the directory

    def place(data):
        at = offset + len(extra)
        extra.extend(data)
        if len(extra) % 2:
            extra.append(0)
        return at

    def longs(values):
        return place(struct.pack(f"<{len(values)}I", *values)) if len(values) > 1 else values[0]

    resolution = place(struct.pack("<II", dpi, 1))
    bits = place(struct.pack("<3H", 8, 8, 8)) if samples == 3 else 8
    tags = [(256, 4, 1, width), (257, 4, 1, height), (258, 3, samples, bits), (259, 3, 1, 8),
            (262, 3, 1, 1 if grey else 2), (273, 4, len(body), longs(offsets)), (277, 3, 1, samples),
            (278, 4, 1, strips[0][0]), (279, 4, len(body), longs([len(b) for b in body])),
            (282, 5, 1, resolution), (283, 5, 1, resolution), (284, 3, 1, 1), (296, 3, 1, 2)]
    directory = offset + len(extra)
    ifd = struct.pack("<H", len(tags)) + b"".join(
        struct.pack("<HHI", tag, kind, count) + (struct.pack("<HH", value, 0) if kind == 3 and count == 1
                                                  else struct.pack("<I", value))
        for tag, kind, count, value in tags) + struct.pack("<I", 0)
    return b"II*\0" + struct.pack("<I", directory) + b"".join(body) + bytes(extra) + ifd
