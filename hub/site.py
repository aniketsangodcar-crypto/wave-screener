"""Send the old per-tool pages, including ones the tools regenerate, to the single page."""
from hub.feed import ROOT


def stamp():
    docs = ROOT / "docs"
    for page in docs.glob("*/*.html"):
        html = page.read_text(encoding="utf-8")
        if "desk-nav.js" in html:
            continue
        tag = f'<script src="../desk-nav.js"></script>\n'
        i = html.rfind("</body>")
        page.write_text(html[:i] + tag + html[i:] if i >= 0 else html + "\n" + tag, encoding="utf-8")


if __name__ == "__main__":
    stamp()
