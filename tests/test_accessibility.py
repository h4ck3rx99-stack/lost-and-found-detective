"""Accessibility tests for static HTML templates using Python's html.parser."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

import pytest

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


class _A11yHTMLParser(HTMLParser):
    """Collect structural and ARIA accessibility facts from an HTML document."""

    def __init__(self) -> None:
        super().__init__()
        self.html_lang: str | None = None
        self.main_count: int = 0
        self.main_ids: list[str] = []
        self.skip_links: list[str] = []
        self.label_for_ids: set[str] = set()
        self.inside_label: bool = False
        self.form_controls: list[dict[str, str | bool | None]] = []
        self.images: list[dict[str, str | None]] = []
        self.buttons: list[dict[str, str | None]] = []
        self.current_button: dict[str, str | None] | None = None
        self.aria_live_regions: list[str] = []
        self.positive_tabindex: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        tag = tag.lower()

        if tag == "html":
            self.html_lang = attr_map.get("lang")

        if tag == "main":
            self.main_count += 1
            if attr_map.get("id"):
                self.main_ids.append(attr_map["id"] or "")

        if tag == "a":
            href = attr_map.get("href") or ""
            cls = attr_map.get("class") or ""
            if "skip" in cls.lower() or href in ("#main", "#main-content"):
                self.skip_links.append(href)

        if tag == "label":
            self.inside_label = True
            if attr_map.get("for"):
                self.label_for_ids.add(attr_map["for"] or "")

        if tag in ("input", "select", "textarea"):
            input_type = (attr_map.get("type") or "").lower()
            if input_type != "hidden":
                self.form_controls.append(
                    {
                        "tag": tag,
                        "id": attr_map.get("id"),
                        "aria_label": attr_map.get("aria-label"),
                        "aria_labelledby": attr_map.get("aria-labelledby"),
                        "wrapped_by_label": self.inside_label,
                    }
                )

        if tag == "img":
            self.images.append({"src": attr_map.get("src"), "alt": attr_map.get("alt")})

        if tag == "button":
            self.current_button = {
                "id": attr_map.get("id"),
                "aria_label": attr_map.get("aria-label"),
                "aria_labelledby": attr_map.get("aria-labelledby"),
                "text": "",
            }

        if attr_map.get("aria-live"):
            self.aria_live_regions.append(attr_map["aria-live"] or "")

        if "tabindex" in attr_map and attr_map["tabindex"] is not None:
            try:
                if int(attr_map["tabindex"]) > 0:
                    self.positive_tabindex.append(f"<{tag} tabindex='{attr_map['tabindex']}'>")
            except ValueError:
                pass

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "label":
            self.inside_label = False
        if tag == "button" and self.current_button is not None:
            self.buttons.append(self.current_button)
            self.current_button = None

    def handle_data(self, data: str) -> None:
        if self.current_button is not None:
            self.current_button["text"] = (self.current_button["text"] or "") + data.strip()


def _html_files() -> list[Path]:
    """Return all HTML files under static/."""
    return sorted(STATIC_DIR.rglob("*.html"))


@pytest.mark.parametrize("html_path", _html_files(), ids=lambda p: p.name)
def test_static_html_accessibility(html_path: Path) -> None:
    """Verify semantic landmarks, skip link, labels, alt text, ARIA live, and tabindex."""
    parser = _A11yHTMLParser()
    parser.feed(html_path.read_text(encoding="utf-8"))

    assert parser.html_lang and parser.html_lang.strip(), f"{html_path.name}: missing <html lang>"
    assert parser.main_count == 1, f"{html_path.name}: expected 1 <main>, found {parser.main_count}"

    valid_targets = {f"#{mid}" for mid in parser.main_ids} | {"#main", "#main-content"}
    assert any(href in valid_targets for href in parser.skip_links), (
        f"{html_path.name}: missing skip link targeting <main> ({parser.skip_links})"
    )

    for ctrl in parser.form_controls:
        has_label = (
            bool(ctrl["wrapped_by_label"])
            or (ctrl["id"] in parser.label_for_ids)
            or bool(ctrl["aria_label"])
            or bool(ctrl["aria_labelledby"])
        )
        assert has_label, f"{html_path.name}: unlabeled form control {ctrl}"

    for img in parser.images:
        assert img["alt"] is not None, f"{html_path.name}: <img> missing alt attribute: {img}"

    for btn in parser.buttons:
        if not (btn["text"] or "").strip():
            assert btn["aria_label"] or btn["aria_labelledby"], (
                f"{html_path.name}: icon-only button missing aria-label: {btn}"
            )

    assert len(parser.aria_live_regions) >= 1, f"{html_path.name}: missing aria-live region"
    assert not parser.positive_tabindex, (
        f"{html_path.name}: positive tabindex found: {parser.positive_tabindex}"
    )
