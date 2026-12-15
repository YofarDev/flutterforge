"""Storybook night: a whimsical cinematic cue in D major (celesta, felt piano,
pizzicato, flute/clarinet/horn theme, strings, choir pads, light percussion).

Each section of the edit plays a musical ROLE, taken from the section's
`role` field, else from its id (ROLE_OF), else `verse`:

    intro      soft opening; a timpani roll into the next section (≥ 4 bars reads best)
    hit        the title hit
    verse      light groove with the flute theme
    verse2     fuller groove, clarinet theme, kick + side stick
    groove     dance-y (piano 8ths, claps, clarinet arps)
    build      crescendo with the horn theme, toms + harp into the next section
    climax     full orchestra, the theme in the violins
    breakdown  music box over a soft pad
    finale     calm return; the last 3 bars ring the home chord (end card)
"""

from __future__ import annotations

from engine import Engine

ROLE_OF = {"cold": "intro", "title": "hit", "listen": "verse", "tools": "verse2",
           "wardrobe": "groove", "journey": "build", "world": "climax", "hood": "breakdown",
           "finale": "finale"}
TAIL = 3  # bars of ring-out after the edit's last bar

CHORDS = {
    "Dmaj9": ("D", [0, 4, 7, 11, 14]),
    "D": ("D", [0, 4, 7, 12]),
    "Dadd9": ("D", [0, 4, 7, 14]),
    "Bm7": ("B", [0, 3, 7, 10]),
    "Bm": ("B", [0, 3, 7, 12]),
    "Gmaj7": ("G", [0, 4, 7, 11]),
    "G": ("G", [0, 4, 7, 12]),
    "Asus4": ("A", [0, 5, 7, 12]),
    "A": ("A", [0, 4, 7, 12]),
    "A/C#": ("C#", [0, 3, 8, 12]),
    "F#m": ("F#", [0, 3, 7, 12]),
    "Em7": ("E", [0, 3, 7, 10]),
    "G/D": ("D", [0, 5, 9, 12]),
}
CYCLES = {
    "intro": ["Dmaj9", "Bm7", "Gmaj7", "Asus4"],
    "hit": ["Dadd9", "G/D"],
    "verse": ["D", "Bm", "G", "A", "D", "F#m", "G", "A"],
    "verse2": ["Bm", "G", "D", "A", "D", "Bm", "G", "A"],
    "groove": ["G", "A", "F#m", "Bm", "G", "A"],
    "build": ["Em7", "G", "D", "A", "Em7", "G", "Asus4", "A"],
    "climax": ["D", "A/C#", "Bm", "G", "D", "A", "G", "A"],
    "breakdown": ["Bm", "G", "Asus4", "A"],
    "finale": ["D", "G", "Em7", "A", "D", "G", "Em7", "A"],
}

PIANO, CELESTA, GLOCK, MUSICBOX, HARP = 0, 8, 9, 10, 46
PIZZ, STRINGS, SLOWSTR, CELLO, CONTRA = 45, 48, 49, 42, 43
FLUTE, CLARINET, HORN, TIMP, CHOIR, PAD = 73, 71, 60, 47, 52, 89
KICK, SNARE, SIDE, CLAP, CRASH, RIDE, SHAKER, TRI = 36, 38, 37, 39, 49, 51, 82, 81
TOM_L, TOM_M, TOM_H, SPLASH = 41, 45, 48, 52

