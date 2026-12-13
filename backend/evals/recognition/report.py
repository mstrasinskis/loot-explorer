"""The HTML report of a recognition eval run, for the check by eye.

    uv run python -m evals.recognition.report results/<folder> [--against results/<folder>]

Per photo, the report shows the photo with each model's boxes, then a table with a row per object
and a column per model, whose cells show the item of every round as that model cropped it, with
its notes and metadata. The run writes report.html itself. This command renders it again
from metrics.json and the photos, and with --against puts the models of another run beside this
run's, to compare two runs of one model, before and after a prompt change for example. Git
ignores the reports, because the embedded images make them a few megabytes.
"""

import argparse
import base64
import html
import io
import json
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from app.recognition.constants import MIN_NOTES
from evals.recognition.compare import (
    AGREEMENT_IOU,
    FIGURE_HEADERS,
    Call,
    PhotoComparison,
    Row,
    compare,
    figure_cells,
    figures,
    from_record,
    sides_of,
)

EVAL_DIR = Path(__file__).resolve().parent
# The crop shows this much of the box's size around it
CROP_PADDING = 0.06
CROP_SIZE = 320
PHOTO_SIZE = 1000
JPEG_QUALITY = 80
BOX_COLOR = (225, 29, 72)

STYLE = """
body { font: 14px/1.4 system-ui, sans-serif; margin: 16px 24px; color: #222; }
h1 { font-size: 22px; }
h2 { font-size: 18px; margin-top: 32px; }
h2 small { font-weight: normal; color: #666; margin-left: 8px; }
dl.notes { display: grid; grid-template-columns: max-content 1fr; gap: 2px 12px; margin: 12px 0; }
dl.notes dt { font-weight: bold; }
dl.notes dd { margin: 0; }
table { border-collapse: collapse; }
th, td { text-align: left; vertical-align: top; padding: 6px 10px; border-top: 1px solid #ddd; }
table.figures td { white-space: nowrap; }
.legend { max-width: 70em; color: #444; }
.toggle { display: inline-block; margin: 8px 0 16px; padding: 6px 10px; background: #f3f4f6;
  border-radius: 6px; }
.only-flagged tr.clean { display: none; }
.flag { display: inline-block; background: #fde68a; color: #4a3600; border-radius: 4px;
  padding: 0 6px; font-size: 12px; margin: 2px 4px 2px 0; }
.overlays { display: flex; flex-wrap: wrap; gap: 16px; }
.overlays figure { flex: 1 1 480px; min-width: 320px; margin: 0; }
.overlays figcaption { font-weight: bold; margin-bottom: 4px; }
.photo { position: relative; }
.photo img { display: block; width: 100%; height: auto; }
.box { position: absolute; box-sizing: border-box; border: 2px solid #e11d48; }
.box.r2 { border-style: dashed; }
.box.r3 { border-style: dotted; }
.box span { position: absolute; top: -16px; left: -2px; font-size: 11px; line-height: 14px;
  padding: 0 4px; background: #e11d48; color: #fff; }
table.rows { width: 100%; margin-top: 12px; }
table.rows td.num { white-space: nowrap; width: 1%; }
table.rows td.num b { display: block; font-size: 16px; }
.call { display: flex; gap: 12px; margin: 6px 0 12px; }
.call .round { flex: none; width: 4.5em; color: #666; font-size: 12px; }
.crop { flex: none; max-width: 320px; max-height: 320px; border: 1px solid #ddd; }
.item ul { margin: 4px 0; padding-left: 18px; }
.meta { color: #555; font-size: 13px; }
.none { color: #999; font-style: italic; margin: 0; }
"""

SCRIPT = """
document.getElementById("only-flagged").addEventListener("change", (event) => {
  document.body.classList.toggle("only-flagged", event.target.checked);
});
"""


def load_run(folder: Path) -> dict[str, Any]:
    return json.loads((folder / "metrics.json").read_text(encoding="utf-8"))


