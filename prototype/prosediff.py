"""Prototype word-level diff for prose (.txt, one paragraph per line).

usage: python3 prosediff.py OLD NEW [--html out.html] [--ansi]

Pipeline:
  1. align paragraphs (line-level diff)
  2. pair up changed paragraphs by similarity
  3. word-level diff inside each pair, with "semantic cleanup" so changes read
     as whole words/phrases instead of noisy fragments
  4. paragraphs rewritten past a threshold are shown as replaced wholesale
"""
import difflib
import html
import re
import sys

TOKEN = re.compile(r"\w+(?:'\w+)*|\s+|[^\w\s]")
REWRITE_THRESHOLD = 0.45   # below this similarity, show paragraph as fully replaced
PAIR_THRESHOLD = 0.35      # min similarity to treat two paragraphs as "the same, edited"


def tokens(s):
    return TOKEN.findall(s)


def word_diff(a, b):
    """Return list of (op, text) with op in {'=', '-', '+'}."""
    ta, tb = tokens(a), tokens(b)
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    segs = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            segs.append(["=", "".join(ta[i1:i2])])
        else:
            if i2 > i1:
                segs.append(["-", "".join(ta[i1:i2])])
            if j2 > j1:
                segs.append(["+", "".join(tb[j1:j2])])
    return semantic_cleanup(segs)


def _is_trivial_equal(text):
    """Small equal runs sandwiched between changes are absorbed into the change,
    so 'had forgotten' vs 'forgot' reads as one phrase swap, not three fragments."""
    if not text.strip():
        return True
    words = re.findall(r"\w+", text)
    return len(words) <= 1 and len(text.strip()) <= 3


def semantic_cleanup(segs):
    # absorb trivial equals between two change segments
    out = []
    for i, (op, t) in enumerate(segs):
        if (op == "=" and 0 < i < len(segs) - 1
                and segs[i - 1][0] != "=" and segs[i + 1][0] != "="
                and _is_trivial_equal(t)):
            out.append(["-", t])
            out.append(["+", t])
        else:
            out.append([op, t])
    # coalesce each change cluster into one deletion followed by one insertion
    merged, dele, ins = [], "", ""
    for op, t in out + [["=", ""]]:
        if op == "-":
            dele += t
        elif op == "+":
            ins += t
        else:
            if dele:
                merged.append(("-", dele))
            if ins:
                merged.append(("+", ins))
            dele = ins = ""
            if t:
                merged.append(("=", t))
    return merged


def similarity(a, b):
    return difflib.SequenceMatcher(None, tokens(a), tokens(b), autojunk=False).ratio()


def pair_block(old, new):
    """Align paragraphs inside a changed block (monotonic DP on similarity)."""
    n, m = len(old), len(new)
    sim = [[similarity(o, w) for w in new] for o in old]
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            take = sim[i][j] + best[i + 1][j + 1] if sim[i][j] >= PAIR_THRESHOLD else -1
            best[i][j] = max(take, best[i + 1][j], best[i][j + 1])
    i = j = 0
    result = []
    while i < n or j < m:
        if i < n and j < m and sim[i][j] >= PAIR_THRESHOLD and best[i][j] == sim[i][j] + best[i + 1][j + 1]:
            result.append(("pair", old[i], new[j], sim[i][j])); i += 1; j += 1
        elif i < n and (j == m or best[i][j] == best[i + 1][j]):
            result.append(("del", old[i], None, 0)); i += 1
        else:
            result.append(("ins", None, new[j], 0)); j += 1
    return result


def diff_document(old_text, new_text):
    """Yield (kind, line_no_new, payload) per paragraph."""
    a, b = old_text.split("\n"), new_text.split("\n")
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    rows = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                rows.append(("same", j1 + k + 1, a[i1 + k]))
            continue
        j = j1
        for kind, o, w, sim in pair_block(a[i1:i2], b[j1:j2]):
            if kind == "pair":
                j += 1
                if o.rstrip() == w.rstrip():
                    rows.append(("ws", j, w))
                elif sim < REWRITE_THRESHOLD:
                    rows.append(("rewrite", j, (o, w)))
                else:
                    rows.append(("edit", j, word_diff(o, w)))
            elif kind == "del":
                rows.append(("del", None, o))
            else:
                j += 1
                rows.append(("ins", j, w))
    return rows


# ---------------------------------------------------------------- renderers

def render_ansi(rows, context=False):
    R, G, D, X = "\033[9;31m", "\033[32m", "\033[2m", "\033[0m"
    for kind, ln, p in rows:
        tag = f"{D}{ln if ln else '-':>4}{X} "
        if kind == "same":
            if context:
                print(tag + p)
        elif kind == "ws":
            print(tag + f"{D}[whitespace only]{X}")
        elif kind == "edit":
            print(tag + "".join(t if op == "=" else (R if op == "-" else G) + t + X for op, t in p))
        elif kind == "rewrite":
            print(tag + f"{R}{p[0]}{X}\n     {G}{p[1]}{X}")
        elif kind == "del":
            print(tag + R + p + X)
        elif kind == "ins":
            print(tag + G + p + X)
        if kind != "same":
            print()


