"""Serve the local FixFinder UI. Run: python app.py"""
import argparse
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from engine import Index, LIBRARIES

INDEX = Index()
HERE = Path(__file__).resolve().parent
EXAMPLES = {
    "dates": ("Date range endpoints", "date_range endpoint excludes last date", "pandas", "2.2"),
    "quantile": ("Quantile keyword", "nearest quantile estimate keyword", "numpy", "1.21"),
    "trace": ("Missing DataFrame method", 'Traceback (most recent call last):\n  File "report.py", line 8, in build\n    df.iteritems()\nAttributeError: DataFrame object has no attribute iteritems', "pandas", "2.1"),
}


def page(content, section="Search"):
    nav = "".join(f'<a href="{url}" aria-current="{("page" if name == section else "false")}">{name}</a>'
                  for name, url in (("Search", "/"), ("Corpus", "/corpus")))
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>{section} · FixFinder</title>
    <link rel="stylesheet" href="/style.css"></head><body>
    <header><div class="bar"><a class="brand" href="/"><span class="mark" aria-hidden="true">ƒ</span>FixFinder</a>
    <nav aria-label="Main navigation">{nav}</nav></div></header><main>{content}</main></body></html>'''


def record(row, position):
    d = row["doc"]
    badge = row["version_label"]
    return f'''<li><article><div class="meta"><span>#{position:02}</span> {escape(d["library"])} · {d["source_year"]}</div>
    <h4><a href="{escape(d["url"], quote=True)}">{escape(d["title"])}</a></h4>
    <p>{escape(d["fix"])}</p><details><summary>Example and ranking details</summary>
    <pre><code>{escape(d["example"])}</code></pre>
    <p>{escape(badge)} · {escape(d["minimum"])} ≤ version &lt; {escape(d["before"])}</p>
    <p>{escape(d["status"].title())} · BM25 {row["bm25"]:.2f} · Reranked score {row["score"]:.3f}</p>
    </details></article></li>'''


def results_panel(result):
    context = " ".join(s for s in (result["library"], result["version"]) if s) or "all libraries"
    if not result["baseline"]:
        return '<section class="empty" id="results"><h2>No matching records</h2><p>Try the method name or the failing keyword. The corpus covers selected pandas and NumPy issues.</p></section>'
    cols = []
    for key, title, subtitle in (("baseline", "BM25 baseline", "Text relevance"), ("aware", "Version-aware", "Text + contextual metadata")):
        items = "".join(record(row, i) for i, row in enumerate(result[key][:5], 1))
        cols.append(f'<section class="column {key}"><div class="colhead"><h3>{title}</h3><span>{subtitle}</span></div><ol>{items}</ol></section>')
    return f'<section id="results"><div class="sectionhead"><h2>Ranking comparison</h2><span>{escape(context)} · top {min(5,len(result["aware"]))}</span></div><div class="columns">{"".join(cols)}</div></section>'


def search_page(query="", library="", version="", result=None, error=""):
    options = '<option value="">Both libraries</option>'
    for lib in LIBRARIES:
        selected = " selected" if library == lib else ""
        options += f'<option value="{lib}"{selected}>{("NumPy" if lib == "numpy" else "pandas")}</option>'
    examples = "".join(f'<a href="/?example={k}">{escape(v[0])} <span aria-hidden="true">↗</span></a>' for k,v in EXAMPLES.items())
    alert = f'<p role="alert">{escape(error)}</p>' if error else ""
    content = f'''<div class="intro"><h1>Developer error search<span>.</span></h1>
    <p>Find a fix for your error and compare how the rankings change with your library version.</p></div>
    <form method="post" action="/search#results"><label for="query">Error or stack trace</label>
    <textarea id="query" name="query" maxlength="8000" required placeholder="Paste an exception, stack trace, or API name…">{escape(query)}</textarea>
    <div class="controls"><div><label for="library">Library</label><select id="library" name="library">{options}</select></div>
    <div><label for="version">Version <small>optional</small></label>
    <input id="version" name="version" value="{escape(version, quote=True)}" maxlength="20" placeholder="e.g. 1.24.4"></div>
    <button type="submit">Compare results <span aria-hidden="true">→</span></button></div>{alert}</form>
    <div class="examples"><strong>Try an example</strong>{examples}</div>'''
    if result is not None:
        content += results_panel(result)
    return page(content)


def corpus_page():
    groups = []
    for library in LIBRARIES:
        docs = [d for d in INDEX.docs.values() if d["library"] == library]
        rows = "".join(f'<li><a href="{escape(d["url"], quote=True)}">{escape(d["title"])}</a><span>{escape(d["status"])} · {d["source_year"]}</span></li>' for d in docs)
        groups.append(f'<section class="corpus"><h2>{library} <small>{len(docs)} records</small></h2><ul>{rows}</ul></section>')
    return page(f'<div class="intro"><h1>Source corpus<span>.</span></h1><p>{len(INDEX.docs)} troubleshooting records drawn from release notes, API references, and GitHub issues.</p></div>' + "".join(groups), "Corpus")


class Handler(BaseHTTPRequestHandler):
    def send_body(self, body, status=200, mime="text/html"):
        payload = body.encode("utf8")
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/style.css":
            self.send_body((HERE / "style.css").read_text(encoding="utf8"), mime="text/css")
        elif url.path == "/corpus":
            self.send_body(corpus_page())
        elif url.path == "/":
            example = parse_qs(url.query).get("example", [""])[0]
            if example in EXAMPLES:
                _, q, lib, ver = EXAMPLES[example]
                self.send_body(search_page(q, lib, ver, INDEX.search(q, lib, ver)))
            else:
                self.send_body(search_page())
        else:
            self.send_error(404)

    def do_POST(self):
        if urlsplit(self.path).path != "/search":
            return self.send_error(404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 100000:
                return self.send_error(413)
            values = parse_qs(self.rfile.read(size).decode("utf8"), max_num_fields=8)
        except ValueError:
            return self.send_error(400)
        q, lib, ver = (values.get(key, [""])[0].strip() for key in ("query", "library", "version"))
        try:
            result = INDEX.search(q, lib, ver)
        except ValueError as exc:
            return self.send_body(search_page(q, lib, ver, error=str(exc)), 400)
        self.send_body(search_page(q, lib, ver, result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Start the local FixFinder search interface.")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"FixFinder is ready at http://127.0.0.1:{server.server_port}  (Ctrl+C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
