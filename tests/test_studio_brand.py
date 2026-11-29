"""The recovered original AXIOM mark geometry is locked (docs/studio/DESIGN_LOCK.md)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "studio" / "src" / "brand"
LOWER = "M3 88L30 88L53 48L39 26Z"
UPPER = "M44 21L57 0L109 88L82 88Z"


def paths(svg: str) -> list[str]:
    return re.findall(r'<path\s+d="([^"]+)"', svg)


def test_master_svg_is_the_recovered_original_geometry() -> None:
    svg = (BRAND / "axiom-mark.svg").read_text(encoding="utf-8")
    assert re.search(r'viewBox="0 0 112 88"', svg)
    assert paths(svg) == [LOWER, UPPER]


def test_every_derived_svg_uses_the_identical_paths() -> None:
    for name in ("axiom-mark-white.svg", "axiom-mark-dark.svg", "axiom-mark-titanium.svg"):
        svg = (BRAND / name).read_text(encoding="utf-8")
        assert set(paths(svg)) == {LOWER, UPPER}, name


def test_no_rejected_polygons_remain_in_the_studio_sources() -> None:
    for path in (ROOT / "studio" / "src").rglob("*"):
        if path.suffix in {".ts", ".tsx", ".css", ".svg"} and "test" not in path.name:
            text = path.read_text(encoding="utf-8")
            assert "512,170" not in text, path
            if path.name not in {"axiom-mark.svg"} and path.parent != BRAND:
                assert "M3 88L30 88" not in text, path


def test_app_icons_are_derived_by_the_generator_from_the_master() -> None:
    script = (ROOT / "studio" / "scripts" / "make-brand-assets.py").read_text(encoding="utf-8")
    assert "axiom-mark.svg" in script and "M3 88" not in script  # reads the master, holds no paths
    for name in ("icon.png", "icon.icns", "icon.ico", "128x128.png", "32x32.png"):
        assert (ROOT / "studio" / "src-tauri" / "icons" / name).stat().st_size > 100
