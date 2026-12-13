#!/usr/bin/env python3
# Builds the mark anchors of a Tiny5 font by rule, from its .kbitx source, and
# writes them as the custom_anchors of a bdf2ufo config file. Every anchor
# comes from here: bdf2ufo keeps custom anchors as they are.
#
# Marks: each mark is drawn where it sits on "o", one advance of "o" to the
# left. Its mark anchor ("_top", ...) is the base anchor of "o", moved by that
# advance; an ogonek or a horn mark has its anchor at its top left pixel.
# Marks above and below also get a base anchor of their own, so that a second
# mark stacks on them with one blank row in between.
#
# Letters (Latin, Greek, Cyrillic, Hebrew, the small caps), the dotted circle
# and the spaces get the anchors of the marks the font has:
#   top       centred on the pixels, one blank row above them
#   bottom    centred on the pixels, one blank row below them (or the baseline)
#   ogonek    one pixel left of the rightmost pixel of the lowest row
#   horn      one pixel right of the pixels, on the top row
#   right     at the advance
#   Hebrew    the marks above (top, topLeft, topRight) sit as on "o", centred,
#             or aligned with the left or right pixel; center (dagesh) is
#             centred, on the second row
# A precomposed letter keeps the column of its base letter's anchor, so that
# marks line up on "l" and "ḷ", moved with the base letter where the
# glyph draws it beside a mark (as "Ἀ" beside its breathing). The dotted
# circle and the spaces take the anchors of "o".
#
# Other characters with a precomposed form, such as "<" (in "≮") or "¨" (in
# "΅"), get the anchor where the precomposed glyph draws the mark.
#
# The overrides file replaces any of these, per glyph and anchor.
#
# With --test, it also writes a text file that shows every anchor, to check
# them in a font viewer: every letter with one mark per anchor, every mark,
# and the strings Shaperglot checks (if shaperglot is installed).
#
# (C) 2026 Gissio
# License: MIT

import argparse
import os
import re

import yaml
from fontTools import agl
from fontTools import unicodedata as fontunicodedata
from kbitfont import KbitFont

try:
    import unicodedata2 as unicodedata
except ImportError:
    import unicodedata

# The anchor of each mark
MARK_ANCHORS = {
    chr(code): anchor
    for first, last, anchor in (
        (0x0300, 0x0314, "top"),
        (0x0315, 0x0315, "right"),
        (0x0316, 0x0319, "bottom"),
        (0x031A, 0x031A, "top"),
        (0x031B, 0x031B, "horn"),
        (0x031C, 0x0327, "bottom"),
        (0x0328, 0x0328, "ogonek"),
        (0x0329, 0x0333, "bottom"),
        (0x0334, 0x0337, "right"),
        # The long solidus negates symbols, as in "≮"
        (0x0338, 0x0338, "center"),
        (0x0339, 0x033C, "bottom"),
        (0x033D, 0x0344, "top"),
        (0x0345, 0x0345, "bottom"),
        (0x0346, 0x0346, "top"),
        (0x0347, 0x0349, "bottom"),
        (0x034A, 0x034C, "top"),
        (0x034D, 0x034E, "bottom"),
        (0x0350, 0x0352, "top"),
        (0x0353, 0x0356, "bottom"),
        (0x0357, 0x0357, "top"),
        (0x0358, 0x0358, "right"),
        (0x0359, 0x035A, "bottom"),
        (0x035B, 0x035B, "top"),
        (0x035C, 0x035C, "bottom"),
        (0x035D, 0x035E, "top"),
        (0x035F, 0x035F, "bottom"),
        (0x0360, 0x0361, "top"),
        (0x0362, 0x0362, "bottom"),
        (0x0363, 0x036F, "top"),
        (0x0483, 0x0487, "top"),
        (0x1DC0, 0x1DC1, "top"),
        (0x1DC3, 0x1DC9, "top"),
        (0x1DCA, 0x1DCA, "bottom"),
        (0x2DE0, 0x2DFF, "top"),
        (0xA66F, 0xA66F, "top"),
        (0xA674, 0xA67D, "top"),
        (0xA69E, 0xA69F, "top"),
        (0xFE20, 0xFE26, "top"),
        (0xFE27, 0xFE2D, "bottom"),
        (0xFE2E, 0xFE2F, "top"),
        # Hebrew
        (0x05B0, 0x05B8, "bottom"),
        (0x05B9, 0x05BA, "topLeft"),
        (0x05BB, 0x05BB, "bottom"),
        (0x05BC, 0x05BC, "center"),
        (0x05BD, 0x05BD, "bottom"),
        (0x05BF, 0x05BF, "top"),
        (0x05C1, 0x05C1, "topRight"),
        (0x05C2, 0x05C2, "topLeft"),
        (0x05C4, 0x05C4, "top"),
        (0x05C5, 0x05C5, "bottom"),
        (0x05C7, 0x05C7, "bottom"),
        (0xFB1E, 0xFB1E, "top"),
    )
    for code in range(first, last + 1)
}