def render_html(rows, title):
    e = html.escape
    body, n = [], 0

    def chg(cls, text):
        nonlocal n
        n += 1
        return f'<{cls} id="c{n}" class="chg">{e(text)}</{cls}>'

    for kind, ln, p in rows:
        if kind == "same":
            body.append(f"<p>{e(p) or '&nbsp;'}</p>")
        elif kind == "ws":
            body.append(f'<p class="ws" title="whitespace-only change">{e(p)}</p>')
        elif kind == "edit":
            body.append("<p class=edited>" + "".join(
                e(t) if op == "=" else chg("del" if op == "-" else "ins", t) for op, t in p) + "</p>")
        elif kind == "rewrite":
            body.append(f'<div class="rewrite chg" id="c{n+1}"><span class=lbl>rewritten</span>'
                        f'<p><del>{e(p[0])}</del></p><p><ins>{e(p[1])}</ins></p></div>')
            n += 1
        elif kind == "del":
            body.append(f'<p class="pdel">{chg("del", p)}</p>')
        elif kind == "ins":
            body.append(f'<p class="pins">{chg("ins", p)}</p>')

    return f"""<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>{e(title)}</title><style>
:root{{--bg:#fbfaf7;--fg:#222;--mut:#888;--del:#b3261e;--delbg:#fbe4e2;--ins:#1b6b2f;--insbg:#dcf3e1;--hl:#ffe9a8}}
@media (prefers-color-scheme:dark){{:root{{--bg:#1c1b19;--fg:#e6e3dc;--mut:#8a867e;--del:#ff8a80;--delbg:#4a1f1c;--ins:#8fe0a0;--insbg:#1d3d26;--hl:#5a4a10}}}}
body{{background:var(--bg);color:var(--fg);font:18px/1.65 Georgia,'Iowan Old Style',serif;margin:0}}
main{{max-width:44rem;margin:0 auto;padding:4.5rem 16px 40vh}}
p{{margin:0 0 .9em}}
del{{color:var(--del);background:var(--delbg);text-decoration:line-through;border-radius:3px;padding:0 2px}}
ins{{color:var(--ins);background:var(--insbg);text-decoration:none;border-radius:3px;padding:0 2px}}
body.hide-del del{{display:none}}
.rewrite{{border-left:3px solid var(--del);padding-left:12px;margin:0 0 .9em;position:relative}}
.lbl,.ws::after{{font:12px system-ui;color:var(--mut);text-transform:uppercase;letter-spacing:.05em}}
.ws::after{{content:" · whitespace only"}}
.chg.cur{{outline:3px solid var(--hl);outline-offset:2px}}
header{{position:fixed;top:0;left:0;right:0;background:var(--bg);border-bottom:1px solid #8884;
 font:14px system-ui;padding:10px 16px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}}
button{{font:inherit;padding:4px 10px;border-radius:6px;border:1px solid #8886;background:transparent;color:inherit;cursor:pointer}}
</style></head><body><header><b>{e(title)}</b><span id=pos>{n} changes</span>
<button onclick="go(-1)">← prev (k)</button><button onclick="go(1)">next (j) →</button>
<label><input type=checkbox onchange="document.body.classList.toggle('hide-del',this.checked)"> hide deletions (preview result)</label>
</header><main>{''.join(body)}</main><script>
const cs=[...document.querySelectorAll('.chg')].filter(x=>!x.closest('.rewrite')||x.classList.contains('rewrite'));
let i=-1;function go(d){{if(!cs.length)return;cs[i]?.classList.remove('cur');i=(i+d+cs.length)%cs.length;
cs[i].classList.add('cur');cs[i].scrollIntoView({{block:'center',behavior:'smooth'}});
document.getElementById('pos').textContent=`change ${{i+1}} / ${{cs.length}}`}}
addEventListener('keydown',e=>{{if(e.key=='j')go(1);if(e.key=='k')go(-1)}});
</script></body></html>"""


if __name__ == "__main__":
    args = sys.argv[1:]
    old_p, new_p = args[0], args[1]
    rows = diff_document(open(old_p, encoding="utf-8").read(), open(new_p, encoding="utf-8").read())
    if "--html" in args:
        out = args[args.index("--html") + 1]
        open(out, "w", encoding="utf-8").write(render_html(rows, new_p.split("/")[-1]))
        print("wrote", out)
    if "--ansi" in args or "--html" not in args:
        render_ansi(rows)
