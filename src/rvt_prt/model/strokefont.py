"""AutoCAD's Simplex, the single-stroke font (simplex.shx) of the texts of many linked CAD files, as
a TrueType font made here, no such font being installed with Revit's files.

Its strokes are A. V. Hershey's Roman Simplex (NOTICE), which AutoCAD's follows: in an MEP model's
Revit prints most letters and digits have its advances to the unit. Drawn, as Revit draws them, as
outlines a 64th of the size thick. Its proportions there, x the size: capitals 0.743 (1522 / 2048), a
line 1.4013, its baseline 1.015 down it (`Pantry`: a 26.59 pt line, printed at 19.0 pt).
"""
import functools

from ..core import paths

FAMILY = "Simplex"
NAMES = ("simplex", "simplex.shx")
EM, CAPITAL, STROKE = 2048, 1522, 32  # font units, as in Revit's PDF
LINE, BASELINE = 1.4013, 1.015
CAPITAL_UNITS, BASE = 21, 9  # Hershey's: a capital's height, and the baseline's y (down)

# Hershey's encoding, a line for each character from the space to the tilde: its left and right
# edges, then its strokes' x and y, each a character's distance from R; " R" lifts the pen
GLYPHS = r'''
JZ
MWRFRT RRYQZR[SZRY
JZNFNM RVFVM
H]SBLb RYBRb RLOZO RKUYU
H\PBP_ RTBT_ RYIWGTFPFMGKIKKLMMNOOUQWRXSYUYXWZT[P[MZKX
F^[FI[ RNFPHPJOLMMKMIKIIJGLFNFPGSHVHYG[F RWTUUTWTYV[X[ZZ[X[VYTWT
E_\O\N[MZMYNXPVUTXRZP[L[JZIYHWHUISJRQNRMSKSIRGPFNGMIMKNNPQUXWZY[[[\Z\Y
MWRHQGRFSGSIRKQL
KYVBTDRGPKOPOTPYR]T`Vb
KYNBPDRGTKUPUTTYR]P`Nb
JZRFRR RMIWO RWIMO
E_RIR[ RIR[R
MWSZR[QZRYSZS\R^Q_
E_IR[R
MWRYQZR[SZRY
G][BIb
H\QFNGLJKOKRLWNZQ[S[VZXWYRYOXJVGSFQF
H\NJPISFS[
H\LKLJMHNGPFTFVGWHXJXLWNUQK[Y[
H\MFXFRNUNWOXPYSYUXXVZS[P[MZLYKW
H\UFKTZT RUFU[
H\WFMFLOMNPMSMVNXPYSYUXXVZS[P[MZLYKW
H\XIWGTFRFOGMJLOLTMXOZR[S[VZXXYUYTXQVOSNRNOOMQLT
H\YFO[ RKFYF
H\PFMGLILKMMONSOVPXRYTYWXYWZT[P[MZLYKWKTLRNPQOUNWMXKXIWGTFPF
H\XMWPURRSQSNRLPKMKLLINGQFRFUGWIXMXRWWUZR[P[MZLX
MWRMQNROSNRM RRYQZR[SZRY
MWRMQNROSNRM RSZR[QZRYSZS\R^Q_
F^ZIJRZ[
E_IO[O RIU[U
F^JIZRJ[
I[LKLJMHNGPFTFVGWHXJXLWNVORQRT RRYQZR[SZRY
E`WNVLTKQKOLNMMPMSNUPVSVUUVS RQKOMNPNSOUPV RWKVSVUXVZV\T]Q]O\L[JYHWGTFQFNGLHJJILHOHRIUJWLYNZQ[T[WZYYZX RXKWSWUXV
I[RFJ[ RRFZ[ RMTWT
G\KFK[ RKFTFWGXHYJYLXNWOTP RKPTPWQXRYTYWXYWZT[K[
H]ZKYIWGUFQFOGMILKKNKSLVMXOZQ[U[WZYXZV
G\KFK[ RKFRFUGWIXKYNYSXVWXUZR[K[
H[LFL[ RLFYF RLPTP RL[Y[
HZLFL[ RLFYF RLPTP
H]ZKYIWGUFQFOGMILKKNKSLVMXOZQ[U[WZYXZVZS RUSZS
G]KFK[ RYFY[ RKPYP
NVRFR[
JZVFVVUYTZR[P[NZMYLVLT
G\KFK[ RYFKT RPOY[
HYLFL[ RL[X[
F^JFJ[ RJFR[ RZFR[ RZFZ[
G]KFK[ RKFY[ RYFY[
G]PFNGLIKKJNJSKVLXNZP[T[VZXXYVZSZNYKXIVGTFPF
G\KFK[ RKFTFWGXHYJYMXOWPTQKQ
G]PFNGLIKKJNJSKVLXNZP[T[VZXXYVZSZNYKXIVGTFPF RSWY]
G\KFK[ RKFTFWGXHYJYLXNWOTPKP RRPY[
H\YIWGTFPFMGKIKKLMMNOOUQWRXSYUYXWZT[P[MZKX
JZRFR[ RKFYF
G]KFKULXNZQ[S[VZXXYUYF
I[JFR[ RZFR[
F^HFM[ RRFM[ RRFW[ R\FW[
H\KFY[ RYFK[
I[JFRPR[ RZFRP
H\YFK[ RKFYF RK[Y[
KYOBOb RPBPb ROBVB RObVb
KYKFY^
KYTBTb RUBUb RNBUB RNbUb
JZPLRITL RMORJWO RRJR[
JZJ]Z]
MWSFRGQIQKRLSKRJ
I\XMX[ RXPVNTMQMONMPLSLUMXOZQ[T[VZXX
H[LFL[ RLPNNPMSMUNWPXSXUWXUZS[P[NZLX
I[XPVNTMQMONMPLSLUMXOZQ[T[VZXX
I\XFX[ RXPVNTMQMONMPLSLUMXOZQ[T[VZXX
I[LSXSXQWOVNTMQMONMPLSLUMXOZQ[T[VZXX
MYWFUFSGRJR[ ROMVM
I\XMX]W`VaTbQbOa RXPVNTMQMONMPLSLUMXOZQ[T[VZXX
I\MFM[ RMQPNRMUMWNXQX[
NVQFRGSFREQF RRMR[
MWRFSGTFSERF RSMS^RaPbNb
IZMFM[ RWMMW RQSX[
NVRFR[
CaGMG[ RGQJNLMOMQNRQR[ RRQUNWMZM\N]Q][
I\MMM[ RMQPNRMUMWNXQX[
I\QMONMPLSLUMXOZQ[T[VZXXYUYSXPVNTMQM
H[LMLb RLPNNPMSMUNWPXSXUWXUZS[P[NZLX
I\XMXb RXPVNTMQMONMPLSLUMXOZQ[T[VZXX
KXOMO[ ROSPPRNTMWM
J[XPWNTMQMNNMPNRPSUTWUXWXXWZT[Q[NZMX
MYRFRWSZU[W[ ROMVM
I\MMMWNZP[S[UZXW RXMX[
JZLMR[ RXMR[
G]JMN[ RRMN[ RRMV[ RZMV[
J[MMX[ RXMM[
JZLMR[ RXMR[P_NaLbKb
J[XMM[ RMMXM RM[X[
KYTBRCQDPFPHQJRKSMSOQQ RRCQEQGRISJTLTNSPORSTTVTXSZR[Q]Q_Ra RQSSUSWRYQZP\P^Q`RaTb
NVRBRb
KYPBRCSDTFTHSJRKQMQOSQ RRCSESGRIQJPLPNQPURQTPVPXQZR[S]S_Ra RSSQUQWRYSZT\T^S`RaPb
F^IUISJPLONOPPTSVTXTZS[Q RISJQLPNPPQTTVUXUZT[Q[O
'''


