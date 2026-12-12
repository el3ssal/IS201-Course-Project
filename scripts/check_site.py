#!/usr/bin/env python3
"""Static site check: internal links/assets + meta presence. No network."""
import pathlib, re, sys
docs = pathlib.Path(__file__).resolve().parent.parent / "docs"
errors = []
for page in ["index.html", "index-ar.html"]:
    text = (docs / page).read_text(encoding="utf-8")
    for attr in ["og:image", "og:description", "twitter:card", "canonical", "description"]:
        if attr not in text:
            errors.append(f"{page}: missing {attr}")
    for ref in re.findall(r'(?:href|src)="([^"#]+)"', text):
        if ref.startswith(("http://", "https://", "mailto:")):
            continue
        if not (docs / ref).exists():
            errors.append(f"{page}: broken internal ref {ref}")
for asset in ["style.css", "icon.png", "icon-dark.png", "diagram.svg", "og-image.png", ".nojekyll"]:
    if not (docs / asset).exists():
        errors.append(f"missing docs/{asset}")
if errors:
    print("\n".join(errors)); sys.exit(1)
print("site check OK: 2 pages, links/meta/assets present")
