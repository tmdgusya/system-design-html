"""시스템 설계서 Markdown 을 표지·목차·번호 그림이 있는 HTML 한 파일로 만들고 검사한다.

사용: python3 render.py <설계서.md> <출력.html> [--subtitle 글] [--cover "이름=값"]... [--link-base 주소]
      [--title 글] [--lib mermaid.min.js] [--shots 폴더]
"""
import argparse, base64, glob, html, json, mimetypes, os, pathlib, posixpath, re, shutil, subprocess, sys, tempfile

LIBS = [".tmp/mermaid/node_modules/mermaid/dist/mermaid.min.js",
        "node_modules/mermaid/dist/mermaid.min.js",
        "node_modules/.bun/mermaid@*/node_modules/mermaid/dist/mermaid.min.js",
        "node_modules/.pnpm/mermaid@*/node_modules/mermaid/dist/mermaid.min.js"]
BROWSERS = ["chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome", "msedge",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
ITEM = re.compile(r"^( *)(- |\* |\d+\. )(.*)$")
MIN_FONT = 9
# A4 본문 폭(약 672px)에 이보다 넓은 가로 흐름도를 넣으면 글자가 작아져 세로로 다시 그린다.
WIDE = 950


def fail(message):
    raise SystemExit(f"✗ {message}")


def find_lib(given):
    given = given or os.environ.get("MERMAID_LIB")
    if given:
        return given if os.path.isfile(given) else fail(f"Mermaid 파일이 없다: {given}")
    for folder in [pathlib.Path.cwd(), *pathlib.Path.cwd().parents]:
        for pattern in LIBS:
            hits = sorted(glob.glob(str(folder / pattern)))
            if hits:
                return hits[-1]
    fail("mermaid.min.js 를 찾지 못했다. 작업 폴더에서 한 번 설치하거나 --lib 로 경로를 준다\n  npm install --prefix .tmp/mermaid mermaid@12.2.0")


def find_browser():
    for name in BROWSERS:
        if shutil.which(name) or os.path.isfile(name):
            return shutil.which(name) or name
    fail("Chromium·Chrome 을 찾지 못했다. 그림을 그릴 수 없다")


def chrome(browser, page, *flags):
    return subprocess.run([browser, "--headless", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                           "--virtual-time-budget=20000", *flags, pathlib.Path(page).resolve().as_uri()],
                          capture_output=True, encoding="utf-8", timeout=180).stdout


class Doc:
    def __init__(self, text, folder, link_base):
        self.meta, body = {}, text
        front = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
        if front:
            self.meta = {k: v.strip().strip("\"'") for k, v in re.findall(r"^([\w-]+):[ \t]*(.*)$", front.group(1), re.M)}
            body = front.group(2)
        self.folder, self.link_base = folder, link_base
        self.figures, self.toc, self.lead, self.plain_links = [], [], [], []
        self.title = self.meta.get("title", "")
        self.main = self.blocks(body.split("\n"))

    def href(self, url):
        if re.match(r"^(https?:|mailto:)", url) or url.startswith("#"):
            return url
        if self.link_base:
            return self.link_base.rstrip("/") + "/" + posixpath.normpath(url)
        return None

    def link(self, m):
        text, url = m.group(1), m.group(2)
        target = self.href(html.unescape(url))
        if target is None:
            self.plain_links.append(url)
            return text
        return f'<a href="{html.escape(target)}">{text}</a>'

    def image(self, m):
        path = os.path.join(self.folder, m.group(2))
        if not os.path.isfile(path):
            fail(f"그림 파일이 없다: {m.group(2)}")
        kind = mimetypes.guess_type(path)[0] or "image/png"
        data = base64.b64encode(open(path, "rb").read()).decode()
        return f'<img alt="{html.escape(m.group(1))}" src="data:{kind};base64,{data}">'

    def inline(self, text):
        codes = []
        text = re.sub(r"`([^`]+)`", lambda m: (codes.append(m.group(1)), f"\0{len(codes) - 1}\0")[1], text)
        text = html.escape(text, quote=False).replace("&lt;br&gt;", "<br>")
        text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", self.image, text)
        text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", self.link, text)
        text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
        return re.sub("\0(\\d+)\0", lambda m: f"<code>{html.escape(codes[int(m.group(1))], quote=False)}</code>", text)

    def table(self, rows):
        rows = [[c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", r.strip().removeprefix("|").removesuffix("|"))] for r in rows]
        head, body = rows[0], rows[2:]
        short = {k for k in range(len(head)) if all(len(r[k]) <= 10 for r in [head, *body] if k < len(r))}
        row = lambda cells, tag: "<tr>" + "".join(
            f'<{tag}{" class=nw" if k in short else ""}>{self.inline(c)}</{tag}>' for k, c in enumerate(cells)) + "</tr>"
        return f'<div class="tw"><table><thead>{row(head, "th")}</thead><tbody>{"".join(row(r, "td") for r in body)}</tbody></table></div>'

    def items(self, lines):
        base, out, i = len(ITEM.match(lines[0]).group(1)), [], 0
        tag = "ol" if ITEM.match(lines[0]).group(2)[0].isdigit() else "ul"
        while i < len(lines):
            text, j = [ITEM.match(lines[i]).group(3)], i + 1
            while j < len(lines) and not (ITEM.match(lines[j]) and len(ITEM.match(lines[j]).group(1)) <= base):
                j += 1
            inner = lines[i + 1:j]
            while inner and not ITEM.match(inner[0]):
                text.append(inner.pop(0).strip())
            out.append(f"<li>{self.inline(' '.join(text))}{self.items(inner) if inner else ''}</li>")
            i = j
        return f"<{tag}>{''.join(out)}</{tag}>"

    def blocks(self, lines):
        out, i, sec, sub, heading, caption = [], 0, 0, 0, "", None
        while i < len(lines):
            line = lines[i]
            fence = re.match(r"^```(\w*)", line)
            if fence:
                j = i + 1
                while j < len(lines) and not lines[j].startswith("```"):
                    j += 1
                if j == len(lines):
                    fail(f"코드 블록이 닫히지 않았다: {line}")
                code = "\n".join(lines[i + 1:j])
                if fence.group(1) == "mermaid":
                    self.figures.append(code)
                    n = len(self.figures)
                    out.append(f'<div class="fig">@@FIG{n}@@<div class="cap">그림 {n}. {self.inline(caption or heading)}</div></div>')
                    caption = None
                else:
                    out.append(f"<pre>{html.escape(code, quote=False)}</pre>")
                i = j + 1
                continue
            note = re.match(r"^<!--\s*그림:\s*(.+?)\s*-->$", line)
            if note:
                caption = note.group(1)
            elif line.startswith("# "):
                self.title = self.title or line[2:].strip()
            elif line.startswith("## "):
                text, sub = line[3:].strip(), 0
                numbered = re.match(r"^(\d+)\.\s+(.+)$", text)
                sec = int(numbered.group(1)) if numbered else 0
                anchor = f"s{sec}" if sec else f"a{len(self.toc) + 1}"
                heading = numbered.group(2) if numbered else text
                self.toc.append((anchor, text))
                out.append(f'<h2 id="{anchor}">{self.inline(text)}</h2>')
            elif re.match(r"^#{3,4} ", line):
                level, text = line.split(" ", 1)
                given = re.match(r"^\d+(\.\d+)+\s+(.+)$", text)
                heading = given.group(2) if given else text
                if len(level) == 3:
                    sub += 1
                    if not given and sec:
                        text = f"{sec}.{sub} {text}"
                out.append(f"<h{len(level)}>{self.inline(text)}</h{len(level)}>")
            elif line.startswith("|"):
                j = i
                while j < len(lines) and lines[j].startswith("|"):
                    j += 1
                out.append(self.table(lines[i:j]))
                i = j
                continue
            elif ITEM.match(line):
                ordered = lambda m: m.group(2)[0].isdigit()
                first, j = ITEM.match(line), i + 1
                while j < len(lines) and (ITEM.match(lines[j]) or re.match(r"^ +\S", lines[j])):
                    m = ITEM.match(lines[j])
                    if m and len(m.group(1)) <= len(first.group(1)) and ordered(m) != ordered(first):
                        break
                    j += 1
                out.append(self.items(lines[i:j]))
                i = j
                continue
            elif line.strip() and not line.startswith("<!--"):
                quote, j, para = line.startswith(">"), i, []
                while j < len(lines) and lines[j].strip() and lines[j].startswith(">") == quote and (
                        j == i or not (re.match(r"^(#{1,4} |```|\||<!--)", lines[j]) or ITEM.match(lines[j]))):
                    para.append(lines[j].lstrip("> ").strip() if quote else lines[j].strip())
                    j += 1
                text = f"<p>{self.inline(' '.join(para))}</p>"
                (out if self.toc else self.lead).append(f"<blockquote>{text}</blockquote>" if quote else text)
                i = j
                continue
            i += 1
        return "\n".join(out)


def draw(figures, lib, browser, folder):
    page = os.path.join(folder, "figures.html")
    config = {"startOnLoad": False, "theme": "neutral", "securityLevel": "strict", "htmlLabels": False,
              "fontFamily": "Noto Sans CJK KR, Malgun Gothic, Apple SD Gothic Neo, sans-serif", "themeVariables": {"fontSize": "13px"},
              "sequence": {"useMaxWidth": True, "mirrorActors": False}, "flowchart": {"useMaxWidth": True, "htmlLabels": False}}
    body = "".join(f'<pre class="m">{html.escape(f)}</pre>' for f in figures)
    script = """(async () => { let i = 0; for (const n of [...document.querySelectorAll(".m")]) { i++;
      try { let code = n.textContent, r = await mermaid.render("fig" + i, code);
        const wide = Number((r.svg.match(/viewBox="[-\\d.]+ [-\\d.]+ ([\\d.]+)/) || [])[1]);
        if (wide > WIDE && /^\\s*(flowchart|graph)\\s+(LR|RL)/.test(code))
          r = await mermaid.render("fig" + i + "tb", code.replace(/(flowchart|graph)\\s+(LR|RL)/, "$1 TB"));
        n.outerHTML = "<!--S-->" + r.svg + "<!--E-->";
      } catch (e) { n.outerHTML = "<b class=bad>" + i + ": " + String(e).replace(/[<>&]/g, " ") + "</b>"; } } })()""".replace("WIDE", str(WIDE))
    with open(page, "w", encoding="utf-8") as f:
        f.write(f'<meta charset="utf-8"><body>{body}<script src="{pathlib.Path(lib).resolve().as_uri()}"></script>'
                f"<script>mermaid.initialize({json.dumps(config)});{script}</script>")
    dom = chrome(browser, page, "--dump-dom").split("<script")[0]
    bad = re.findall(r'<b class="?bad"?>(.*?)</b>', dom, re.S)
    svgs = re.findall(r"<!--S-->(<svg.*?)<!--E-->", dom, re.S)
    if bad or len(svgs) != len(figures):
        fail("그림을 그리지 못했다\n  " + "\n  ".join(bad or [f"{len(svgs)}/{len(figures)}개만 그려졌다"]))
    return svgs


def check(path, browser, folder, figures):
    probe = """<script>addEventListener("load", () => { const small = [];
      document.querySelectorAll(".fig svg").forEach((s, i) => { const k = s.getBoundingClientRect().width / s.viewBox.baseVal.width;
        const px = Math.min(...[...s.querySelectorAll("text")].map((t) => parseFloat(getComputedStyle(t).fontSize) * k)); if (px < MIN) small.push([i + 1, Math.round(px * 10) / 10]); });
      const links = [...document.querySelectorAll('a[href^="#"]')].filter((a) => !document.getElementById(a.hash.slice(1))).map((a) => a.hash);
      document.body.dataset.check = JSON.stringify({ over: document.documentElement.scrollWidth - document.documentElement.clientWidth, small, links, figures: document.querySelectorAll(".fig svg").length }); })</script>""".replace("MIN", str(MIN_FONT))
    page = os.path.join(folder, "check.html")
    source = open(path, encoding="utf-8").read()
    with open(page, "w", encoding="utf-8") as f:
        f.write(source.replace("</body>", probe + "</body>"))
    problems = []
    for width in (1000, 500):
        found = re.search(r'data-check="([^"]*)"', chrome(browser, page, f"--window-size={width},900", "--dump-dom"))
        if not found:
            fail("검사 화면을 열지 못했다")
        r = json.loads(html.unescape(found.group(1)))
        if r["over"] > 0:
            problems.append(f"! 폭 {width}px 에서 가로로 {r['over']}px 넘친다")
        if width == 1000:
            problems += [f"! 그림 {n} 글자가 {px}px 로 작다. 그림을 나누거나 노드를 줄인다" for n, px in r["small"]]
            problems += [f"! 문서 안 링크 {x} 의 자리가 없다" for x in r["links"]]
            if r["figures"] != figures:
                problems.append("! 그림 수가 원고와 다르다")
    return problems


def shots(path, browser, folder):
    if not shutil.which("magick"):
        print("! ImageMagick 이 없어 캡처를 나누지 못했다. 브라우저로 직접 본다")
        return
    os.makedirs(folder, exist_ok=True)
    for old in glob.glob(os.path.join(folder, "page-*.png")):
        os.remove(old)
    full = os.path.join(folder, "full.png")
    chrome(browser, path, "--window-size=1000,60000", f"--screenshot={os.path.abspath(full)}")
    subprocess.run(["magick", full, "-trim", "+repage", "-crop", "x2200", "+repage", os.path.join(folder, "page-%02d.png")], check=True)
    os.remove(full)
    print(f"캡처 {len(glob.glob(os.path.join(folder, 'page-*.png')))}장: {folder}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("source"); p.add_argument("output")
    p.add_argument("--title"); p.add_argument("--subtitle", default=""); p.add_argument("--cover", action="append", default=[])
    p.add_argument("--link-base"); p.add_argument("--lib"); p.add_argument("--shots")
    a = p.parse_args()
    browser = find_browser()
    doc = Doc(open(a.source, encoding="utf-8").read(), os.path.dirname(os.path.abspath(a.source)), a.link_base)
    title = a.title or doc.title or fail("제목(# 제목)이 없다")
    if not doc.toc:
        fail("절(## 1. 이름)이 없다")
    given = {}
    for item in a.cover:
        key, sep, value = item.partition("=")
        if not sep:
            fail(f"--cover 는 이름=값 으로 쓴다: {item}")
        given[key.strip()] = value.strip()
    cover = {"문서 상태": doc.meta.get("status") or "초안", "문서 ID": doc.meta.get("id", ""), "작성일": doc.meta.get("date", ""), "기준": doc.meta.get("basis", "")}
    cover = {k: v for k, v in {**cover, **given}.items() if v}
    with tempfile.TemporaryDirectory() as folder:
        body = doc.main
        for n, svg in enumerate(draw(doc.figures, find_lib(a.lib), browser, folder) if doc.figures else [], 1):
            body = body.replace(f"@@FIG{n}@@", svg)
        css = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../assets/style.css"), encoding="utf-8").read()
        rows = "".join(f"<tr><th>{html.escape(k)}</th><td>{doc.inline(v)}</td></tr>" for k, v in cover.items())
        # 첫 문단이 「질문: … 답: …」 모양이면 답만 요약으로 쓴다.
        lead = re.sub(r"^<p>질문:.*?\s답:\s*", "<p>", "".join(doc.lead), count=1, flags=re.S)
        lead = lead.replace("<p>", "<p><b>요약.</b> ", 1)
        toc = "".join(f'<li{"" if re.match(r"^[0-9]+[.]", t) else " class=plain"}><a href="#{i}">{doc.inline(t)}</a></li>' for i, t in doc.toc)
        page = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="only light"><title>{html.escape(title)}</title><style>
{css}  .toc ol {{ list-style: none; padding-left: 0; }}
</style></head><body>
<section class="cover"><h1>{html.escape(title)}</h1>{f'<div class="sub">{html.escape(a.subtitle)}</div>' if a.subtitle else ''}<table>{rows}</table></section>
<section class="toc"><h2>목차</h2><ol>{toc}</ol></section>
{f'<div class="note">{lead}</div>' if lead else ''}
{body}
</body></html>
"""
        os.makedirs(os.path.dirname(os.path.abspath(a.output)), exist_ok=True)
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(page)
        problems = check(a.output, browser, folder, len(doc.figures))
    if problems:
        print("\n".join(problems))
    if doc.plain_links:
        print(f"· 상대 링크 {len(doc.plain_links)}개는 글로만 넣었다(--link-base 로 주소를 줄 수 있다): {', '.join(sorted(set(doc.plain_links))[:5])}")
    print(f"✓ {os.path.abspath(a.output)}\n  절 {len(doc.toc)} · 그림 {len(doc.figures)} · 경고 {len(problems)} · {os.path.getsize(a.output) // 1024}KB")
    if a.shots:
        shots(a.output, browser, a.shots)


if __name__ == "__main__":
    main()
