#!/usr/bin/env python3
"""Zero-dependency static unslop & consistency checker for Nebula PPT (SVG / PPTX)."""

from __future__ import annotations

import argparse
import colorsys
import math
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable
from xml.etree import ElementTree as ET

# Decorative Emoji excluding plain geometric/arrow bullets used in typography.
_ALLOWED_SYMBOLS = set("·•●▪■◆◇◦‣→←↑↓↗↘✓")
_EMOJI_RE = re.compile(
    r"[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2705\u274C\u2728\u26A1]"
)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_DRAFT_RE = re.compile(
    r"\b(?:TODO|TBD|XXX)\b|lorem\s+ipsum|data\s+class\s*:", re.IGNORECASE
)
_PENDING_RE = re.compile(r"【(?:待核实|待补充数据)】")
_DELTA_RE = re.compile(r"(?<![\w.])([+-]\d+(?:\.\d+)?%|[+-]\d+(?:\.\d+)?[倍天周月年])")
_DELTA_ANCHOR_RE = re.compile(
    r"(?:同比|环比|较|比|相比|对比|高于|低于|优于|vs\.?|yoy|mom|qoq)",
    re.IGNORECASE,
)
_SPECIAL_TITLE_ROLES = {"cover", "chapter", "divider", "breathing", "closing", "tldr", "toc"}
_PAGE_NUM_RE = re.compile(r"^\d{1,2}\s*/\s*\d{1,2}$")
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_CJK_HALFWIDTH_PUNCT_RE = re.compile(
    r"[\u4e00-\u9fff][?,;]|[?,;][\u4e00-\u9fff]|[\u4e00-\u9fff]\s*\|\s*[\u4e00-\u9fff]"
)
_ISO_DATE_RE = re.compile(r"\b\d{4}-\d{1,2}(?:-\d{1,2})?\b")
_RANGE_UNITS = r"(?:万|亿|千|百|元|天|周|月|年|小时|秒|%|项|个|次)"
_RANGE_DASH_RE = re.compile(rf"\d+(?:\.\d+)?\s*{_RANGE_UNITS}?\s*[–—]\s*\d+(?:\.\d+)?")
_RANGE_TILDE_RE = re.compile(rf"\d+(?:\.\d+)?\s*{_RANGE_UNITS}?\s*[～~]\s*\d+(?:\.\d+)?")
_RANGE_HYPHEN_RE = re.compile(
    r"\d+(?:\.\d+)?\s*[万亿元天周月年项个次]\s*-\s*\d+|\d+\s*-\s*\d+\s*[万亿元天周月年项个次]"
)
_UNSAFE_FONTS = ("pingfang sc", "sf pro", "helvetica neue", "inter", "geist")
_SAFE_CJK_FONTS = (
    "microsoft yahei",
    "微软雅黑",
    "simhei",
    "黑体",
    "simsun",
    "kaiti",
    "fangsong",
    "noto sans sc",
    "noto sans cjk",
    "source han sans",
    "思源黑体",
)
_HEX_RE = re.compile(r"^#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})$")
_NUMBER_TOKEN_RE = re.compile(
    r"(?<![A-Za-z_#])([+-]?\d{1,3}(?:,\d{3})*(?:\.\d+)?%?|[+-]?\d+(?:\.\d+)?%?)(?![A-Za-z0-9_])"
)
_EXCL_NUM_ATTR_RE = re.compile(r"^(?:0[1-9]|[1-9]\d{0,1})$")


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _natural_key(path: Path) -> list[object]:
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", path.name)]


def _parse_style(style_str: str | None) -> dict[str, str]:
    out: dict[str, str] = {}
    if not style_str:
        return out
    for part in style_str.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def _effective_style(el: ET.Element, parent_style: dict[str, str]) -> dict[str, str]:
    merged = dict(parent_style)
    for attr in (
        "fill",
        "stroke",
        "stroke-width",
        "stroke-dasharray",
        "font-family",
        "font-size",
        "font-weight",
        "font-style",
        "letter-spacing",
        "filter",
        "opacity",
    ):
        val = el.attrib.get(attr)
        if val is not None:
            merged[attr] = val.strip()
    merged.update(_parse_style(el.attrib.get("style")))
    return merged


def _to_float(val: str | None, default: float = 0.0) -> float:
    if not val:
        return default
    m = re.match(r"^\s*([+-]?\d+(?:\.\d+)?)", val)
    return float(m.group(1)) if m else default