THEME = {
    0: [(0, "F#5", 1), (1, "A5", 1), (2, "D6", 2)],
    1: [(0, "C#6", 1), (1, "B5", 1), (2, "A5", 1), (3, "F#5", 1)],
    2: [(0, "G5", 1.5), (1.5, "A5", 0.5), (2, "B5", 1), (3, "D6", 1)],
    3: [(0, "C#6", 2), (2, "A5", 2)],
}
THEME2 = {
    0: [(0, "F#5", 1), (1, "A5", 1), (2, "D6", 1.5), (3.5, "E6", 0.5)],
    1: [(0, "F#6", 1), (1, "E6", 1), (2, "D6", 1), (3, "C#6", 1)],
    2: [(0, "B5", 1.5), (1.5, "A5", 0.5), (2, "G5", 1), (3, "B5", 1)],
    3: [(0, "A5", 3), (3, "A5", 0.5), (3.5, "B5", 0.5)],
}
INTRO = [
    [(0, "A5"), (0.5, "D6"), (1, "F#6"), (1.5, "E6"), (2, "D6"), (3, "A5"), (3.5, "B5")],
    [(0, "F#5"), (0.5, "B5"), (1, "D6"), (1.5, "C#6"), (2, "B5"), (3, "F#5"), (3.5, "G5")],
    [(0, "G5"), (0.5, "B5"), (1, "D6"), (1.5, "F#6"), (2, "E6"), (3, "D6"), (3.5, "B5")],
    [(0, "A5"), (1, "D6"), (2, "E6"), (3, "C#6")],
]
STEMS = ("keys", "bells", "strings", "pizz", "winds", "air", "perc")


def role_of(section: dict) -> str:
    r = section.get("role") or ROLE_OF.get(section["id"], "verse")
    return r if r in CYCLES else "verse"


def progression(sections: list[dict]) -> list[str]:
    prog = []
    for s in sections:
        role, n = role_of(s), s["bars"]
        cyc = CYCLES[role]
        for k in range(n):
            name = cyc[k % len(cyc)]
            if role == "build" and k == n - 1:
                name = "A"  # the dominant before the climax
            if role == "build" and k == n - 2 and n >= 3:
                name = "Asus4"
            if role == "finale" and k >= n - 3:
                name = "Dmaj9"  # the end card: home
            prog.append(name)
    prog += ["Dmaj9"] * TAIL
    return prog


