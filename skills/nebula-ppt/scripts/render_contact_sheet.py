#!/usr/bin/env python3
"""Zero-dependency SVG contact-sheet & sample-compare renderer for Nebula PPT.

Renders 2x2 contact sheets (default) or a 1xN horizontal sample comparison strip
using a system Chromium/Chrome/Edge binary (headless) with Playwright fallback.
Also exports slide_texts.md in contact-sheet mode for compact blind text review.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path
from xml.etree import ElementTree as ET

_SKIP_TAGS = {"defs", "metadata", "script", "style", "desc", "clipPath", "mask", "symbol"}
_RASTER_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def _raster_dimensions(path: Path) -> tuple[float, float]:
    try:
        with path.open("rb") as fh:
            data = fh.read(65536)
        if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = struct.unpack(">II", data[16:24])
            if w > 0 and h > 0:
                return 1280.0, 1280.0 * (h / w)
        if data[:2] == b"\xff\xd8":
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xC0, 0xC1, 0xC2):
                    h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                    if w > 0 and h > 0:
                        return 1280.0, 1280.0 * (h / w)
                    break
                if marker in (0xD8, 0xD9):
                    i += 2
                    continue
                seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
                if seg_len < 2:
                    break
                i += 2 + seg_len
    except OSError:
        pass
    return 1280.0, 720.0


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _natural_key(path: Path) -> list[object]:
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", path.name)]


def _to_float(val: str | None, default: float = 0.0) -> float:
    if not val:
        return default
    m = re.match(r"^\s*([+-]?\d+(?:\.\d+)?)", val)
    return float(m.group(1)) if m else default


def _parse_viewbox(svg_path: Path) -> tuple[float, float]:
    try:
        root = ET.parse(svg_path).getroot()
    except ET.ParseError:
        return 1280.0, 720.0
    vb = root.attrib.get("viewBox")
    if vb:
        parts = [float(p) for p in re.split(r"[\s,]+", vb.strip()) if p]
        if len(parts) == 4 and parts[2] > 0 and parts[3] > 0:
            return parts[2], parts[3]
    w = _to_float(root.attrib.get("width"), 1280.0)
    h = _to_float(root.attrib.get("height"), 720.0)
    return (w if w > 0 else 1280.0), (h if h > 0 else 720.0)


def _find_chromium() -> str | None:
    candidates: list[str] = []
    if sys.platform == "darwin":
        candidates.extend(
            [
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                "/Applications/Chromium.app/Contents/MacOS/Chromium",
            ]
        )
    elif os.name == "nt":
        for env_key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            base = os.environ.get(env_key)
            if base:
                candidates.append(str(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"))
                candidates.append(str(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"))
    for path in candidates:
        if path and Path(path).is_file():
            return path
    for cmd in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "chrome", "msedge"):
        found = shutil.which(cmd)
        if found:
            return found
    return None


def _has_playwright() -> bool:
    try:
        import playwright.sync_api  # noqa: F401
        return True
    except Exception:
        return False


def _render_html_to_png(
    html_path: Path,
    png_path: Path,
    width: int,
    height: int,
    *,
    chromium: str | None,
    use_playwright: bool,
) -> None:
    png_path.parent.mkdir(parents=True, exist_ok=True)
    url = html_path.resolve().as_uri()
    if chromium:
        cmd = [
            chromium,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--allow-file-access-from-files",
            "--force-device-scale-factor=1",
            "--no-first-run",
            "--no-default-browser-check",
            f"--window-size={width},{height}",
            f"--screenshot={png_path.resolve()}",
            url,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        if proc.returncode != 0 or not png_path.is_file() or png_path.stat().st_size == 0:
            raise RuntimeError(f"Chromium failed (rc={proc.returncode}): {proc.stderr.strip()[:400]}")
        return
    if use_playwright:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": width, "height": height})
                page.goto(url, wait_until="load", timeout=30000)
                page.wait_for_timeout(300)
                page.screenshot(path=str(png_path.resolve()), full_page=False)
            finally:
                browser.close()
        return
    raise RuntimeError("No Chromium binary or Playwright runtime available.")


def _find_icon_svg(icon_name: str, icons_dir: Path) -> Path | None:
    clean = icon_name.strip().lstrip("/")
    if not clean:
        return None
    candidates = [
        icons_dir / (clean if clean.endswith(".svg") else f"{clean}.svg"),
    ]
    if "/" in clean:
        base = clean.split("/")[-1]
        candidates.append(icons_dir / (base if base.endswith(".svg") else f"{base}.svg"))
        candidates.append(icons_dir / f"{clean.replace('/', '_').removesuffix('.svg')}.svg")
    for c in candidates:
        if c.is_file():
            return c
    if icons_dir.is_dir():
        target = f"{clean.split('/')[-1].removesuffix('.svg')}.svg"
        for found in icons_dir.rglob(target):
            if found.is_file():
                return found
    return None


def _inline_icons_if_needed(svg_path: Path, tmp_dir: Path, icons_dir: Path | None) -> Path:
    raw = svg_path.read_text(encoding="utf-8", errors="replace")
    if "data-icon=" not in raw:
        return svg_path
    if icons_dir is None:
        guess = svg_path.resolve().parent.parent / "icons"
        icons_dir = guess if guess.is_dir() else None
    if icons_dir is None or not icons_dir.is_dir():
        return svg_path

    def _replace_use(match: re.Match[str]) -> str:
        tag = match.group(0)
        m_icon = re.search(r'data-icon=["\']([^"\']+)["\']', tag)
        if not m_icon:
            return tag
        icon_file = _find_icon_svg(m_icon.group(1), icons_dir)
        if icon_file is None:
            return tag
        icon_raw = icon_file.read_text(encoding="utf-8", errors="replace")
        try:
            iroot = ET.fromstring(icon_raw)
        except ET.ParseError:
            return tag
        vb = iroot.attrib.get("viewBox", "0 0 24 24")
        inner = "".join(ET.tostring(ch, encoding="unicode") for ch in iroot)
        # Keep placement/paint attributes from <use>
        attrs = []
        for attr in ("x", "y", "width", "height", "fill", "stroke", "stroke-width", "opacity", "color", "transform"):
            ma = re.search(rf'\b{attr}=["\']([^"\']+)["\']', tag)
            if ma:
                attrs.append(f'{attr}="{html.escape(ma.group(1))}"')
        return f'<svg viewBox="{html.escape(vb)}" {" ".join(attrs)}>{inner}</svg>'

    inlined = re.sub(r"<use\b[^>]*data-icon=[^>]*?/>", _replace_use, raw)
    inlined = re.sub(r"<use\b[^>]*data-icon=[^>]*?>\s*</use>", _replace_use, inlined)

    # Preserve relative ../images/ paths by converting relative hrefs to file:// URIs
    svg_parent = svg_path.resolve().parent

    def _fix_href(match: re.Match[str]) -> str:
        prefix, val, quote = match.group(1), match.group(2), match.group(3)
        if val.startswith(("http://", "https://", "data:", "file:", "#")):
            return match.group(0)
        target = (svg_parent / urllib.parse.unquote(val)).resolve()
        if target.exists():
            return f"{prefix}{target.as_uri()}{quote}"
        return match.group(0)

    inlined = re.sub(r'((?:xlink:)?href=["\'])([^"\']+)(["\'])', _fix_href, inlined)

    out_path = tmp_dir / f"{svg_path.stem}_{abs(hash(str(svg_path))) % 100000}.svg"
    out_path.write_text(inlined, encoding="utf-8")
    return out_path


def _extract_slide_texts(slides: list[tuple[str, Path]]) -> str:
    sections: list[str] = []
    for label, svg_path in slides:
        lines: list[tuple[float, float, str]] = []
        try:
            root = ET.parse(svg_path).getroot()
        except ET.ParseError:
            sections.append(f"## {label}\n(XML parse error)\n")
            continue

        def walk(el: ET.Element, skip: bool) -> None:
            tag = _local(el.tag)
            if tag in _SKIP_TAGS or skip:
                return
            if tag == "text":
                txt = "".join(el.itertext())
                txt = re.sub(r"\s+", " ", txt).strip()
                if txt:
                    x = _to_float(el.attrib.get("x"), 0.0)
                    y = _to_float(el.attrib.get("y"), 0.0)
                    lines.append((round(y / 12.0) * 12.0, x, txt))
                return
            for ch in el:
                walk(ch, False)

        walk(root, False)
        lines.sort(key=lambda item: (item[0], item[1]))
        body = "\n".join(f"- {t}" for _, _, t in lines) if lines else "- (no visible text)"
        sections.append(f"## {label}\n{body}\n")
    return "\n".join(sections).strip() + "\n"


def _build_grid_html(
    cells: list[tuple[str, Path]],
    *,
    cols: int,
    rows: int,
    vw: float,
    vh: float,
    scale: float,
    header_h: int = 32,
    gap: int = 16,
    pad: int = 16,
) -> tuple[str, int, int]:
    cell_w = int(round(vw * scale))
    cell_h = int(round(vh * scale))
    total_w = pad * 2 + cols * cell_w + (cols - 1) * gap
    total_h = pad * 2 + rows * (cell_h + header_h) + (rows - 1) * gap

    cards_html: list[str] = []
    for label, src_path in cells:
        uri = src_path.resolve().as_uri()
        if src_path.suffix.lower() in _RASTER_EXTS:
            media_html = (
                f'<img src="{html.escape(uri)}" '
                f'style="width:100%;height:100%;object-fit:contain;display:block;background:#FFFFFF;">'
            )
        else:
            media_html = (
                f'<iframe src="{html.escape(uri)}" scrolling="no" '
                f'style="width:{int(round(vw))}px;height:{int(round(vh))}px;transform:scale({scale});"></iframe>'
            )
        cards_html.append(
            f'<div class="cell" style="width:{cell_w}px;height:{cell_h + header_h}px;">'
            f'  <div class="hdr" style="height:{header_h}px;line-height:{header_h}px;">{html.escape(label)}</div>'
            f'  <div class="frame" style="width:{cell_w}px;height:{cell_h}px;">'
            f'    {media_html}'
            f'  </div>'
            f'</div>'
        )

    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {total_w}px; height: {total_h}px; overflow: hidden;
    background: #1E293B; font-family: "Microsoft YaHei", "PingFang SC", Arial, sans-serif;
  }}
  .grid {{
    display: grid;
    grid-template-columns: repeat({cols}, {cell_w}px);
    gap: {gap}px;
    padding: {pad}px;
  }}
  .cell {{
    background: #0F172A; border-radius: 6px; overflow: hidden;
    box-shadow: 0 2px 8px rgba(0,0,0,0.35);
  }}
  .hdr {{
    padding: 0 12px; font-size: 14px; font-weight: 600; color: #F1F5F9;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .frame {{ position: relative; overflow: hidden; background: #FFFFFF; }}
  iframe {{ border: 0; transform-origin: 0 0; display: block; pointer-events: none; }}
</style>
</head>
<body><div class="grid">{''.join(cards_html)}</div></body>
</html>"""
    return doc, total_w, total_h


