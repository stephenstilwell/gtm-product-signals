"""Render a self-contained synthetic site, without reading any user input."""

import base64
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .demo import demo_data

WEB = Path(__file__).with_name("web")


def build(destination):
    destination = Path(destination)
    destination.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as root:
        folder = Path(root)
        example = json.dumps(demo_data(folder), separators=(",", ":"))
    with TemporaryDirectory() as root:
        data = json.dumps(demo_data(Path(root), large=True), separators=(",", ":"))
        encoded = base64.b64encode(gzip.compress(data.encode(), compresslevel=5, mtime=0)).decode()
    template = (WEB / "index.html").read_text(encoding="utf8")
    page = (
        template.replace("/*STYLES*/", (WEB / "style.css").read_text(encoding="utf8"))
        .replace("/*APP*/", (WEB / "app.js").read_text(encoding="utf8"))
        .replace("__FIXTURE__", example.replace("<", r"\u003c"))
        .replace("__YEAR__", encoded)
    )
    (destination / "index.html").write_text(page, encoding="utf8")


if __name__ == "__main__":
    build("site")
