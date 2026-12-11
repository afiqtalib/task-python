import io

import pytest
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

from claim_form import config, vector_logo

SVG_LOGOS = [c for c in config.COMPANIES if c.logo_file]


@pytest.mark.parametrize("company", SVG_LOGOS, ids=lambda c: c.key)
def test_company_logo_files_load(company):
    logo = vector_logo.load(company.logo_file)
    assert logo.width > 0 and logo.height > 0
    assert len(logo.shapes) >= 5
    for shape in logo.shapes:
        assert shape.commands[0][0] == "M" and shape.commands[-1][0] == "Z"
        for op, args in shape.commands:   # every point stays inside the drawing area
            for x, y in zip(args[::2], args[1::2]):
                assert logo.min_x - 1 <= x <= logo.min_x + logo.width + 1
                assert logo.min_y - 1 <= y <= logo.min_y + logo.height + 1


@pytest.mark.parametrize("company", SVG_LOGOS, ids=lambda c: c.key)
def test_logo_draws_as_vector_paths(company):
    buf = io.BytesIO()
    canvas = Canvas(buf)
    vector_logo.draw(canvas, vector_logo.load(company.logo_file), 100, 100, 60, 60)
    canvas.showPage()
    canvas.save()
    page = PdfReader(io.BytesIO(buf.getvalue())).pages[0]
    assert len(page.images) == 0
    content = page.get_contents().get_data().decode("latin-1")
    assert content.count(" c\n") + content.count(" c ") > 100   # bezier curves, not a picture


@pytest.mark.parametrize("body, problem", [
    ('<path fill="#ff0000" d="M0 0l10 0 0 10Z"/>', "unsupported path command 'l'"),
    ('<path fill="#ff0000" d="M0 0L10Z"/>', "needs 2 numbers"),
    ('<path fill="red" d="M0 0L10 0 10 10Z"/>', "fill must be a #rrggbb colour"),
    ('<rect width="5" height="5"/>', "unsupported element rect"),
    ('<g><path fill="#ff0000" d="M0 0L1 1Z"/></g>', "unsupported element g"),
])
def test_anything_unexpected_is_refused(tmp_path, body, problem):
    path = tmp_path / "logo.svg"
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">{body}</svg>')
    with pytest.raises(ValueError, match=problem):
        vector_logo.load(path)
