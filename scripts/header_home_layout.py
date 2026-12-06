"""Add a persistent home link to Material's shared site-name slot."""

from html import escape
import re


_HEADER = re.compile(r'<header\b[^>]*\bdata-md-component="header"[^>]*>.*?</header>', re.DOTALL)
_LOGO_HREF = re.compile(r'<a\s+href="([^"]+)"[^>]*\bdata-md-component="logo"')
_SITE_NAME = re.compile(
    r'(<div class="md-header__topic">\s*)<span class="md-ellipsis">(.*?)</span>',
    re.DOTALL,
)


def on_post_page(output, *, page, config):
    page_header = _HEADER.search(output)
    if page_header is None:
        raise ValueError(f"{page.url}: Material header not found")
    header = page_header.group()
    home = _LOGO_HREF.search(header)
    if home is None:
        raise ValueError(f"{page.url}: Material home URL not found")

    # Reuse Material's already escaped, base-path-aware logo target.
    def link(match):
        label = escape(f'{config.site_name}首頁', quote=True)
        return (
            f'{match[1]}<a href="{home[1]}" class="md-ellipsis market-site-home" '
            f'aria-label="{label}">{match[2]}</a>'
        )

    header, count = _SITE_NAME.subn(link, header)
    if count != 1:
        raise ValueError(f"{page.url}: expected one Material site-name slot; got {count}")
    return output[:page_header.start()] + header + output[page_header.end():]
