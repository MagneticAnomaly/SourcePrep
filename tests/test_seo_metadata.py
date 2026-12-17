"""Regression tests for social metadata, Yale-style OG images, and AI SEO."""
from __future__ import annotations

import re
import struct
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
APPS_DIR = REPO / "websites" / "apps"
APPS = ("marketing", "docs", "payments", "support")
MARKETING_ROUTES = (
    "changelog",
    "compare",
    "download",
    "faq",
    "pricing",
    "research",
    "security",
    "support",
    "terms",
)


def _png_dimensions(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{path} is not a valid PNG"
    length, ctype = struct.unpack(">I4s", data[8:16])
    assert ctype == b"IHDR" and length >= 8, f"{path} missing valid IHDR"
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def test_og_images_are_1200x630_and_stale_copies_are_removed():
    for app in APPS:
        og = APPS_DIR / app / "public/images/og-image.png"
        assert og.is_file(), f"Missing {og}"
        assert _png_dimensions(og) == (1200, 630), f"{og} must be 1200x630"

    ctx_og = REPO / "websites/contextmax/assets/og-card.png"
    assert ctx_og.is_file()
    assert _png_dimensions(ctx_og) == (1200, 630)

    stale_paths = [
        APPS_DIR / "marketing/public/images/opengraph-image.png",
        APPS_DIR / "payments/src/app/opengraph-image.png",
        APPS_DIR / "support/src/app/opengraph-image.png",
        APPS_DIR / "payments/public/images/og-image-dashboard.png",
        APPS_DIR / "support/public/images/og-image-dashboard.png",
        APPS_DIR / "marketing/scripts/generate_layouts.js",
    ]
    for path in stale_paths:
        assert not path.exists(), f"Stale asset should be deleted: {path}"

    # Keep inline broadsheet dashboard image on marketing
    assert (APPS_DIR / "marketing/public/images/og-image-dashboard.png").is_file()


def test_root_layouts_and_metadata_helper_have_unified_social_tags():
    for app in APPS:
        layout = (APPS_DIR / app / "src/app/layout.tsx").read_text(encoding="utf-8")
        assert "metadataBase:" in layout, f"{app} missing metadataBase"
        assert "alternates:" in layout and "canonical: '/'" in layout, f"{app} missing canonical"
        assert "openGraph:" in layout, f"{app} missing openGraph"
        assert "twitter:" in layout, f"{app} missing twitter"
        assert "summary_large_image" in layout, f"{app} missing summary_large_image"
        assert "@SourcePrep" in layout, f"{app} missing @SourcePrep twitter handle"
        assert "/images/og-image.png" in layout, f"{app} missing /images/og-image.png"
        assert "width: 1200" in layout and "height: 630" in layout, f"{app} missing 1200x630"

    helper = (APPS_DIR / "marketing/src/app/metadata-helper.ts").read_text(encoding="utf-8")
    assert "alternates:" in helper and "canonical: path" in helper
    assert "width: 1200" in helper and "height: 630" in helper
    assert "@SourcePrep" in helper
    assert "${title} | SourcePrep" in helper
    assert "/images/og-image.png" in helper

    sb_head = (REPO / "packages/ui/.storybook/manager-head.html").read_text(encoding="utf-8")
    assert 'property="og:image"' in sb_head
    assert 'name="twitter:card"' in sb_head
    assert '@SourcePrep' in sb_head


def test_marketing_subroutes_faq_jsonld_sitemap_and_robots():
    for route in MARKETING_ROUTES:
        layout_path = APPS_DIR / "marketing/src/app" / route / "layout.tsx"
        assert layout_path.is_file(), f"Missing marketing layout: {layout_path}"
        content = layout_path.read_text(encoding="utf-8")
        assert "constructMetadata(" in content, f"{layout_path} must use constructMetadata"

    faq_layout = (APPS_DIR / "marketing/src/app/faq/layout.tsx").read_text(encoding="utf-8")
    assert "FAQPage" in faq_layout
    assert "application/ld+json" in faq_layout
    assert "local RAG" not in faq_layout

    marketing_sitemap = (APPS_DIR / "marketing/src/app/sitemap.ts").read_text(encoding="utf-8")
    assert "'/support'" in marketing_sitemap

    support_robots = (APPS_DIR / "support/src/app/robots.ts").read_text(encoding="utf-8")
    assert "'/admin'" in support_robots and "'/api/'" in support_robots

    # Prevent doubled titles in docs pages that define page metadata
    docs_meta_pages = [
        APPS_DIR / "docs/src/app/guides/audit-enrichment/page.tsx",
        APPS_DIR / "docs/src/app/guides/enterprise-deploy/page.tsx",
        APPS_DIR / "docs/src/app/guides/team-sync/page.tsx",
        APPS_DIR / "docs/src/app/how-it-works/smart-search/page.tsx",
    ]
    for page in docs_meta_pages:
        text = page.read_text(encoding="utf-8")
        assert "SourcePrep Docs" not in text, f"{page} hardcodes template suffix"


def test_llms_txt_structured_data_and_no_stale_brand_terms():
    mkt_llms = (APPS_DIR / "marketing/public/llms.txt").read_text(encoding="utf-8")
    docs_llms = (APPS_DIR / "docs/public/llms.txt").read_text(encoding="utf-8")

    assert mkt_llms.startswith("# SourcePrep\n")
    assert "Apache 2.0" in mkt_llms and "MCP" in mkt_llms
    assert docs_llms.startswith("# SourcePrep Documentation\n")
    assert "Apache-2.0" in docs_llms and "MCP" in docs_llms

    docs_sitemap = (APPS_DIR / "docs/src/app/sitemap.ts").read_text(encoding="utf-8")
    routes = re.findall(r"'(/[a-z0-9/-]+)'", docs_sitemap)
    assert routes, "Expected routes in docs sitemap.ts"
    for route in routes:
        assert f"https://docs.sourceprep.io{route}" in docs_llms, (
            f"docs/public/llms.txt missing sitemap route {route}"
        )

    mkt_layout = (APPS_DIR / "marketing/src/app/layout.tsx").read_text(encoding="utf-8")
    assert "'@graph'" in mkt_layout
    assert "'Organization'" in mkt_layout
    assert "'WebSite'" in mkt_layout
    assert "'SoftwareApplication'" in mkt_layout
    assert "https://www.apache.org/licenses/LICENSE-2.0" in mkt_layout
    assert "https://github.com/MagneticAnomaly/SourcePrep" in mkt_layout

    # Ensure zero stale codenames or old OG dimensions across metadata/AI SEO files
    scan_files = [
        APPS_DIR / "marketing/public/llms.txt",
        APPS_DIR / "docs/public/llms.txt",
        APPS_DIR / "marketing/src/app/metadata-helper.ts",
        APPS_DIR / "marketing/src/app/sitemap.ts",
        APPS_DIR / "support/src/app/robots.ts",
        *(APPS_DIR / app / "src/app/layout.tsx" for app in APPS),
        *(APPS_DIR / "marketing/src/app" / r / "layout.tsx" for r in MARKETING_ROUTES),
    ]
    for path in scan_files:
        txt = path.read_text(encoding="utf-8")
        assert "codrag" not in txt.lower(), f"Stale CoDRAG mention in {path}"
        assert "runprep" not in txt.lower(), f"Stale runprep mention in {path}"
        assert "1245" not in txt and "779" not in txt, f"Old OG dimensions in {path}"