def _resolve_input_dir(target: Path) -> Path:
    if target.is_dir():
        for sub in ("svg_final", "svg_output", "authoring-svg-flat"):
            cand = target / sub
            if cand.is_dir() and any(p.suffix.lower() == ".svg" for p in cand.iterdir() if p.is_file()):
                return cand
        return target
    raise FileNotFoundError(f"Directory not found: {target}")


def _filter_pages(files: list[Path], pages_arg: list[str] | None) -> list[Path]:
    if not pages_arg:
        return files
    wanted: set[str] = set()
    for token in pages_arg:
        for part in re.split(r"[,\s]+", token.strip()):
            if part:
                wanted.add(part.lower())
    selected: list[Path] = []
    for f in files:
        stem = f.stem.lower()
        m = re.match(r"^(\d+)", stem)
        num = m.group(1) if m else ""
        num_stripped = str(int(num)) if num else ""
        if stem in wanted or f.name.lower() in wanted or (num and (num in wanted or num_stripped in wanted)):
            selected.append(f)
    return selected


def main() -> int:
    parser = argparse.ArgumentParser(description="Render 2x2 contact sheets or 1xN sample compare strip from SVGs.")
    parser.add_argument("target", nargs="?", help="Project directory or directory containing SVGs")
    parser.add_argument("--samples", nargs="+", metavar="FILE", help="Render 1xN horizontal comparison strip for sample SVGs or raster images")
    parser.add_argument("--labels", nargs="+", help="Optional custom cell labels for --samples mode")
    parser.add_argument("--pages", nargs="+", help="Filter slides by number (e.g. 01 05) or filename stem")
    parser.add_argument("-o", "--out-dir", help="Output directory (default: <project>/.nebula_review)")
    parser.add_argument("--cols", type=int, default=2, help="Grid columns for contact sheets (default: 2)")
    parser.add_argument("--rows", type=int, default=2, help="Grid rows for contact sheets (default: 2)")
    parser.add_argument("--icons-dir", help="Optional icons/ directory for inlining data-icon placeholders")
    args = parser.parse_args()

    chromium = _find_chromium()
    use_pw = False if chromium else _has_playwright()
    if not chromium and not use_pw:
        print(
            "No Chromium/Chrome/Edge binary or Playwright runtime found. "
            "Install Chrome/Edge or `pip install playwright && playwright install chromium`.",
            file=sys.stderr,
        )
        return 3
    renderer_name = f"chromium:{Path(chromium).name}" if chromium else "playwright"

    icons_dir = Path(args.icons_dir) if args.icons_dir else None

    with tempfile.TemporaryDirectory(prefix="nebula_sheet_") as tmp_str:
        tmp_dir = Path(tmp_str)

        if args.samples:
            sample_paths = [Path(p) for p in args.samples]
            missing = [str(p) for p in sample_paths if not p.is_file()]
            if missing:
                print(f"Sample file(s) not found: {', '.join(missing)}", file=sys.stderr)
                return 1
            out_dir = Path(args.out_dir) if args.out_dir else sample_paths[0].resolve().parent
            out_dir.mkdir(parents=True, exist_ok=True)
            first = sample_paths[0]
            if first.suffix.lower() in _RASTER_EXTS:
                vw, vh = _raster_dimensions(first)
            else:
                vw, vh = _parse_viewbox(first)
            labels = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            cells: list[tuple[str, Path]] = []
            for i, sp in enumerate(sample_paths):
                if args.labels and i < len(args.labels):
                    lbl = args.labels[i]
                else:
                    lbl = f"方向 {labels[i]}" if i < len(labels) else f"方向 {i + 1}"
                if sp.suffix.lower() in _RASTER_EXTS:
                    prepared = sp.resolve()
                else:
                    prepared = _inline_icons_if_needed(sp, tmp_dir, icons_dir)
                cells.append((lbl, prepared))
            scale = 0.5 if len(cells) >= 3 else 0.6
            doc, tw, th = _build_grid_html(cells, cols=len(cells), rows=1, vw=vw, vh=vh, scale=scale, header_h=36)
            html_file = tmp_dir / "samples.html"
            html_file.write_text(doc, encoding="utf-8")
            out_png = out_dir / "samples_compare.png"
            _render_html_to_png(html_file, out_png, tw, th, chromium=chromium, use_playwright=use_pw)
            print(
                json.dumps(
                    {
                        "renderer": renderer_name,
                        "mode": "samples",
                        "sample_count": len(cells),
                        "output": str(out_png.resolve()),
                    },
                    ensure_ascii=False,
                )
            )
            return 0

        if not args.target:
            parser.print_help(sys.stderr)
            return 1

        target = Path(args.target)
        svg_dir = _resolve_input_dir(target)
        all_svgs = sorted(
            (p for p in svg_dir.iterdir() if p.is_file() and p.suffix.lower() == ".svg"),
            key=_natural_key,
        )
        selected = _filter_pages(all_svgs, args.pages)
        if not selected:
            print(f"No matching SVG slides found in {svg_dir}", file=sys.stderr)
            return 1

        default_out = (svg_dir.parent if svg_dir.name in ("svg_final", "svg_output", "authoring-svg-flat") else svg_dir) / ".nebula_review"
        out_dir = Path(args.out_dir) if args.out_dir else default_out
        sheets_dir = out_dir / "sheets"
        sheets_dir.mkdir(parents=True, exist_ok=True)

        vw, vh = _parse_viewbox(selected[0])
        per_sheet = max(1, args.cols * args.rows)
        scale = 0.75 if args.cols <= 2 else 0.5

        text_entries: list[tuple[str, Path]] = []
        render_entries: list[tuple[str, Path]] = []
        for f in selected:
            m = re.match(r"^(\d+)", f.stem)
            idx_tag = f"P{int(m.group(1)):02d}" if m else f.stem
            label = f"{idx_tag} · {f.name}"
            text_entries.append((label, f))
            prepared = _inline_icons_if_needed(f, tmp_dir, icons_dir)
            render_entries.append((label, prepared))

        sheet_paths: list[str] = []
        for si in range(0, len(render_entries), per_sheet):
            chunk = render_entries[si : si + per_sheet]
            rows_used = max(1, (len(chunk) + args.cols - 1) // args.cols)
            doc, tw, th = _build_grid_html(
                chunk, cols=args.cols, rows=rows_used, vw=vw, vh=vh, scale=scale
            )
            html_file = tmp_dir / f"sheet_{si // per_sheet + 1:02d}.html"
            html_file.write_text(doc, encoding="utf-8")
            out_png = sheets_dir / f"sheet_{si // per_sheet + 1:02d}.png"
            _render_html_to_png(html_file, out_png, tw, th, chromium=chromium, use_playwright=use_pw)
            sheet_paths.append(str(out_png.resolve()))

        texts_path = out_dir / "slide_texts.md"
        texts_path.write_text(_extract_slide_texts(text_entries), encoding="utf-8")

        print(
            json.dumps(
                {
                    "renderer": renderer_name,
                    "mode": "contact_sheet",
                    "source_dir": str(svg_dir.resolve()),
                    "slide_count": len(selected),
                    "sheets": sheet_paths,
                    "slide_texts": str(texts_path.resolve()),
                },
                ensure_ascii=False,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
