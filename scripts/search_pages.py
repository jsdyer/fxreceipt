"""Generate crawlable working examples from the same form as the main page."""
from html import escape
import json
import re


def options(currencies, selected):
    groups = []
    for historical, label in ((False, "Current series"), (True, "Historical dates only")):
        choices = []
        for code, info in sorted(currencies.items()):
            if info["historical"] != historical:
                continue
            mark = " selected" if code == selected else ""
            suffix = " (through " + escape(info["last"]) + ")" if historical else ""
            limit = f' data-last="{escape(info["last"])}"' if historical else ""
            choices.append(f'<option value="{escape(code)}"{mark}{limit}>{escape(code)} · {escape(info["name"])}{suffix}</option>')
        if choices:
            groups.append(f'<optgroup label="{label}">{"".join(choices)}</optgroup>')
    return "".join(groups)


def render_pages(stage, tool, pages):
    source = (stage / "index.html").read_text(encoding="utf-8")
    for path, title, description, defaults in pages:
        folder = stage / path
        folder.mkdir(exist_ok=True)
        url = "https://coolcode.ca" + tool["url"] + (path + "/" if path else "")
        page = re.sub(r"<title>.*?</title>", lambda _: "<title>" + escape(title) + " · CoolCode</title>", source, count=1)
        page = re.sub(r'<meta name="description" content="[^"]*">', lambda _: '<meta name="description" content="' + escape(description) + '">', page, count=1)
        page = re.sub(r'<link rel="canonical"[^>]*>|<meta property="og:[^>]*>', "", page)
        head = '<link rel="canonical" href="' + escape(url) + '">'
        for prop, value in (("title", title), ("type", "website"), ("url", url), ("description", description)):
            head += '<meta property="og:' + prop + '" content="' + escape(value) + '">'
        schema = {"@context":"https://schema.org","@type":"WebApplication","name":title,"url":url,"description":description,"operatingSystem":"Any","applicationCategory":"UtilitiesApplication","offers":{"@type":"Offer","price":"0","priceCurrency":"CAD"}}
        page = page.replace("</head>", head + '<script type="application/ld+json">' + json.dumps(schema).replace("<", "\\u003c") + "</script></head>", 1)
        if path:
            page = re.sub(r'((?:href|src)=")\./', r'\1../', page)
            page = re.sub(r"(<h1(?: [^>]*)?>).*?</h1>", lambda m: m[1] + escape(title) + "</h1>", page, count=1, flags=re.S)
            if path != "usd-to-cad":
                page = re.sub(r"<!-- example-intro -->.*?</p>", lambda _: escape(description) + "</p>", page, count=1, flags=re.S)
            attrs = "".join(' data-' + key + '="' + escape(value) + '"' for key, value in defaults.items())
            page = page.replace("<body", "<body" + attrs, 1)
        if path == "usd-to-cad":
            card_help = ('Use the Bank of Canada’s daily average below to price a US-dollar purchase. For a Mastercard estimate, '
                         '<a href="https://www.mastercard.com/ca/en/personal/get-support/currency-exchange-rate-converter.html" '
                         'rel="noreferrer">open the card network’s calculator</a> for your transaction date. '
                         '<a href="/field-notes/checking-a-card-conversion/#mastercard">Compare the two with a posted charge</a>.</p>')
            page = re.sub(r"<!-- example-intro -->.*?</p>", lambda _: card_help, page, count=1, flags=re.S)
        snapshot = json.loads((stage / "boc-snapshot.json").read_text())
        last = snapshot["rows"][-1]
        base, quote = defaults.get("base", "USD"), defaults.get("quote", "CAD")
        rate = (1 if base == "CAD" else last[base]) / (1 if quote == "CAD" else last[quote])
        printed = f"100.00 {base} = {100 * rate:,.2f} {quote}"
        page = page.replace("Loading conversion…", printed)
        page = page.replace('id="quick-detail" role="status"></p>', 'id="quick-detail" role="status">Saved Bank of Canada rate for ' + escape(last["date"]) + '. The converter checks for newer observations when opened.</p>')
        for field, selected in (("base", base), ("quote", quote)):
            tag = f'<select id="quick-{field}">'
            page = page.replace(tag, tag + options(snapshot["currencies"], selected))
        (folder / "index.html").write_text(page, encoding="utf-8")

PAGES = [('',
  'Bank of Canada Currency Converter and Card Charge Check',
  'Convert USD, EUR, GBP, JPY and more with Bank of Canada daily rates. See annual CAD averages '
  'and compare a dated purchase with the amount charged to your card.',
  {}),
 ('usd-to-cad',
  'USD to CAD Currency Converter',
  'Convert US dollars to Canadian dollars using a dated Bank of Canada rate. Check a Mastercard purchase against the network’s own rate and your posted charge.',
  {'base': 'USD', 'quote': 'CAD'}),
 ('cad-to-inr',
  'CAD to INR Currency Converter',
  'Convert C$100 to Indian rupees. The Bank publishes Canadian dollars per rupee, so this view '
  'uses the reciprocal of that day’s published rate.',
  {'base': 'CAD', 'quote': 'INR'})]
