"""Make a copy of a sample chapter with typical AI copy-edit changes, for testing the diff.

usage: python3 make_edited.py samples/original.txt samples/edited.txt
"""
import sys

src, dst = sys.argv[1], sys.argv[2]
text = open(src, encoding="utf-8").read()

EDITS = [
    # grammar/word tweaks inside a very long paragraph
    ("building for three days as Marta watched", "building for three days, and Marta had watched"),
    ("began to wonder whether", "begun to wonder whether"),
    ("any reasonable person would ever need to know", "any reasonable person would need to know"),
    # sentence-start fix
    ("Which in hindsight was perhaps a mistake.", "In hindsight, that was perhaps a mistake."),
    # small insertions / phrase swap inside the longest paragraph
    ("addressed to someone named Ewan", "addressed to a man named Ewan"),
    ("insisted had never been recovered", "insisted had never truly been recovered"),
    ("for reasons that were never explained", "for reasons the letter never explained"),
    # dialogue punctuation
    ('until now." Marta answered flatly.', 'until now," Marta answered flatly.'),
    # whole-line rewrite of a short paragraph
    ('"You should have called sooner." Duncan said when the radio finally crackled back to life.',
     '"Why didn\'t you call?" Duncan demanded, the moment the radio hissed awake.'),
    # whitespace-only change (trailing space)
    ('Duncan asked politely. ', 'Duncan asked politely.'),
    # one-word change late in a long paragraph
    ("A little over eager to see", "A little too eager to see"),
    # sentence inserted mid-paragraph
    ("a skill she had not known she possessed until that afternoon.",
     "a skill she had not known she possessed until that afternoon. Callum did not seem to notice."),
    # new paragraph inserted
    ("left him with a lantern and a tin of biscuits.\n",
     "left him with a lantern and a tin of biscuits.\nHe did not thank her.\n"),
    # sentence reworded with added commas
    ("She watched it for a long time and then went down to find her coat.",
     "She watched it for a long time, then went down to find her coat."),
]

for old, new in EDITS:
    if text.count(old) != 1:
        sys.exit(f"edit anchor not unique/found ({text.count(old)}): {old[:60]!r}")
    text = text.replace(old, new)

open(dst, "w", encoding="utf-8").write(text)
print(f"applied {len(EDITS)} edits -> {dst}")