def calls_of(
    document: dict[str, Any], side_of: Callable[[str], str] = lambda model: model
) -> list[Call]:
    """The calls of a run, each on the side that `side_of` gives its model."""
    return [from_record(record, side_of(record["model"])) for record in document["calls"]]


def run_notes(document: dict[str, Any]) -> list[tuple[str, str]]:
    """What the report says about a run above the table."""
    notes = [
        ("Baseline", f"{document['baseline']}, the configured model"),
        ("Candidate", document["candidate"]),
        ("Prompt hash", document["prompt_hash"]),
        (
            "Rounds",
            f"{document['runs_per_photo']} per photo and model, {document['calls_made']} of "
            f"{document['planned_calls']} calls made",
        ),
        ("Timeout", f"{document['timeout_seconds']:g} s per call"),
        ("Cost", f"${document['spent_usd']:.4f}, with a cap of ${document['max_cost_usd']:.2f}"),
    ]
    if document["stopped_at_cost_cap"]:
        notes.append(("Stopped", "The cost cap stopped the eval early."))
    return notes


def render_run(document: dict[str, Any], photos: dict[str, bytes]) -> str:
    """The report of one run, with a column per model."""
    title = f"Recognition eval, {document['date']}"
    return render(title, run_notes(document), calls_of(document), photos)


def render(
    title: str, notes: Sequence[tuple[str, str]], calls: Sequence[Call], photos: dict[str, bytes]
) -> str:
    """The report of the calls, with a column per side. `photos` holds each photo's bytes."""
    sides = sides_of(calls)
    comparisons = compare(calls)
    images = {comparison.photo: _open(photos[comparison.photo]) for comparison in comparisons}
    parts = [
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        f"<title>{_esc(title)}</title>",
        f"<style>{STYLE}</style>",
        "</head>",
        "<body>",
        f"<h1>{_esc(title)}</h1>",
        '<dl class="notes">'
        + "".join(f"<dt>{_esc(label)}</dt><dd>{_esc(text)}</dd>" for label, text in notes)
        + "</dl>",
        _figures_table(sides, calls),
        _legend(),
        '<label class="toggle"><input type="checkbox" id="only-flagged"> Only the flagged rows'
        "</label>",
        *(
            _photo_section(comparison, sides, images[comparison.photo])
            for comparison in comparisons
        ),
        f"<script>{SCRIPT}</script>",
        "</body>",
        "</html>",
    ]
    return "\n".join(parts) + "\n"


def _esc(text: object) -> str:
    return html.escape(str(text))


def _figures_table(sides: Sequence[str], calls: Sequence[Call]) -> str:
    head = "<tr><th>Model</th>" + "".join(f"<th>{header}</th>" for header in FIGURE_HEADERS)
    body = ""
    for side in sides:
        cells = figure_cells(figures([call for call in calls if call.side == side]))
        body += f"<tr><td>{_esc(side)}</td>" + "".join(f"<td>{_esc(c)}</td>" for c in cells)
    return f'<table class="figures"><thead>{head}</tr></thead><tbody>{body}</tbody></table>'


def _legend() -> str:
    flag = '<span class="flag">{}</span>'
    return (
        '<p class="legend"><b>Flags.</b> Between the models: '
        f"{flag.format('boxes differ')}, the boxes of the object overlap below an IoU of "
        f"{AGREEMENT_IOU:g}, and {flag.format('category differs')}. Per model: "
        f"{flag.format('missed')}, the model found the object in no round; "
        f"{flag.format('unstable')}, its rounds disagree on the box or the category, or found "
        f"the object only in some; {flag.format('few notes')}, fewer than {MIN_NOTES}. "
        "<b>Boxes</b> on the photos: a solid line is round 1, a dashed line round 2 and a dotted "
        "line a later round. The number is the row.</p>"
    )