def glyphs():
    """{character: (advance, [stroke [(x, y)]])}, font units, y up from the baseline."""
    k = CAPITAL / CAPITAL_UNITS
    out = {}
    for i, row in enumerate(GLYPHS.strip("\n").split("\n")):
        at = [ord(c) - ord("R") for c in row[:2]]
        strokes = [[((ord(s[j]) - ord("R") - at[0]) * k, (BASE - ord(s[j + 1]) + ord("R")) * k) for j in range(0, len(s) - 1, 2)]
                   for s in row[2:].split(" R") if s]
        out[chr(32 + i)] = (round((at[1] - at[0]) * k), strokes)
    return out


def _outline(strokes):
    """A TrueType glyph of strokes: their outline, STROKE thick."""
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from shapely.geometry import LineString, Point
    from shapely.geometry.polygon import orient
    from shapely.ops import unary_union
    pen = TTGlyphPen(None)
    if strokes:
        shape = unary_union([(LineString(s) if len(set(s)) > 1 else Point(s[0])).buffer(STROKE / 2, quad_segs=2) for s in strokes])
        for part in getattr(shape, "geoms", [shape]):
            part = orient(part, -1)  # TrueType's: filled on the right of its outlines
            for ring in (part.exterior, *part.interiors):
                points = [(round(x), round(y)) for x, y in ring.coords[:-1]]
                pen.moveTo(points[0])
                for p in points[1:]:
                    pen.lineTo(p)
                pen.closePath()
    return pen.glyph()


def _build(path):
    from fontTools.fontBuilder import FontBuilder
    chars = glyphs()
    names = {c: f"uni{ord(c):04X}" for c in chars}
    fb = FontBuilder(EM, isTTF=True)
    fb.setupGlyphOrder([".notdef", *names.values()])
    fb.setupCharacterMap({ord(c): n for c, n in names.items()})
    fb.setupGlyf({".notdef": _outline([]), **{names[c]: _outline(s) for c, (_a, s) in chars.items()}})
    fb.setupHorizontalMetrics({".notdef": (EM // 2, 0), **{names[c]: (a, 0) for c, (a, _s) in chars.items()}})
    ascent, descent = round(BASELINE * EM), round((BASELINE - LINE) * EM)
    fb.setupHorizontalHeader(ascent=ascent, descent=descent)
    fb.setupNameTable({"familyName": FAMILY, "styleName": "Regular", "fullName": FAMILY, "psName": FAMILY})
    fb.setupOS2(sTypoAscender=ascent, sTypoDescender=descent, usWinAscent=ascent, usWinDescent=-descent)
    fb.setupPost()
    fb.save(path)


@functools.cache
def file():
    """The font's file, made in the cache folder where it is not there; None where none can be written."""
    import hashlib
    import os
    stamp = hashlib.sha1(open(__file__, "rb").read()).hexdigest()[:10]
    f = paths.CACHE / "fonts" / f"simplex-{stamp}.ttf"
    try:
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            part = f.with_suffix(f".{os.getpid()}")  # the sheet processes may each make it
            _build(str(part))
            part.replace(f)
    except OSError:
        return None
    return str(f)
