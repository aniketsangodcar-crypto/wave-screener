"""Put the shared menu on every page, including the ones tools regenerate."""
from hub.feed import ROOT


def stamp():
    docs = ROOT / "docs"
    for page in [*docs.glob("*.html"), *docs.glob("*/*.html")]:
        html = page.read_text(encoding="utf-8")
        if "desk-nav.js" in html:
            continue
        tag = f'<script src="{"" if page.parent == docs else "../"}desk-nav.js" defer></script>\n'
        i = html.rfind("</body>")
        page.write_text(html[:i] + tag + html[i:] if i >= 0 else html + "\n" + tag, encoding="utf-8")


if __name__ == "__main__":
    stamp()