def _photo_section(comparison: PhotoComparison, sides: Sequence[str], image: Image.Image) -> str:
    rows = comparison.rows
    heading = (
        f"<h2>{_esc(comparison.photo)} <small>{len(rows)} rows, {comparison.flagged} flagged"
        "</small></h2>"
    )
    photo_url = _data_url(_fit(image, PHOTO_SIZE))
    overlays = ""
    for side in sides:
        boxes = "".join(
            _box_div(cell.item["box_2d"], cell.round, number)
            for number, row in enumerate(rows, 1)
            for cell in row.cells_of(side)
            if cell.item is not None
        )
        overlays += (
            f"<figure><figcaption>{_esc(side)}</figcaption>"
            f'<div class="photo"><img src="{photo_url}" alt="">{boxes}</div></figure>'
        )
    head = "<tr><th>#</th>" + "".join(f"<th>{_esc(side)}</th>" for side in sides) + "</tr>"
    body = "".join(_row_html(number, row, sides, image) for number, row in enumerate(rows, 1))
    return (
        f'<section>{heading}<div class="overlays">{overlays}</div>'
        f'<table class="rows"><thead>{head}</thead><tbody>{body}</tbody></table></section>'
    )


def _box_div(box: Sequence[float], round_number: int, number: int) -> str:
    ymin, xmin, ymax, xmax = box
    style = (
        f"top:{ymin / 10:.2f}%;left:{xmin / 10:.2f}%;"
        f"height:{(ymax - ymin) / 10:.2f}%;width:{(xmax - xmin) / 10:.2f}%"
    )
    return f'<div class="box r{min(round_number, 3)}" style="{style}"><span>{number}</span></div>'


def _flags(flags: Iterable[str]) -> str:
    return "".join(f'<span class="flag">{_esc(flag)}</span>' for flag in sorted(flags))


def _row_html(number: int, row: Row, sides: Sequence[str], image: Image.Image) -> str:
    agreement = "" if row.agreement is None else f"<small>IoU {row.agreement:.2f}</small>"
    cells = "".join(_cell_html(row, side, image) for side in sides)
    return (
        f'<tr class="{"flagged" if row.flagged else "clean"}">'
        f'<td class="num"><b>{number}</b>{_flags(row.flags)}{agreement}</td>{cells}</tr>'
    )


def _cell_html(row: Row, side: str, image: Image.Image) -> str:
    calls = ""
    for cell in row.cells_of(side):
        if cell.item is None:
            text = f"call failed: {_esc(cell.error)}" if cell.error else "not found"
            content = f'<p class="none">{text}</p>'
        else:
            content = (
                f'<img class="crop" src="{_crop_url(image, cell.item["box_2d"])}" alt="">'
                f"{_item_html(cell.item)}"
            )
        calls += f'<div class="call"><div class="round">Round {cell.round}</div>{content}</div>'
    return f"<td>{_flags(row.side_flags.get(side, ()))}{calls}</td>"


def _item_html(item: dict[str, Any]) -> str:
    """The item's fields. A run from before the notes has a description, tags, a material, a
    weight and dimensions, and one from before the colors list names one color. The report shows
    them, so that `--against` reaches back to such a run."""
    colors = item.get("colors") or [item.get("color", "")]
    facts = " · ".join(
        _esc(fact)
        for fact in (item.get("category"), ", ".join(map(str, colors)), item.get("material"))
        if fact
    )
    lines = [f'<b>{_esc(item.get("name", ""))}</b> <span class="meta">{facts}</span>']
    notes = item.get("notes") or [item.get("description", "")]
    lines.append("<ul>" + "".join(f"<li>{_esc(note)}</li>" for note in notes if note) + "</ul>")
    if functions := item.get("functions"):
        lines.append(f'<div class="meta">Functions: {_esc("; ".join(map(str, functions)))}</div>')
    if tags := item.get("tags"):
        lines.append(f'<div class="meta">{_esc(", ".join(map(str, tags)))}</div>')
    measures = []
    # A run from before the quantity has none, which is one
    if (quantity := item.get("quantity", 1)) != 1:
        measures.append(f"{quantity} of them")
    if (weight := item.get("weight")) is not None:
        measures.append(f"{weight:g} kg")
    if (price := item.get("purchasePrice")) is not None:
        measures.append(f"${price:g}")
    if dimensions := item.get("dimensionsCm"):
        measures.append(
            f"{dimensions['width']:g} x {dimensions['height']:g} x {dimensions['depth']:g} cm"
        )
    if measures:
        lines.append(f'<div class="meta">{_esc(" · ".join(measures))}</div>')
    return f'<div class="item">{"".join(lines)}</div>'


