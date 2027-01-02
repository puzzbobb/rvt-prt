"""Numbers as Revit prints them: a value in Revit's internal units (feet, amperes, ...) in a
display unit, rounded to its accuracy, with its symbol.

A parameter's kind of value is its spec (ParamDefValue m_specTypeId, e.g.
"autodesk.spec.aec.electrical:current-1.0.0"); how it is shown is a FormatOptions
(m_unitTypeId, m_symbolTypeId, m_accuracy, m_bUseDefault): a schedule field's own, or with
m_bUseDefault the project's for the spec (UnitsElem: [{first: spec, second: FormatOptions}]).
"""
import functools
import math
import re

# display unit -> how many of it make one internal unit
UNITS = {
    "feet": 1.0, "inches": 12.0, "meters": 0.3048, "centimeters": 30.48, "millimeters": 304.8,
    "squareFeet": 1.0, "squareMeters": 0.3048 ** 2, "squareCentimeters": 30.48 ** 2, "squareMillimeters": 304.8 ** 2,
    "cubicFeet": 1.0, "cubicMeters": 0.3048 ** 3, "liters": 304.8 ** 3 / 1e6,
    "amperes": 1.0, "kiloamperes": 1e-3, "milliamperes": 1e3,
    "degrees": 180 / math.pi,
    "percentage": 100.0, "fixed": 1.0, "general": 1.0,
}
FEET_INCHES = "feetFractionalInches"  # 5' - 6 1/2", see feet_inches
FRACTIONAL_INCHES = "fractionalInches"  # 18 1/2", its accuracy in inches (Snowdon's duct and pipe sizes)
# symbol type -> its text
SYMBOLS = {"ampere": "A", "kA": "kA", "mA": "mA", "mm": "mm", "cm": "cm", "m": "m", "mSup2": "m²", "mSup3": "m³", "ftSup2": "ft²", "ftSup3": "ft³",
           "sf": "SF", "cf": "CF", "ft": "'", "inchDoubleQuote": "\"",
           "percent": "%", "degree": "°"}
CLOSE = ("'", "\"", "°")  # the symbols set against the number


def _name(type_id):
    """"autodesk.unit.unit:kiloamperes-1.0.1" -> "kiloamperes"."""
    m = re.match(r"[^:]*:([^-]+)", type_id or "")
    return m.group(1) if m else ""


def spec_key(type_id):
    """A spec's id without its version: "autodesk.spec.aec.electrical:current"."""
    return (type_id or "").rsplit("-", 1)[0]


def format_options(fields):
    """(unit, symbol, accuracy) of a FormatOptions' fields."""
    return (_name(fields.get("m_unitTypeId", {}).get("m_typeId")), _name(fields.get("m_symbolTypeId", {}).get("m_typeId")),
            fields.get("m_accuracy") or 1.0)


@functools.cache
def project_formats(path):
    """{spec key: (unit, symbol, accuracy)} of the project's units (UnitsElem)."""
    from ..core import objgraph
    out = {}

    def walk(v):
        if isinstance(v, dict):
            first, second = v.get("first"), v.get("second")
            if isinstance(first, dict) and isinstance(second, dict) and "m_unitTypeId" in second:
                out[spec_key(first.get("m_typeId"))] = format_options(second)
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    for _eid, g in objgraph.elements(str(path), ("UnitsElem",)):
        for o in g.objects:
            walk(o.fields)
    return out


def format_number(value, fmt, no_trailing=False):
    """A value in internal units as text in format `fmt` (unit, symbol, accuracy); its plain
    number where the unit is not known. `no_trailing` leaves out the decimals' last zeros (82.5
    to the hundredth, not 82.50: m_bSuppressTrailingZeros)."""
    unit, symbol, accuracy = fmt if fmt else ("", "", 1.0)
    if unit == FRACTIONAL_INCHES:
        return _fractional(value * 12, accuracy) + SYMBOLS.get(symbol, "")
    factor = UNITS.get(unit)
    if factor is None:
        return f"{value:g}"
    v = value * factor
    digits = max(0, -int(math.floor(math.log10(accuracy) + 1e-9))) if accuracy and accuracy < 1 else 0
    v = round(v / accuracy) * accuracy if accuracy else v
    text = f"{v:.{digits}f}"
    if no_trailing and digits:
        text = text.rstrip("0").rstrip(".")
    sym = SYMBOLS.get(symbol, "")
    return f"{text} {sym}" if sym and sym not in CLOSE else text + sym


def _fractional(value, accuracy):
    """A number to the nearest `accuracy` (a half, a quarter, ...) as a whole and a fraction: 1 1/2."""
    parts = max(1, round(1 / accuracy)) if accuracy else 1
    step = accuracy if accuracy and accuracy > 1 else 1  # over a whole: steps of it
    n = round(abs(value) / step) * round(step) if parts == 1 else round(abs(value) * parts)
    whole, over = divmod(n, parts)
    shared = math.gcd(over, parts)
    text = " ".join(([str(whole)] if whole or not over else []) + ([f"{over // shared}/{parts // shared}"] if over else []))
    return f"-{text}" if value < 0 and n else text


def feet_inches(value, accuracy, no_zero=False, tight=False):
    """Feet as Revit's feet and fractional inches, 5' - 6 1/2", rounded to `accuracy` (feet:
    1/192 is a sixteenth of an inch). `no_zero` leaves 0' out (6 1/2"), `tight` the spaces around
    the dash (5'-6 1/2")."""
    parts = max(1, round(1 / (accuracy * 12))) if accuracy else 1  # to the inch
    step = max(accuracy * 12, 1.0) if accuracy else 1.0  # an accuracy over an inch: whole steps of it
    n = round(abs(value) * 12 / step) * round(step) if parts == 1 else round(abs(value) * 12 * parts)
    feet, rest = divmod(n, 12 * parts)
    inches, over = divmod(rest, parts)
    text = str(inches)
    if over:
        shared = math.gcd(over, parts)
        fraction = f"{over // shared}/{parts // shared}"
        text = f"{inches} {fraction}" if inches or feet or not no_zero else fraction
    sign = "-" if value < 0 and n else ""
    if no_zero and not feet:
        return f'{sign}{text}"'
    return f"{sign}{feet}'{'-' if tight else ' - '}{text}\""