# The anchors of the letters of each script
SCRIPT_ANCHORS = {
    "Latn": ("top", "bottom", "ogonek", "horn", "right"),
    "Grek": ("top", "bottom"),
    "Cyrl": ("top", "bottom"),
    "Hebr": ("top", "bottom", "topLeft", "topRight", "center"),
}
# The dotted circle and the spaces (a mark on its own) take every anchor
ANY_SCRIPT_BASES = "\u25cc \u00a0"
# The letter marks are drawn on
REFERENCE = "o"
# The anchors after which a second mark stacks
STACKING_ANCHORS = ("top", "bottom", "topLeft", "topRight")

# The mark that shows each anchor of a letter in the test file: marks with no
# precomposed letters, so that every letter shows its own anchor
PROBE_MARKS = {
    "Latn": {
        "top": "\u030d",
        "bottom": "\u0329",
        "ogonek": "\u0328",
        "horn": "\u031b",
        "right": "\u0315",
    },
    "Grek": {"top": "\u030d", "bottom": "\u0329"},
    "Cyrl": {"top": "\u030d", "bottom": "\u0329"},
    "Hebr": {
        "center": "\u05bc",
        "topLeft": "\u05b9",
        "topRight": "\u05c1",
        "top": "\u05c4",
        "bottom": "\u05b8",
    },
}
# The letters that show each mark in the test file (no precomposed forms)
TEST_BASES = {"Latn": "\u0254\u0186\u25cc", "Hebr": "\u05d1\u25cc"}
TEST_LINE_LENGTH = 32


def get_pixels(glyph):
    """Returns the set pixels of a glyph, as (x, y), y up from the baseline."""
    pixels = set()
    for row_index, row in enumerate(glyph.bitmap):
        y = glyph.y - 1 - row_index
        for column_index, color in enumerate(row):
            if color >= 0x80:
                pixels.add((glyph.x + column_index, y))
    return pixels


def get_anchor(pixels, anchor, script, advance, reference_top):
    """Returns the position of a letter's anchor by rule, or None."""
    if anchor == "right":
        return [advance, 0]
    if not pixels:
        return None

    xs = [x for x, _ in pixels]
    ys = [y for _, y in pixels]
    left, right, bottom, top = min(xs), max(xs), min(ys), max(ys)
    center = left + (right - left + 1) // 2

    if anchor == "top":
        return [center, reference_top if script == "Hebr" else top + 2]
    if anchor == "bottom":
        return [center, min(bottom, 0) - 1]
    if anchor == "topLeft":
        return [left, reference_top]
    if anchor == "topRight":
        return [right, reference_top]
    if anchor == "center":
        return [center, 1]
    if anchor == "ogonek":
        # Left of a stem alone, as on "Į" in Tiny5, never under it: under a
        # stem without a serif, the ogonek reads as the stem going on. (Mono's
        # "Į" has it under the stem only because "I" has a bottom serif.)
        return [max(x for x, y in pixels if y == bottom) - 1, bottom]
    if anchor == "horn":
        return [right + 1, top]
    return None


def get_mark_anchor(pixels, anchor, reference_anchor, reference_advance):
    """Returns the position of a mark's anchor: an ogonek's top left pixel
    attaches below the letter's anchor, a horn's top left pixel at it; the
    other marks sit as on the reference letter, one advance to the left."""
    if anchor in ("ogonek", "horn") and pixels:
        top = max(y for _, y in pixels)
        left = min(x for x, y in pixels if y == top)
        return [left, top + 1 if anchor == "ogonek" else top]
    return [reference_anchor[0] - reference_advance, reference_anchor[1]]


def get_character(key):
    """Returns the character of a glyph key (a character or a glyph name)."""
    if len(key) == 1:
        return key
    character = agl.toUnicode(key.split(".")[0])
    return character if len(character) == 1 else None


def get_script(key):
    """Returns the script of a letter, if it is one that gets anchors."""
    character = get_character(key)
    if character is None:
        return None
    category = unicodedata.category(character)
    if not category.startswith("L") or category == "Lm":
        return None
    script = fontunicodedata.script(character)
    return script if script in SCRIPT_ANCHORS else None


def get_base_letter(key):
    """Returns the letter a precomposed letter is made from, or None."""
    if len(key) != 1:
        return None
    decomposition = unicodedata.normalize("NFD", key)
    if len(decomposition) > 1 and not unicodedata.combining(decomposition[0]):
        return decomposition[0]
    return None


def shift_pixels(pixels, shift):
    return {(x + shift[0], y + shift[1]) for x, y in pixels}