def _open(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image.convert("RGB")


def _fit(image: Image.Image, size: int) -> Image.Image:
    copy = image.copy()
    copy.thumbnail((size, size))
    return copy


def _data_url(image: Image.Image) -> str:
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=JPEG_QUALITY)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def _crop_url(image: Image.Image, box: Sequence[float]) -> str:
    """The item as its box cuts it out, with a little of its surroundings and the box's edge."""
    width, height = image.size
    top, bottom = sorted((box[0] * height / 1000, box[2] * height / 1000))
    left, right = sorted((box[1] * width / 1000, box[3] * width / 1000))
    pad_x = max((right - left) * CROP_PADDING, 4)
    pad_y = max((bottom - top) * CROP_PADDING, 4)
    x0, y0 = max(0, round(left - pad_x)), max(0, round(top - pad_y))
    x1, y1 = min(width, round(right + pad_x)), min(height, round(bottom + pad_y))
    crop = image.crop((x0, y0, max(x1, x0 + 1), max(y1, y0 + 1)))
    ImageDraw.Draw(crop).rectangle(
        (left - x0, top - y0, right - x0, bottom - y0),
        outline=BOX_COLOR,
        width=max(2, round(min(crop.size) / 150)),
    )
    return _data_url(_fit(crop, CROP_SIZE))


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evals.recognition.report",
        description="Render the HTML report of a recognition eval run again, from its "
        "metrics.json and the photos.",
    )
    parser.add_argument("folder", type=Path, help="a results folder")
    parser.add_argument(
        "--against", type=Path, help="another results folder, whose models come first"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, *, eval_dir: Path = EVAL_DIR) -> int:
    args = parse_args(argv)
    folders = [args.against, args.folder] if args.against else [args.folder]
    documents = []
    for folder in folders:
        path = folder / "metrics.json"
        if not path.is_file():
            print(f"{path} does not exist.", file=sys.stderr)
            return 1
        documents.append(load_run(folder))
    photos = {}
    for name in dict.fromkeys(photo for document in documents for photo in document["photos"]):
        path = eval_dir / "images" / f"{name}.jpg"
        if not path.is_file():
            print(f"{path} does not exist.", file=sys.stderr)
            return 1
        photos[name] = path.read_bytes()
    if args.against:
        notes: list[tuple[str, str]] = []
        calls: list[Call] = []
        for folder, document in zip(folders, documents, strict=True):
            notes += [(f"{folder.name}, {label}", text) for label, text in run_notes(document)]
            calls += calls_of(document, _in_folder(folder.name))
        title = f"Recognition eval, {args.against.name} and {args.folder.name}"
        text = render(title, notes, calls, photos)
        output = args.folder / f"report-against-{args.against.name}.html"
    else:
        text = render_run(documents[0], photos)
        output = args.folder / "report.html"
    output.write_text(text, encoding="utf-8")
    print(f"Wrote {output}")
    return 0


def _in_folder(name: str) -> Callable[[str], str]:
    return lambda model: f"{model} · {name}"


if __name__ == "__main__":
    sys.exit(main())