def _norm_hex(color: str | None) -> str | None:
    if not color:
        return None
    m = _HEX_RE.match(color.strip())
    if not m:
        return None
    raw = m.group(1).upper()
    if len(raw) == 3:
        raw = "".join(c * 2 for c in raw)
    return f"#{raw}"


def _contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    def lum(h: str) -> float:
        vals = []
        for i in (1, 3, 5):
            c = int(h[i : i + 2], 16) / 255.0
            vals.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]

    l1, l2 = lum(fg_hex), lum(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _is_chromatic(hex_color: str) -> tuple[bool, int]:
    r = int(hex_color[1:3], 16) / 255.0
    g = int(hex_color[3:5], 16) / 255.0
    b = int(hex_color[5:7], 16) / 255.0
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if s > 0.25 and 0.16 < l < 0.85:
        return True, int(((h * 360.0 + 22.5) % 360.0) // 45)
    return False, -1


def _has_visible_stroke(style: dict[str, str]) -> bool:
    stroke = style.get("stroke", "none").strip().lower()
    if stroke in ("", "none", "transparent"):
        return False
    return _to_float(style.get("stroke-width"), 1.0) > 0


def _collect_shadow_filters(root: ET.Element) -> set[str]:
    shadow_ids: set[str] = set()
    for el in root.iter():
        if _local(el.tag) == "filter" and el.attrib.get("id"):
            for child in el.iter():
                if _local(child.tag) in ("feDropShadow", "feGaussianBlur"):
                    shadow_ids.add(el.attrib["id"])
                    break
    return shadow_ids


def _text_with_tspans(text_el: ET.Element, text_style: dict[str, str]) -> tuple[str, list[tuple[str, dict[str, str]]]]:
    chunks: list[tuple[str, dict[str, str]]] = []
    if text_el.text and text_el.text.strip():
        chunks.append((text_el.text, text_style))
    for child in text_el:
        if _local(child.tag) == "tspan":
            st = _effective_style(child, text_style)
            t = "".join(child.itertext())
            if t:
                chunks.append((t, st))
        if child.tail and child.tail.strip():
            chunks.append((child.tail, text_style))
    full = "".join(c[0] for c in chunks).strip()
    return full, chunks


def _check_text_rules(
    full_text: str,
    *,
    is_heading: bool,
    findings: list[tuple[str, str, str]],
    placeholders: list[str],
    numbers_found: list[str],
    range_styles: set[str] | None = None,
    frozen_text: bool = False,
) -> None:
    if not frozen_text:
        for m in _EMOJI_RE.finditer(full_text):
            if m.group(0) not in _ALLOWED_SYMBOLS:
                findings.append(("ERROR", "emoji-icon", f"decorative emoji '{m.group(0)}' in '{full_text[:24]}'"))
                break

        if _CJK_RE.search(full_text) and ("「" in full_text or "」" in full_text):
            findings.append(("ERROR", "cjk-corner-quote", f"corner quote 「」 in '{full_text[:24]}'"))

        cleaned = _URL_RE.sub("", full_text)
        if _CJK_HALFWIDTH_PUNCT_RE.search(cleaned):
            findings.append(("WARN", "cjk-halfwidth-punct", f"halfwidth punctuation next to CJK in '{full_text[:28]}'"))

        if range_styles is not None:
            date_stripped = _ISO_DATE_RE.sub("", cleaned)
            if _RANGE_DASH_RE.search(date_stripped):
                range_styles.add("dash(–/—)")
            if _RANGE_TILDE_RE.search(date_stripped):
                range_styles.add("tilde(～/~)")
            if _RANGE_HYPHEN_RE.search(date_stripped):
                range_styles.add("hyphen(-)")

        if _DRAFT_RE.search(full_text):
            findings.append(("ERROR", "draft-leak", f"draft marker in '{full_text[:28]}'"))

        if is_heading and ("!" in full_text or "！" in full_text):
            findings.append(("ERROR", "exclamation-heading", f"exclamation in heading '{full_text[:24]}'"))

        if _DELTA_RE.search(full_text) and not _DELTA_ANCHOR_RE.search(full_text):
            findings.append(("WARN", "unanchored-delta", f"delta without reference baseline in '{full_text[:28]}'"))

    for pm in _PENDING_RE.finditer(full_text):
        placeholders.append(pm.group(0))

    if not _EXCL_NUM_ATTR_RE.match(full_text):
        for nm in _NUMBER_TOKEN_RE.finditer(full_text):
            numbers_found.append(nm.group(1))


def _parse_viewbox(root: ET.Element) -> tuple[float, float]:
    vb = root.attrib.get("viewBox")
    if vb:
        parts = [float(p) for p in re.split(r"[\s,]+", vb.strip()) if p]
        if len(parts) == 4 and parts[2] > 0 and parts[3] > 0:
            return parts[2], parts[3]
    return _to_float(root.attrib.get("width"), 1280.0), _to_float(root.attrib.get("height"), 720.0)


def check_svg(path: Path, *, frozen_text: bool = False) -> dict[str, object]:
    findings: list[tuple[str, str, str]] = []  # (LEVEL, rule, detail)
    placeholders: list[str] = []
    numbers_found: list[str] = []
    rect_radii: set[float] = set()
    title_candidate: tuple[float, float] | None = None  # (y, font_size)

    try:
        tree = ET.parse(path)
    except ET.ParseError as exc:
        return {
            "findings": [("ERROR", "xml-parse", f"XML parse error: {exc}")],
            "placeholders": [],
            "numbers": [],
            "radii": set(),
            "title": None,
            "is_special_role": False,
        }

    root = tree.getroot()
    vw, vh = _parse_viewbox(root)
    canvas_area = vw * vh
    shadow_filters = _collect_shadow_filters(root)

    rects: list[dict[str, object]] = []
    round_shapes: list[dict[str, object]] = []
    range_styles: set[str] = set()
    header_bar_chrome: tuple[str, int, int] | None = None
    header_bar_fallback: tuple[str, int, int] | None = None
    hue_buckets: set[int] = set()
    pill_count = 0
    seen_rules_once: set[str] = set()

    def walk(
        el: ET.Element,
        parent_style: dict[str, str],
        in_defs: bool,
        in_native_data: bool,
        has_image_sibling: bool,
    ) -> None:
        nonlocal pill_count, title_candidate, header_bar_chrome, header_bar_fallback
        tag = _local(el.tag)
        if tag in ("defs", "clipPath", "mask", "symbol", "metadata", "script", "style", "desc"):
            in_defs = True
        if el.attrib.get("data-pptx-native-authority") or el.attrib.get("data-pptx-chart"):
            in_native_data = True
        if in_defs:
            return

        style = _effective_style(el, parent_style)
        child_has_img = has_image_sibling or any(_local(c.tag) == "image" for c in el)

        if not in_native_data:
            for key in ("fill", "stroke"):
                hx = _norm_hex(style.get(key))
                if hx:
                    ok, bucket = _is_chromatic(hx)
                    if ok:
                        hue_buckets.add(bucket)

        if tag == "rect":
            x = _to_float(el.attrib.get("x"))
            y = _to_float(el.attrib.get("y"))
            w = _to_float(el.attrib.get("width"))
            h = _to_float(el.attrib.get("height"))
            rx = _to_float(el.attrib.get("rx"), _to_float(el.attrib.get("ry")))
            fill_hex = _norm_hex(style.get("fill"))
            has_stroke = _has_visible_stroke(style)
            is_bg = w * h >= canvas_area * 0.85

            if not in_native_data and fill_hex and y < 120:
                if (
                    header_bar_chrome is None
                    and el.attrib.get("data-pptx-role") == "chrome"
                    and (w <= 16 or h <= 12)
                ):
                    header_bar_chrome = (fill_hex, round(x), round(y))
                elif (
                    header_bar_fallback is None
                    and x < 120
                    and ((2 <= w <= 16 and 20 <= h <= 70) or (20 <= w <= 120 and 2 <= h <= 12))
                ):
                    header_bar_fallback = (fill_hex, round(x), round(y))

            # Ghost card: visible stroke + shadow/blur filter
            flt = style.get("filter", "")
            fm = re.search(r"url\(#([^)]+)\)", flt)
            if has_stroke and fm and fm.group(1) in shadow_filters:
                findings.append(("ERROR", "ghost-card", f"rect({x:.0f},{y:.0f}) has both stroke and shadow filter"))

            if style.get("stroke-dasharray", "none").lower() not in ("", "none"):
                findings.append(("WARN", "dashed-box", f"rect({x:.0f},{y:.0f}) uses stroke-dasharray; verify placeholder intent"))

            if not in_native_data and not is_bg and w > 0 and h > 0:
                is_pill = 14 <= h <= 42 and w <= 260 and rx >= h * 0.4
                if is_pill:
                    pill_count += 1
                elif rx > 0 and w >= 24 and h >= 20:
                    rect_radii.add(round(rx, 1))

                rects.append(
                    {
                        "x": x,
                        "y": y,
                        "w": w,
                        "h": h,
                        "rx": rx,
                        "fill": fill_hex,
                        "has_stroke": has_stroke,
                        "is_pill": is_pill,
                        "style": style,
                    }
                )
            elif is_bg and fill_hex:
                rects.append(
                    {
                        "x": x,
                        "y": y,
                        "w": w,
                        "h": h,
                        "rx": 0.0,
                        "fill": fill_hex,
                        "has_stroke": False,
                        "is_bg": True,
                        "style": style,
                    }
                )

        elif tag == "circle":
            fill_hex = _norm_hex(style.get("fill"))
            r_val = _to_float(el.attrib.get("r"))
            if not in_native_data and fill_hex and r_val > 0:
                round_shapes.append(
                    {
                        "cx": _to_float(el.attrib.get("cx")),
                        "cy": _to_float(el.attrib.get("cy")),
                        "rx": r_val,
                        "ry": r_val,
                        "fill": fill_hex,
                    }
                )

        elif tag == "ellipse":
            fill_hex = _norm_hex(style.get("fill"))
            rx_val = _to_float(el.attrib.get("rx"))
            ry_val = _to_float(el.attrib.get("ry"))
            if not in_native_data and fill_hex and rx_val > 0 and ry_val > 0:
                round_shapes.append(
                    {
                        "cx": _to_float(el.attrib.get("cx")),
                        "cy": _to_float(el.attrib.get("cy")),
                        "rx": rx_val,
                        "ry": ry_val,
                        "fill": fill_hex,
                    }
                )

        elif tag == "text":
            full_text, chunks = _text_with_tspans(el, style)
            if full_text:
                x = _to_float(el.attrib.get("x"))
                y = _to_float(el.attrib.get("y"))
                base_size = _to_float(style.get("font-size"), 14.0)

                if y < 140 and base_size >= 22:
                    if title_candidate is None or y < title_candidate[0]:
                        title_candidate = (y, base_size)

                # Font portability check (once per slide)
                ff = style.get("font-family", "").lower()
                if ff and "unsafe-font" not in seen_rules_once:
                    if any(u in ff for u in _UNSAFE_FONTS) and not any(s in ff for s in _SAFE_CJK_FONTS):
                        findings.append(("WARN", "unsafe-font", f"font-family '{style.get('font-family')}' lacks Windows CJK fallback"))
                        seen_rules_once.add("unsafe-font")

                # Per-run checks
                for txt, st in chunks:
                    sz = _to_float(st.get("font-size"), base_size)
                    if st.get("font-style", "").lower() == "italic" and _CJK_RE.search(txt):
                        findings.append(("ERROR", "cjk-italic", f"italic CJK text: '{txt.strip()[:24]}'"))
                    ls = st.get("letter-spacing")
                    if ls and sz <= 16.0 and _to_float(ls, 0.0) < 0:
                        findings.append(("ERROR", "small-neg-tracking", f"negative letter-spacing ({ls}) on {sz:.0f}px text"))

                _check_text_rules(
                    full_text,
                    is_heading=base_size >= 20.0,
                    findings=findings,
                    placeholders=placeholders,
                    numbers_found=numbers_found,
                    range_styles=range_styles,
                    frozen_text=frozen_text,
                )

                # Orphan final tspan check (only for CJK continuation lines)
                tspans = [c for c in el if _local(c.tag) == "tspan"]
                if len(tspans) >= 2:
                    last_txt = "".join(tspans[-1].itertext()).strip()
                    if 1 <= len(last_txt) <= 2 and _CJK_RE.search(last_txt) and not re.search(r"\d", last_txt):
                        findings.append(("WARN", "orphan-line", f"orphan final line '{last_txt}'"))

                # Contrast check against enclosing solid rect / circle / ellipse
                fg_hex = _norm_hex(style.get("fill"))
                if fg_hex and not child_has_img:
                    bg_hex = "#FFFFFF"
                    best_area = float("inf")
                    for r in rects:
                        rx0, ry0, rw, rh = float(r["x"]), float(r["y"]), float(r["w"]), float(r["h"])
                        if r["fill"] and rx0 <= x <= rx0 + rw and ry0 - base_size <= y <= ry0 + rh:
                            area = rw * rh
                            if area < best_area:
                                best_area = area
                                bg_hex = str(r["fill"])
                    ty_mid = y - base_size * 0.35
                    for rs in round_shapes:
                        cx, cy, rx_s, ry_s = float(rs["cx"]), float(rs["cy"]), float(rs["rx"]), float(rs["ry"])
                        if any(((px - cx) / rx_s) ** 2 + ((py - cy) / ry_s) ** 2 <= 1.0 for px, py in ((x, y), (x, ty_mid))):
                            area = math.pi * rx_s * ry_s
                            if area < best_area:
                                best_area = area
                                bg_hex = str(rs["fill"])
                    ratio = _contrast_ratio(fg_hex, bg_hex)
                    threshold = 3.0 if base_size >= 18.0 else 4.5
                    if ratio < threshold:
                        findings.append(
                            (
                                "WARN",
                                "low-contrast",
                                f"{fg_hex} on {bg_hex} contrast {ratio:.2f}:1 (<{threshold}:1) '{full_text[:18]}'",
                            )
                        )

        for child in el:
            walk(child, style, in_defs, in_native_data, child_has_img)

    walk(root, {}, False, False, False)

    # Geometric checks across collected rects
    bg_fills = {r["fill"] for r in rects if r.get("is_bg") and r["fill"]}
    canvas_bg = next(iter(bg_fills), "#FFFFFF")
    non_bg = [r for r in rects if not r.get("is_bg")]

    nested_reported: set[tuple[int, int]] = set()
    for i, inner in enumerate(non_bg):
        iw, ih = float(inner["w"]), float(inner["h"])
        ix, iy = float(inner["x"]), float(inner["y"])
        irx = float(inner["rx"])
        if inner.get("is_pill") or iw < 20 or ih < 16 or (irx <= 0 and not inner["has_stroke"]):
            continue
        for j, outer in enumerate(non_bg):
            if i == j:
                continue
            ox, oy, ow, oh = float(outer["x"]), float(outer["y"]), float(outer["w"]), float(outer["h"])
            if not outer["has_stroke"] and outer["fill"] in (None, canvas_bg):
                continue
            if ix >= ox + 2 and iy >= oy + 2 and ix + iw <= ox + ow - 2 and iy + ih <= oy + oh - 2:
                if (i, j) not in nested_reported:
                    nested_reported.add((i, j))
                    findings.append(
                        (
                            "WARN",
                            "nested-rect",
                            f"rect({ix:.0f},{iy:.0f},{iw:.0f}x{ih:.0f}) nested inside rect({ox:.0f},{oy:.0f},{ow:.0f}x{oh:.0f})",
                        )
                    )
                    break

    # Edge stripe check (skip header accent bar y < 110 & h <= 55)
    for stripe in non_bg:
        sw, sh = float(stripe["w"]), float(stripe["h"])
        sx, sy = float(stripe["x"]), float(stripe["y"])
        if not (2 <= sw <= 14 and sh >= 40 and stripe["fill"]):
            continue
        if sy < 110 and sh <= 55:
            continue
        for card in non_bg:
            if card is stripe:
                continue
            cx, cy, cw, ch = float(card["x"]), float(card["y"]), float(card["w"]), float(card["h"])
            if cw >= 120 and ch >= 40 and abs(sx - cx) <= 4 and sy >= cy - 2 and sy + sh <= cy + ch + 2:
                findings.append(("WARN", "edge-stripe", f"vertical stripe ({sw:.0f}x{sh:.0f}) on left edge of card({cx:.0f},{cy:.0f})"))
                break

    if pill_count > 2:
        findings.append(("WARN", "excess-pills", f"{pill_count} pill rects (>2)"))
    if len(hue_buckets) > 3:
        findings.append(("WARN", "semantic-colors", f"{len(hue_buckets)} chromatic hue buckets (>3)"))

    header_bar = header_bar_chrome or header_bar_fallback

    page_role = root.attrib.get("data-pptx-page-role", "").strip().lower()
    is_special_role = page_role in _SPECIAL_TITLE_ROLES

    return {
        "findings": findings,
        "placeholders": placeholders,
        "numbers": numbers_found,
        "radii": rect_radii,
        "title": title_candidate,
        "header_bar": header_bar,
        "range_styles": range_styles,
        "is_special_role": is_special_role,
    }


def _collect_svg_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    if target.is_dir():
        return sorted((p for p in target.iterdir() if p.is_file() and p.suffix.lower() == ".svg"), key=_natural_key)
    raise FileNotFoundError(f"Path not found: {target}")


def run_svg_scan(target: Path, *, show_numbers: bool, strict: bool, frozen_text: bool = False) -> int:
    files = _collect_svg_files(target)
    if not files:
        print(f"No .svg files found in {target}", file=sys.stderr)
        return 1

    errors = 0
    warnings = 0
    all_radii: set[float] = set()
    titles: list[tuple[Path, float, float]] = []
    header_bars: list[tuple[str, str, int, int]] = []
    range_map: dict[str, list[str]] = defaultdict(list)
    placeholder_slides: list[str] = []
    per_slide_nums: list[tuple[str, list[str]]] = []

    for idx, f in enumerate(files):
        res = check_svg(f, frozen_text=frozen_text)
        for level, rule, detail in res["findings"]:  # type: ignore[misc]
            print(f"{f.name} [{level}] {rule}: {detail}")
            if level == "ERROR":
                errors += 1
            elif level == "WARN":
                warnings += 1
        all_radii.update(res["radii"])  # type: ignore[arg-type]
        if res["placeholders"]:
            placeholder_slides.append(f"{f.name}({len(res['placeholders'])})")  # type: ignore[arg-type]
        if res["numbers"]:
            per_slide_nums.append((f.name, res["numbers"]))  # type: ignore[arg-type]
        t = res["title"]
        hb = res.get("header_bar")
        is_special_slide = bool(res.get("is_special_role")) or (
            idx == 0 and len(files) >= 2 and (hb is None or (t is not None and t[1] >= 36.0))  # type: ignore[index]
        )
        if t is not None and not is_special_slide:
            ty, ts = t  # type: ignore[misc]
            titles.append((f, ty, ts))
        if hb is not None and not is_special_slide:
            hb_fill, hb_x, hb_y = hb  # type: ignore[misc]
            header_bars.append((f.name, hb_fill, hb_x, hb_y))
        for rstyle in res.get("range_styles", ()):  # type: ignore[union-attr]
            range_map[rstyle].append(f.name)

    # Cross-slide checks
    if len(titles) >= 2:
        mode_y = Counter(round(t[1]) for t in titles).most_common(1)[0][0]
        mode_s = Counter(round(t[2]) for t in titles).most_common(1)[0][0]
        for f, ty, ts in titles:
            if abs(ty - mode_y) > 3 or abs(ts - mode_s) > 2:
                print(
                    f"{f.name} [WARN] title-drift: title at y={ty:.0f}, size={ts:.0f} (deck baseline y={mode_y}, size={mode_s})"
                )
                warnings += 1

    if len(files) >= 2 and len(header_bars) >= 3:
        mode_fill = Counter(h[1] for h in header_bars).most_common(1)[0][0]
        mode_xy = Counter((h[2], h[3]) for h in header_bars).most_common(1)[0][0]
        outliers = [
            f"{name}({fill}@({x},{y}))"
            for name, fill, x, y in header_bars
            if fill != mode_fill or abs(x - mode_xy[0]) > 6 or abs(y - mode_xy[1]) > 6
        ]
        if outliers:
            print(
                f"DECK [WARN] header-bar-drift: baseline {mode_fill}@({mode_xy[0]},{mode_xy[1]}); outlier(s): {', '.join(outliers)}"
            )
            warnings += 1

    if len(files) >= 2 and len(range_map) >= 2:
        details = "; ".join(f"{k}: {', '.join(v)}" for k, v in sorted(range_map.items()))
        print(f"DECK [WARN] range-symbol-mix: mixed range symbols across deck ({details})")
        warnings += 1

    if len(files) >= 2 and len(all_radii) > 4:
        radii_str = ", ".join(str(r) for r in sorted(all_radii))
        print(f"DECK [WARN] radius-sprawl: {len(all_radii)} distinct rect rx values ({radii_str})")
        warnings += 1

    if placeholder_slides:
        print(f"DECK [INFO] placeholders: {', '.join(placeholder_slides)}")

    if show_numbers and per_slide_nums:
        print("--- NUMBERS SUMMARY ---")
        for name, nums in per_slide_nums:
            uniq = list(dict.fromkeys(nums))
            print(f"{name}: {', '.join(uniq[:24])}{' ...' if len(uniq) > 24 else ''}")

    if errors == 0 and warnings == 0:
        print(f"OK: scanned {len(files)} slide(s), 0 error(s), 0 warning(s).")
    else:
        print(f"SUMMARY: {len(files)} slide(s), {errors} error(s), {warnings} warning(s).")

    if errors > 0 or (strict and warnings > 0):
        return 2
    return 0


def _extract_svg_numbers(path: Path) -> Counter[str]:
    res = check_svg(path)
    return Counter(res["numbers"])  # type: ignore[arg-type]


def run_diff_numbers(before: Path, after: Path) -> int:
    if before.is_file() and after.is_file():
        pairs = [(before, after)]
    elif before.is_dir() and after.is_dir():
        after_map = {p.name: p for p in _collect_svg_files(after)}
        pairs = [(p, after_map[p.name]) for p in _collect_svg_files(before) if p.name in after_map]
        if not pairs:
            print("No matching SVG filenames found between before/after directories.", file=sys.stderr)
            return 1
    else:
        print("--diff-numbers requires two SVG files or two directories.", file=sys.stderr)
        return 1

    missing_total = 0
    for b_path, a_path in pairs:
        b_cnt = _extract_svg_numbers(b_path)
        a_cnt = _extract_svg_numbers(a_path)
        missing = list((b_cnt - a_cnt).elements())
        added = list((a_cnt - b_cnt).elements())
        if missing:
            missing_total += len(missing)
            print(f"{a_path.name} [ERROR] missing-numbers: dropped {len(missing)} token(s): {', '.join(missing)}")
        if added:
            print(f"{a_path.name} [INFO] added-numbers: {', '.join(added)}")

    if missing_total == 0:
        print(f"OK: diff-numbers checked {len(pairs)} pair(s), 0 dropped number(s).")
        return 0
    return 2


def run_pptx_scan(pptx_path: Path, *, show_numbers: bool, strict: bool, frozen_text: bool = False) -> int:
    errors = 0
    warnings = 0
    try:
        zf = zipfile.ZipFile(pptx_path, "r")
    except (OSError, zipfile.BadZipFile) as exc:
        print(f"Cannot read PPTX {pptx_path}: {exc}", file=sys.stderr)
        return 1

    with zf:
        slide_names = sorted(
            (n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n)),
            key=lambda s: int(re.search(r"(\d+)", s).group(1)),  # type: ignore[union-attr]
        )
        if not slide_names:
            print(f"No slides found in {pptx_path}", file=sys.stderr)
            return 1

        ea_fonts: Counter[str] = Counter()
        latin_fonts: Counter[str] = Counter()
        missing_ea_slides: list[str] = []
        shadow_slides: list[str] = []
        placeholder_slides: list[str] = []
        per_slide_nums: list[tuple[str, list[str]]] = []
        sldnum_slides = 0
        shape_counts: list[int] = []

        for sname in slide_names:
            short = Path(sname).name
            root = ET.fromstring(zf.read(sname))
            sp_count = sum(1 for e in root.iter() if _local(e.tag) in ("sp", "pic", "graphicFrame", "grpSp"))
            shape_counts.append(sp_count)

            shdw_count = sum(1 for e in root.iter() if _local(e.tag) == "outerShdw")
            if shdw_count:
                shadow_slides.append(f"{short}({shdw_count})")

            has_sldnum = any(
                (_local(e.tag) == "ph" and e.attrib.get("type") == "sldNum")
                or (_local(e.tag) == "fld" and str(e.attrib.get("type", "")).lower() == "slidenum")
                for e in root.iter()
            )
            if has_sldnum:
                sldnum_slides += 1

            cjk_missing_ea = 0
            slide_findings: list[tuple[str, str, str]] = []
            slide_placeholders: list[str] = []
            slide_nums: list[str] = []

            for p_el in root.iter():
                if _local(p_el.tag) != "p":
                    continue
                p_parts: list[str] = []
                max_sz = 0
                for child in p_el:
                    ctag = _local(child.tag)
                    if ctag not in ("r", "fld"):
                        continue
                    txt = "".join(e.text or "" for e in child if _local(e.tag) == "t")
                    if txt:
                        p_parts.append(txt)
                    rpr = next((e for e in child if _local(e.tag) == "rPr"), None)
                    has_ea = False
                    if rpr is not None:
                        sz = int(_to_float(rpr.attrib.get("sz"), 0))
                        if sz > max_sz:
                            max_sz = sz
                        if rpr.attrib.get("i") in ("1", "true") and _CJK_RE.search(txt):
                            slide_findings.append(("ERROR", "cjk-italic", f"italic CJK text: '{txt.strip()[:24]}'"))
                        for ch in rpr:
                            lname = _local(ch.tag)
                            tf = ch.attrib.get("typeface")
                            if lname == "ea" and tf:
                                ea_fonts[tf] += 1
                                has_ea = True
                            elif lname == "latin" and tf:
                                latin_fonts[tf] += 1
                    if ctag == "r" and _CJK_RE.search(txt) and not has_ea:
                        cjk_missing_ea += 1

                p_text = "".join(p_parts).strip()
                if p_text:
                    _check_text_rules(
                        p_text,
                        is_heading=max_sz >= 2000,
                        findings=slide_findings,
                        placeholders=slide_placeholders,
                        numbers_found=slide_nums,
                        frozen_text=frozen_text,
                    )

            for level, rule, detail in slide_findings:
                print(f"{short} [{level}] {rule}: {detail}")
                if level == "ERROR":
                    errors += 1
                elif level == "WARN":
                    warnings += 1

            if slide_placeholders:
                placeholder_slides.append(f"{short}({len(slide_placeholders)})")
            if slide_nums:
                per_slide_nums.append((short, slide_nums))
            if cjk_missing_ea:
                missing_ea_slides.append(f"{short}({cjk_missing_ea})")

        notes_non_empty = 0
        for nname in zf.namelist():
            if re.match(r"^ppt/notesSlides/notesSlide\d+\.xml$", nname):
                nroot = ET.fromstring(zf.read(nname))
                ntext = "".join(
                    e.text or ""
                    for e in nroot.iter()
                    if _local(e.tag) == "t"
                ).strip()
                # Ignore bare slide number digit in notes placeholder
                if ntext and not ntext.isdigit():
                    notes_non_empty += 1

        if missing_ea_slides:
            print(f"{pptx_path.name} [WARN] missing-ea-font: CJK runs without <a:ea> on {', '.join(missing_ea_slides)}")
            warnings += 1
        if shadow_slides:
            print(f"{pptx_path.name} [WARN] residual-shadow: <a:outerShdw> on {', '.join(shadow_slides)}")
            warnings += 1

        unsafe_found = sorted(
            {f for f in (*ea_fonts.keys(), *latin_fonts.keys()) if any(u in f.lower() for u in _UNSAFE_FONTS)}
        )
        if unsafe_found:
            print(f"{pptx_path.name} [WARN] unsafe-font: non-Windows fallback font(s): {', '.join(unsafe_found)}")
            warnings += 1

        if placeholder_slides:
            print(f"DECK [INFO] placeholders: {', '.join(placeholder_slides)}")

        if show_numbers and per_slide_nums:
            print("--- NUMBERS SUMMARY ---")
            for name, nums in per_slide_nums:
                uniq = list(dict.fromkeys(nums))
                print(f"{name}: {', '.join(uniq[:24])}{' ...' if len(uniq) > 24 else ''}")

        ea_str = ", ".join(f"{k}({v})" for k, v in ea_fonts.most_common(5)) or "none"
        latin_str = ", ".join(f"{k}({v})" for k, v in latin_fonts.most_common(5)) or "none"
        print(
            f"{pptx_path.name} [INFO] stats: slides={len(slide_names)}, shapes={min(shape_counts)}..{max(shape_counts)}, "
            f"sldNum_slides={sldnum_slides}, notes_non_empty={notes_non_empty}, ea=[{ea_str}], latin=[{latin_str}]"
        )
        if errors == 0 and warnings == 0:
            print(f"OK: scanned {len(slide_names)} slide(s), 0 error(s), 0 warning(s).")
        else:
            print(f"SUMMARY: {len(slide_names)} slide(s), {errors} error(s), {warnings} warning(s).")

    if errors > 0 or (strict and warnings > 0):
        return 2
    return 0


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Zero-dependency unslop & consistency checker for Nebula PPT (SVG / PPTX)."
    )
    parser.add_argument("target", nargs="?", help="SVG file, directory of SVGs, or .pptx file")
    parser.add_argument("--diff-numbers", nargs=2, metavar=("BEFORE", "AFTER"), help="Compare numeric tokens between before/after SVG(s)")
    parser.add_argument("--numbers", action="store_true", help="Print compact per-slide numeric token summary")
    parser.add_argument("--strict", action="store_true", help="Exit with code 2 on WARN as well as ERROR")
    parser.add_argument("--frozen-text", action="store_true", help="Skip text-content/punctuation rules for frozen-text routes like Beautify")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.diff_numbers:
        return run_diff_numbers(Path(args.diff_numbers[0]), Path(args.diff_numbers[1]))
    if not args.target:
        parser.print_help(sys.stderr)
        return 1

    target = Path(args.target)
    if not target.exists():
        print(f"Path not found: {target}", file=sys.stderr)
        return 1
    if target.is_file() and target.suffix.lower() == ".pptx":
        return run_pptx_scan(target, show_numbers=args.numbers, strict=args.strict, frozen_text=args.frozen_text)
    return run_svg_scan(target, show_numbers=args.numbers, strict=args.strict, frozen_text=args.frozen_text)


if __name__ == "__main__":
    raise SystemExit(main())