def get_mark_shift(composed, base, mark):
    """Returns how far a precomposed glyph moves a mark from where the mark
    glyph draws it, relative to the base, or None if the precomposed glyph is
    not the base and the mark, each moved."""
    if not base or not mark:
        return None
    # The base may move, and the mark may cover pixels of the base, so try
    # every shift that puts the first pixel of each on a pixel of the
    # precomposed glyph
    base_first = min(base)
    mark_first = min(mark)
    for base_x, base_y in sorted(composed):
        base_shift = (base_x - base_first[0], base_y - base_first[1])
        moved_base = shift_pixels(base, base_shift)
        if not moved_base <= composed:
            continue
        for mark_x, mark_y in sorted(composed):
            mark_shift = (mark_x - mark_first[0], mark_y - mark_first[1])
            if moved_base | shift_pixels(mark, mark_shift) == composed:
                return (mark_shift[0] - base_shift[0], mark_shift[1] - base_shift[1])
    return None


def get_base_shift(composed, base):
    """Returns how far a precomposed glyph moves its base letter to the side:
    the smallest horizontal shift that puts the base letter's pixels, on
    their rows, inside the glyph, or 0."""
    if not base:
        return 0
    shifts = [x - min(base)[0] for x, y in composed if y == min(base)[1]]
    shifts = [shift for shift in shifts if shift_pixels(base, (shift, 0)) <= composed]
    return min(shifts, key=abs) if shifts else 0


def build_anchors(font, overrides):
    """Returns the anchors of the font, by glyph key and anchor name."""
    glyphs = {chr(code): glyph for code, glyph in font.characters.items()}
    for name, glyph in font.named_glyphs.items():
        if name.endswith(".sc"):
            glyphs[name] = glyph
    pixels = {key: get_pixels(glyph) for key, glyph in glyphs.items()}

    reference = pixels[REFERENCE]
    reference_advance = glyphs[REFERENCE].advance
    reference_top = get_anchor(reference, "top", "Latn", reference_advance, 0)[1]
    # The anchors of the marks the font has
    font_anchors = {anchor for mark, anchor in MARK_ANCHORS.items() if mark in glyphs}
    anchors = {}

    # Marks
    for key, anchor in MARK_ANCHORS.items():
        if key not in glyphs:
            continue
        script = "Hebr" if is_hebrew(key) else "Latn"
        reference_anchor = get_anchor(reference, anchor, script, reference_advance, reference_top)
        x, y = get_mark_anchor(pixels[key], anchor, reference_anchor, reference_advance)
        glyph_anchors = {f"_{anchor}": [x, y]}
        if anchor in STACKING_ANCHORS and pixels[key]:
            ys = [py for _, py in pixels[key]]
            glyph_anchors[anchor] = [x, max(ys) + 2 if anchor.startswith("top") else min(ys) - 1]
        elif anchor != "center":
            glyph_anchors[anchor] = [x, y]
        anchors[key] = glyph_anchors

    # Letters, the dotted circle and the spaces
    for key, glyph in glyphs.items():
        if key in ANY_SCRIPT_BASES:
            names = SCRIPT_ANCHORS["Latn"] + SCRIPT_ANCHORS["Hebr"]
            letter_pixels, script = reference, "Latn"
        else:
            script = get_script(key)
            if script is None:
                continue
            names = SCRIPT_ANCHORS[script]
            letter_pixels = pixels[key]
        glyph_anchors = {}
        for name in dict.fromkeys(names):
            if name not in font_anchors:
                continue
            position = get_anchor(letter_pixels, name, script, glyph.advance, reference_top)
            if position is not None:
                glyph_anchors[name] = position
        if glyph_anchors:
            anchors[key] = glyph_anchors

    # Other characters with a precomposed form: where it draws the mark
    for key in glyphs:
        decomposition = unicodedata.normalize("NFD", key) if len(key) == 1 else ""
        if len(decomposition) != 2:
            continue
        base, mark = decomposition
        anchor = MARK_ANCHORS.get(mark)
        if anchor is None or base not in glyphs or mark not in glyphs or base in MARK_ANCHORS:
            continue
        if anchor in anchors.get(base, {}):
            continue
        shift = get_mark_shift(pixels[key], pixels[base], pixels[mark])
        if shift is None:
            continue
        x, y = anchors[mark][f"_{anchor}"]
        anchors.setdefault(base, {})[anchor] = [x + shift[0], y + shift[1]]

    # Overrides
    for key, glyph_anchors in overrides.items():
        if key not in glyphs:
            raise ValueError(f"Overrides for missing glyph '{key}'")
        anchors.setdefault(key, {}).update({name: list(position) for name, position in glyph_anchors.items()})

    # Precomposed letters: the column of their base letter's anchor, moved
    # with the base letter where the glyph draws it beside a mark (as Greek
    # capitals beside their breathing)
    for key, glyph_anchors in anchors.items():
        base = get_base_letter(key)
        if base is None or base not in anchors:
            continue
        shift = get_base_shift(pixels[key], pixels[base])
        for name, position in glyph_anchors.items():
            if name in ("top", "bottom") and name in anchors[base] and name not in overrides.get(key, {}):
                position[0] = anchors[base][name][0] + shift

    return anchors, glyphs