class _Writer:
    def __init__(self, eng: Engine):
        self.e = eng
        self.s = {n: eng.stem(n) for n in STEMS}

    def theme_line(self, k):
        """The theme's bar for the k-th bar of a melodic passage (8-bar form)."""
        return (THEME if (k // 4) % 2 == 0 else THEME2)[k % 4]

    def fits(self, bar, line):
        """Drop long theme notes that rub a semitone against the bar's chord."""
        pcs = {p % 12 for p in self.e.tones(bar, 3)}
        out = []
        for b, n, d in line:
            pc = self.e.pn(n) % 12
            clash = pc not in pcs and any((pc - p) % 12 in (1, 11) for p in pcs)
            if clash and d >= 1:
                continue
            out.append((b, n, d))
        return out

    # ---------------------------------------------------------------- roles
    def intro(self, c0, n):
        e, s = self.e, self.s
        t, pn, BEAT, BAR = e.t, e.pn, e.beat, e.bar
        last = c0 + n - 1
        for i, line in enumerate(INTRO[:n]):
            for beat, name in line:
                s["bells"].note(CELESTA, pn(name), t(c0 + i, beat), BEAT * 1.5, 66 if i < 3 else 58)
        for b in range(c0, c0 + n):
            for p in e.voiced(b, 45, 62):
                s["air"].note(PAD, p, t(b), BAR, 52, human=False)
            for p in e.voiced(b, 50, 69):
                s["strings"].note(SLOWSTR, p, t(b), BAR + 0.05, 44, human=False)
        for b in (last - 1, last):
            if b < c0:
                continue
            for k, p in enumerate(e.voiced(b, 50, 66)):
                s["keys"].note(PIANO, p, t(b, k * 0.5), BAR - k * 0.5 * BEAT, 38)
        for k in range(16):  # timpani roll into the next section
            s["perc"].note(TIMP, e.root(last, 2), t(last, 2 + k * 0.125), 0.12, 40 + k * 4)

    def hit(self, h, n):
        e, s = self.e, self.s
        t, pn, BEAT, BAR = e.t, e.pn, e.beat, e.bar
        s["keys"].note(PIANO, e.root(h, 1), t(h), BAR * 2, 92)
        s["keys"].note(PIANO, e.root(h, 2), t(h), BAR * 2, 84)
        for p in e.voiced(h, 62, 78):
            s["keys"].note(PIANO, p, t(h), BAR * 2, 70)
        for k, name in enumerate(["D6", "F#6", "A6", "D7", "E7", "F#7"]):
            s["bells"].note(GLOCK, pn(name), t(h, k * 0.25), BEAT * 2, 70 - k * 3)
        for b in range(h, h + n):
            for p in e.voiced(b, 50, 74):
                s["strings"].note(STRINGS, p, t(b), BAR + 0.05, 84 if b == h else 70, human=False)
            s["strings"].note(CONTRA, e.root(b, 1), t(b), BAR, 90, human=False)
        s["perc"].note(TIMP, e.root(h, 2), t(h), BAR, 112)
        s["perc"].note(0, CRASH, t(h), 2.5, 96, drum=True)
        s["perc"].note(0, KICK, t(h), 0.5, 110, drum=True)
        if n >= 2:
            for p in e.voiced(h + 1, 62, 79):
                s["air"].note(CHOIR, p, t(h + 1), BAR, 46, human=False)

    def verse(self, first, n, second=False):
        e, s = self.e, self.s
        t, pn, BEAT, BAR = e.t, e.pn, e.beat, e.bar
        for b in range(first, first + n):
            k = b - first
            ch = e.voiced(b, 57, 76)
            pattern = [ch[0], ch[1], ch[2], ch[-1], ch[2], ch[1], ch[2], ch[-1]]
            v = 50 if second else 46
            s["keys"].note(PIANO, e.root(b, 2), t(b), BAR * 0.95, v + 8)
            for j, p in enumerate(pattern):
                s["keys"].note(PIANO, p, t(b, j * 0.5), BEAT * 0.9, v - (6 if j % 2 else 0))
            pc = e.voiced(b, 50, 69)
            seq = [e.root(b, 2), pc[-1], pc[1], pc[-1], e.root(b, 2) + 12, pc[-1], pc[1], pc[2]]
            for j, p in enumerate(seq):
                if not second and k < 2 and j % 2:
                    continue
                s["pizz"].note(PIZZ, p, t(b, j * 0.5), BEAT * 0.4, 64 - (8 if j % 2 else 0))
            for p in e.voiced(b, 52, 71):
                s["strings"].note(SLOWSTR, p, t(b), BAR + 0.05, 50, human=False)
            s["strings"].note(CONTRA, e.root(b, 1), t(b), BAR, 56, human=False)
            if not second and k >= 1:
                for beat, name, d in self.fits(b, self.theme_line(k - 1)):
                    s["winds"].note(FLUTE, pn(name), t(b, beat), BEAT * d * 0.95, 68)
            if second:
                for beat, name, d in self.fits(b, self.theme_line(k + 4)):
                    s["winds"].note(CLARINET, pn(name) - 12, t(b, beat), BEAT * d * 0.95, 70)
                    s["bells"].note(CELESTA, pn(name) + 12, t(b, beat), BEAT * d, 40)
            for j in range(8):
                s["perc"].note(0, SHAKER, t(b, j * 0.5), 0.1, 44 if j % 2 else 56, drum=True)
            if second or k >= 4:
                s["perc"].note(0, KICK, t(b), 0.3, 70, drum=True)
                s["perc"].note(0, KICK, t(b, 2.5), 0.3, 54, drum=True)
                s["perc"].note(0, SIDE, t(b, 1), 0.2, 44, drum=True)
                s["perc"].note(0, SIDE, t(b, 3), 0.2, 50, drum=True)
            if k % 2 == 0:
                s["perc"].note(0, TRI, t(b), 1.0, 38, drum=True)

    def verse2(self, first, n):
        self.verse(first, n, second=True)

    def groove(self, w0, n):
        e, s = self.e, self.s
        t, BEAT, BAR = e.t, e.beat, e.bar
        for b in range(w0, w0 + n):
            ch = e.voiced(b, 57, 76)
            s["keys"].note(PIANO, e.root(b, 2), t(b), BAR * 0.95, 58)
            for j, p in enumerate([ch[0], ch[1], ch[2], ch[-1], ch[2], ch[1], ch[2], ch[-1]]):
                s["keys"].note(PIANO, p, t(b, j * 0.5), BEAT * 0.5, 52)
            pc = e.voiced(b, 50, 69)
            for j, p in enumerate([e.root(b, 2), pc[-1], pc[1], pc[-1], e.root(b, 2) + 12, pc[-1], pc[1], pc[2]]):
                s["pizz"].note(PIZZ, p, t(b, j * 0.5), BEAT * 0.4, 74 - (8 if j % 2 else 0))
            cl = e.voiced(b, 62, 79)
            for j, p in enumerate([cl[0], cl[1], cl[2], cl[1], cl[-1], cl[2], cl[1], cl[0]]):
                s["winds"].note(CLARINET, p, t(b, j * 0.5), BEAT * 0.3, 64)
            for j, p in enumerate(e.voiced(b, 79, 93)):
                s["bells"].note(GLOCK, p, t(b, 0.5 + j), BEAT * 0.3, 52)
            for p in e.voiced(b, 52, 71):
                s["strings"].note(SLOWSTR, p, t(b), BAR + 0.05, 56, human=False)
            s["strings"].note(CONTRA, e.root(b, 1), t(b), BAR, 60, human=False)
            s["perc"].note(0, KICK, t(b), 0.3, 76, drum=True)
            s["perc"].note(0, KICK, t(b, 2.5), 0.3, 60, drum=True)
            for beat in (1, 3):
                s["perc"].note(0, CLAP, t(b, beat), 0.2, 70, drum=True)
            for j in range(8):
                s["perc"].note(0, SHAKER, t(b, j * 0.5), 0.1, 48 if j % 2 else 60, drum=True)

    def build(self, j0, jn):
        e, s = self.e, self.s
        t, pn, BEAT, BAR = e.t, e.pn, e.beat, e.bar
        for b in range(j0, j0 + jn):
            k = b - j0
            x = k / max(1, jn - 1)
            ch = e.voiced(b, 57, 76)
            v = int(50 + 26 * x)
            s["keys"].note(PIANO, e.root(b, 2), t(b), BAR * 0.95, v + 8)
            for j, p in enumerate([ch[0], ch[1], ch[2], ch[-1], ch[2], ch[1], ch[2], ch[-1]]):
                s["keys"].note(PIANO, p, t(b, j * 0.5), BEAT * 0.9, v)
            for p in e.voiced(b, 50, 76):
                s["strings"].note(STRINGS, p, t(b), BAR + 0.05, int(56 + 40 * x), human=False)
            s["strings"].note(CONTRA, e.root(b, 1), t(b), BAR, int(60 + 30 * x), human=False)
            pc = e.voiced(b, 50, 69)
            for j in range(8):
                s["pizz"].note(PIZZ, [e.root(b, 2), pc[-1], pc[1], pc[-1]][j % 4], t(b, j * 0.5), BEAT * 0.4, 66)
            if k >= jn // 2:
                for beat in range(4):
                    s["perc"].note(TIMP, e.root(b, 2), t(b, beat), 0.4, int(50 + 40 * x) + beat * 3)
            else:
                for j in range(8):
                    s["perc"].note(0, SHAKER, t(b, j * 0.5), 0.1, 48 if j % 2 else 58, drum=True)
                s["perc"].note(0, KICK, t(b), 0.3, 66, drum=True)
            for beat, name, d in self.fits(b, self.theme_line(k)):
                s["winds"].note(HORN, pn(name) - 12, t(b, beat), BEAT * d * 0.95, int(56 + 30 * x))
        for i in range(80):
            xx = i / 79
            s["strings"].cc(STRINGS, 11, 70 + 57 * xx, t(j0) + xx * jn * BAR)
        lb = j0 + jn - 1
        for k, d in enumerate([TOM_H, TOM_H, TOM_M, TOM_M, TOM_L, TOM_L, TOM_L, TOM_L]):
            s["perc"].note(0, d, t(lb, 2 + k * 0.25), 0.2, 80 + k * 4, drum=True)
        for k, name in enumerate(["A4", "C#5", "E5", "A5", "C#6", "E6", "A6", "C#7"]):
            s["bells"].note(HARP, pn(name), t(lb, 2 + k * 0.25), BEAT, 70)

    def climax(self, w0, n):
        e, s = self.e, self.s
        t, pn, BEAT, BAR = e.t, e.pn, e.beat, e.bar
        s["strings"].cc(STRINGS, 11, 120, t(w0))
        for b in range(w0, w0 + n):
            k = b - w0
            s["keys"].note(PIANO, e.root(b, 1), t(b), BAR, 86)
            s["keys"].note(PIANO, e.root(b, 2), t(b), BAR, 80)
            for beat in (0, 2, 3.5):
                for p in e.voiced(b, 64, 81):
                    s["keys"].note(PIANO, p, t(b, beat), BEAT * (1.8 if beat < 3 else 0.45), 66)
            for beat, name, d in self.theme_line(k):
                s["strings"].note(STRINGS, pn(name), t(b, beat), BEAT * d * 0.98, 104, key="vln1")
                s["strings"].note(STRINGS, pn(name) - 12, t(b, beat), BEAT * d * 0.98, 90, key="vln2")
                s["winds"].note(FLUTE, pn(name) + 12, t(b, beat), BEAT * d * 0.95, 70)
            for j in range(8):
                s["strings"].note(CELLO, e.root(b, 2) if j % 2 == 0 else e.root(b, 2) + 7,
                                  t(b, j * 0.5), BEAT * 0.45, 92 if j % 2 == 0 else 78)
            s["strings"].note(CONTRA, e.root(b, 1), t(b), BAR, 96, human=False)
            for p in e.voiced(b, 55, 74):
                s["strings"].note(SLOWSTR, p, t(b), BAR + 0.05, 76, human=False)
            for p in e.voiced(b, 53, 67):
                s["winds"].note(HORN, p, t(b), BAR * 0.98, 82)
            for p in e.voiced(b, 60, 76):
                s["air"].note(CHOIR, p, t(b), BAR, 58, human=False)
            if k % 2 == 0:
                for j, p in enumerate(e.voiced(b, 81, 98)):
                    s["bells"].note(GLOCK, p, t(b, j * 0.25), BEAT, 54)
            if k % 4 == 0:
                s["perc"].note(0, CRASH, t(b), 3, 100, drum=True)
                s["perc"].note(TIMP, e.root(b, 2), t(b), BAR, 110)
            s["perc"].note(0, KICK, t(b), 0.3, 104, drum=True)
            s["perc"].note(0, KICK, t(b, 1.5), 0.3, 84, drum=True)
            s["perc"].note(0, KICK, t(b, 2.5), 0.3, 92, drum=True)
            s["perc"].note(0, SNARE, t(b, 1), 0.3, 84, drum=True)
            s["perc"].note(0, SNARE, t(b, 3), 0.3, 90, drum=True)
            for j in range(8):
                s["perc"].note(0, RIDE, t(b, j * 0.5), 0.3, 58 if j % 2 else 70, drum=True)
        lw = w0 + n - 1
        for k, d in enumerate([TOM_H, TOM_M, TOM_M, TOM_L, TOM_L, TOM_L]):
            s["perc"].note(0, d, t(lw, 2.5 + k * 0.25), 0.2, 84 + k * 5, drum=True)

    def breakdown(self, hb, n):
        e, s = self.e, self.s
        t, pn, BEAT, BAR = e.t, e.pn, e.beat, e.bar
        for i, b in enumerate(range(hb, hb + n)):
            for j in range(8):
                s["keys"].note(PIANO, e.voiced(b, 69, 81)[-1], t(b, j * 0.5), BEAT * 0.45, 46 if j % 2 == 0 else 34)
            for beat, name in INTRO[(i + 1) % 4]:
                s["bells"].note(MUSICBOX, pn(name), t(b, beat), BEAT * 1.5, 62)
            for p in e.voiced(b, 62, 81):
                s["strings"].note(SLOWSTR, p, t(b), BAR + 0.05, 44, human=False)
            for p in e.voiced(b, 50, 66):
                s["air"].note(PAD, p, t(b), BAR, 70, human=False)
            s["perc"].note(0, KICK, t(b), 0.3, 64, drum=True)
            s["perc"].note(0, KICK, t(b, 0.6), 0.3, 50, drum=True)
        last = hb + n - 1
        for k in range(12):
            s["perc"].note(TIMP, e.root(last, 2), t(last, 2 + k * 0.166), 0.15, 30 + k * 3)

    def finale(self, f0, fn):
        e, s = self.e, self.s
        t, pn, BEAT, BAR = e.t, e.pn, e.beat, e.bar
        card = max(f0, f0 + fn - 3)  # the end card's downbeat: home
        for b in range(f0, card):
            k = b - f0
            for j, p in enumerate(e.voiced(b, 50, 74)):
                s["keys"].note(PIANO, p, t(b, j * 0.25), BAR - j * 0.25 * BEAT, 50)
            for p in e.voiced(b, 50, 74):
                s["strings"].note(SLOWSTR, p, t(b), BAR + 0.05, 56, human=False)
            s["strings"].note(CONTRA, e.root(b, 1), t(b), BAR, 58, human=False)
            for j in range(4):
                s["pizz"].note(PIZZ, e.voiced(b, 50, 69)[j % 3], t(b, j), BEAT * 0.4, 50)
            if k < 4:
                for beat, name in INTRO[k % 4]:
                    s["bells"].note(CELESTA, pn(name), t(b, beat), BEAT * 1.6, 58)
        for k, p in enumerate([e.root(card, 1), e.root(card, 2)] + e.voiced(card, 57, 81)):
            s["keys"].note(PIANO, p, t(card, k * 0.12), BAR * 5, 62 - k * 2)
        for p in e.voiced(card, 50, 81):
            s["strings"].note(SLOWSTR, p, t(card), BAR * 5, 60, human=False)
        s["strings"].note(CONTRA, e.root(card, 1), t(card), BAR * 5, 64, human=False)
        for p in e.voiced(card, 50, 66):
            s["winds"].note(HORN, p, t(card), BAR * 3, 58)
        for p in e.voiced(card, 62, 79):
            s["air"].note(CHOIR, p, t(card), BAR * 4, 50, human=False)
        s["bells"].note(CELESTA, pn("A6"), t(card), BAR, 50)
        s["bells"].note(CELESTA, pn("D7"), t(card, 1), BAR * 2, 46)
        s["bells"].note(GLOCK, pn("D7"), t(card, 2), BAR * 2, 40)
        s["perc"].note(TIMP, e.root(card, 2), t(card), BAR * 2, 70)
        s["perc"].note(0, SPLASH, t(card), 4, 50, drum=True)
        if card > 1:
            for k in range(12):
                s["perc"].note(TIMP, e.root(card, 2), t(card - 1, 2 + k * 0.166), 0.15, 30 + k * 3)


def build(sections: list[dict], eng: Engine) -> dict:
    eng.chords = CHORDS
    eng.prog = progression(sections)
    w = _Writer(eng)
    for s in sections:
        getattr(w, role_of(s))(s["startBar"], s["bars"])
    return {name: st.pm for name, st in w.s.items()}
