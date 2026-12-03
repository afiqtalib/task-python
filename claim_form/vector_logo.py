"""Company logos stored as flat-colour SVG, drawn as vectors on the PDF.

The web page shows the same SVG files directly, so the screen and the paper
always match. Only the small SVG subset the logo files use is understood:
``<svg viewBox>`` with ``<path>`` elements that have a ``fill`` colour
(``#rrggbb``), an optional ``fill-rule="evenodd"``, an optional ``stroke-width``
(the stroke uses the fill colour; it closes hairline gaps between neighbouring
shapes) and path data made of absolute ``M``, ``L``, ``C`` and ``Z`` commands.
Anything else raises ``ValueError`` rather than printing a wrong logo.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import FILL_EVEN_ODD, FILL_NON_ZERO, Canvas

_SVG_NS = "{http://www.w3.org/2000/svg}"
_TOKENS = re.compile(r"[A-Za-z]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_ARGS = {"M": 2, "L": 2, "C": 6, "Z": 0}
_COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass(frozen=True)
class Shape:
    fill: str
    even_odd: bool
    stroke_width: float
    commands: tuple[tuple[str, tuple[float, ...]], ...]


@dataclass(frozen=True)
class VectorLogo:
    min_x: float
    min_y: float
    width: float
    height: float
    shapes: tuple[Shape, ...]


def _commands(d: str) -> tuple[tuple[str, tuple[float, ...]], ...]:
    tokens = _TOKENS.findall(d)
    out, i = [], 0
    while i < len(tokens):
        op = tokens[i]
        if op not in _ARGS:
            raise ValueError(f"unsupported path command {op!r}")
        n = _ARGS[op]
        args = tokens[i + 1:i + 1 + n]
        if len(args) != n or any(a.isalpha() for a in args):
            raise ValueError(f"path command {op!r} needs {n} numbers")
        out.append((op, tuple(float(a) for a in args)))
        i += 1 + n
    if not out or out[0][0] != "M":
        raise ValueError("path data must start with M")
    return tuple(out)


@lru_cache(maxsize=None)
def load(path: Path) -> VectorLogo:
    root = ET.parse(path).getroot()
    if root.tag != _SVG_NS + "svg":
        raise ValueError(f"{path.name}: not an SVG file")
    min_x, min_y, width, height = (float(v) for v in root.get("viewBox", "").replace(",", " ").split())
    shapes = []
    for el in root.iter():
        if el.tag == _SVG_NS + "svg":
            continue
        if el.tag != _SVG_NS + "path":
            raise ValueError(f"{path.name}: unsupported element {el.tag.removeprefix(_SVG_NS)}")
        fill = el.get("fill", "")
        if not _COLOUR.match(fill):
            raise ValueError(f"{path.name}: fill must be a #rrggbb colour, not {fill!r}")
        shapes.append(Shape(
            fill=fill,
            even_odd=el.get("fill-rule") == "evenodd",
            stroke_width=float(el.get("stroke-width", 0)),
            commands=_commands(el.get("d", "")),
        ))
    if not shapes:
        raise ValueError(f"{path.name}: no shapes")
    return VectorLogo(min_x, min_y, width, height, tuple(shapes))


def draw(canvas: Canvas, logo: VectorLogo, x: float, y: float, width: float, height: float) -> None:
    """Fit the logo into the box (PDF points, x/y = bottom-left), centred, keeping its proportions."""
    scale = min(width / logo.width, height / logo.height)
    canvas.saveState()
    # SVG y points down, PDF y points up
    canvas.translate(x + (width - logo.width * scale) / 2, y + (height + logo.height * scale) / 2)
    canvas.scale(scale, -scale)
    canvas.translate(-logo.min_x, -logo.min_y)
    canvas.setLineJoin(1)
    for shape in logo.shapes:
        path = canvas.beginPath()
        for op, a in shape.commands:
            if op == "M":
                path.moveTo(*a)
            elif op == "L":
                path.lineTo(*a)
            elif op == "C":
                path.curveTo(*a)
            else:
                path.close()
        colour = HexColor(shape.fill)
        canvas.setFillColor(colour)
        if shape.stroke_width:
            canvas.setStrokeColor(colour)
            canvas.setLineWidth(shape.stroke_width)
        canvas.drawPath(path, stroke=1 if shape.stroke_width else 0, fill=1,
                        fillMode=FILL_EVEN_ODD if shape.even_odd else FILL_NON_ZERO)
    canvas.restoreState()