def is_hebrew(character):
    return "\u0590" <= character <= "\u05ff" or "\ufb1d" <= character <= "\ufb4f"


def get_label(key):
    if len(key) != 1:
        return key
    if ord(key) <= 0xFFFF:
        return f"\\u{ord(key):04x}"
    return f"\\U{ord(key):08x}"


def write_anchors(path, anchors, overrides_path):
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write("# Generated by scripts/build-anchors.py from the .kbitx source and\n")
        f.write(f"# {os.path.basename(overrides_path)}. Do not edit: edit the overrides.\n")
        f.write("# Positions are in pixels, relative to the glyph's origin.\n")
        f.write("custom_anchors:\n")
        for key, glyph_anchors in anchors.items():
            character = get_character(key)
            name = unicodedata.name(character, "").lower() if character else ""
            f.write(f'  "{get_label(key)}":{" # " + name if name else ""}\n')
            for anchor, (x, y) in glyph_anchors.items():
                f.write(f'    "{anchor}": [{x}, {y}]\n')


def get_shaperglot_strings():
    """Returns the strings Shaperglot shapes to check that marks attach."""
    try:
        import shaperglot
    except ImportError:
        return None

    languages = shaperglot.Languages()
    pattern = re.compile(r"shaping the text '(.*?)'(?= and shaping|, no marks)")
    strings = set()
    for code in languages.keys():
        for check in languages[code].checks:
            for implementation in check.implementations:
                if "no marks are left unattached" in implementation:
                    strings.update(pattern.findall(implementation))
    return sorted(strings)


def write_lines(f, clusters):
    for index in range(0, len(clusters), TEST_LINE_LENGTH):
        f.write(" ".join(clusters[index : index + TEST_LINE_LENGTH]) + "\n")


def write_test(path, anchors, glyphs, family):
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(f"{family.upper()} ANCHOR TEST\n")
        f.write("Generated by scripts/build-anchors.py. A mark that sits off its\n")
        f.write("column, or that touches or overlaps its letter, shows a wrong anchor.\n\n")

        f.write("1. LETTERS: every letter with one mark per anchor\n\n")
        for script, probes in PROBE_MARKS.items():
            letters = [key for key in anchors if len(key) == 1 and get_script(key) == script]
            for anchor, mark in probes.items():
                clusters = [letter + mark for letter in letters if anchor in anchors[letter]]
                if mark in glyphs and clusters:
                    f.write(f"{script} {anchor} (U+{ord(mark):04X})\n")
                    write_lines(f, clusters)
                    f.write("\n")

        f.write("2. MARKS: every mark on a few letters, and stacked on itself\n\n")
        for anchor in dict.fromkeys(MARK_ANCHORS.values()):
            marks = [mark for mark, name in MARK_ANCHORS.items() if name == anchor and mark in glyphs]
            for script, letters in TEST_BASES.items():
                script_marks = [mark for mark in marks if is_hebrew(mark) == (script == "Hebr")]
                if not script_marks:
                    continue
                f.write(f"{script} {anchor}\n")
                for letter in letters:
                    write_lines(f, [letter + mark for mark in script_marks])
                if anchor in STACKING_ANCHORS:
                    write_lines(f, [letters[0] + mark + mark for mark in script_marks])
                f.write("\n")

        strings = get_shaperglot_strings()
        if strings:
            f.write("3. SHAPERGLOT: the strings Shaperglot checks that the font covers\n\n")
            write_lines(f, [s for s in strings if all(c in glyphs for c in s if c != "\u200f")])


def main():
    parser = argparse.ArgumentParser(description="Builds the mark anchors of a Tiny5 font.")
    parser.add_argument("kbitx", help="the .kbitx source")
    parser.add_argument("overrides", help="the YAML file with the anchors that replace the rules")
    parser.add_argument("output", help="the bdf2ufo config file to write")
    parser.add_argument("--test", help="the test text file to write")
    parser.add_argument("--family", default="Tiny5", help="the family name, for the test file")
    args = parser.parse_args()

    with open(args.overrides, encoding="utf-8") as f:
        overrides = (yaml.safe_load(f) or {}).get("custom_anchors") or {}
    font = KbitFont.load_kbitx(args.kbitx)

    anchors, glyphs = build_anchors(font, overrides)
    write_anchors(args.output, anchors, args.overrides)
    if args.test:
        write_test(args.test, anchors, glyphs, args.family)


if __name__ == "__main__":
    main()
