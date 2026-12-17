"""Build the animated profile card (assets/profile.svg) and README.md from profile.toml and data/github.json."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import statistics
import tomllib
import xml.etree.ElementTree as ET
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image

W, PAD, GAP = 960, 32, 44
INNER = W - 2 * PAD
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
BG, TILE, BORDER, TEXT, SOFT, MUTED, DIM = "#08080a", "#0e0e11", "#222227", "#f4f4f5", "#c4c4cc", "#85858f", "#17171a"
RED = ("#5c1118", "#8a1420", "#d01f2c", "#ff3b47")  # contribution levels 1-4
RAMP = ("#2a0a0e", "#4a0f14", "#7a1219", "#a8161f", "#d01f2c", "#ff3b47", "#ff8a92", "#ffe1e3")  # portrait tones
LANG_FILLS = (RED[3], RED[2], RED[1], TEXT, MUTED)
CHAR_W = 0.6  # monospace advance as a fraction of font size
AV_CELLS, AV_PITCH, BAND_ROWS = 46, 6, 3  # portrait grid: 46x46 cells on a 6px pitch, glitch slices of 3 rows
BG_TOLERANCE = 30  # RGB distance from the corner colour that still counts as background
MAX_BLOCKS = 9  # tallest stat bar, in stacked blocks

# 5x7 pixel font: one 5-bit row mask per line, top to bottom.
FONT: dict[str, tuple[int, ...]] = {
    "A": (14, 17, 17, 31, 17, 17, 17),
    "B": (30, 17, 17, 30, 17, 17, 30),
    "C": (14, 17, 16, 16, 16, 17, 14),
    "D": (30, 17, 17, 17, 17, 17, 30),
    "E": (31, 16, 16, 30, 16, 16, 31),
    "F": (31, 16, 16, 30, 16, 16, 16),
    "G": (14, 17, 16, 23, 17, 17, 15),
    "H": (17, 17, 17, 31, 17, 17, 17),
    "I": (14, 4, 4, 4, 4, 4, 14),
    "J": (7, 2, 2, 2, 2, 18, 12),
    "K": (17, 18, 20, 24, 20, 18, 17),
    "L": (16, 16, 16, 16, 16, 16, 31),
    "M": (17, 27, 21, 21, 17, 17, 17),
    "N": (17, 17, 25, 21, 19, 17, 17),
    "O": (14, 17, 17, 17, 17, 17, 14),
    "P": (30, 17, 17, 30, 16, 16, 16),
    "Q": (14, 17, 17, 17, 21, 18, 13),
    "R": (30, 17, 17, 30, 20, 18, 17),
    "S": (15, 16, 16, 14, 1, 1, 30),
    "T": (31, 4, 4, 4, 4, 4, 4),
    "U": (17, 17, 17, 17, 17, 17, 14),
    "V": (17, 17, 17, 17, 17, 10, 4),
    "W": (17, 17, 17, 21, 21, 21, 10),
    "X": (17, 17, 10, 4, 10, 17, 17),
    "Y": (17, 17, 10, 4, 4, 4, 4),
    "Z": (31, 1, 2, 4, 8, 16, 31),
    "0": (14, 17, 19, 21, 25, 17, 14),
    "1": (4, 12, 4, 4, 4, 4, 14),
    "2": (14, 17, 1, 2, 4, 8, 31),
    "3": (31, 2, 4, 2, 1, 17, 14),
    "4": (2, 6, 10, 18, 31, 2, 2),
    "5": (31, 16, 30, 1, 1, 17, 14),
    "6": (6, 8, 16, 30, 17, 17, 14),
    "7": (31, 1, 2, 4, 8, 8, 8),
    "8": (14, 17, 17, 14, 17, 17, 14),
    "9": (14, 17, 17, 15, 1, 2, 12),
    "a": (0, 0, 14, 1, 15, 17, 15),
    "b": (16, 16, 22, 25, 17, 17, 30),
    "c": (0, 0, 14, 16, 16, 17, 14),
    "d": (1, 1, 13, 19, 17, 17, 15),
    "e": (0, 0, 14, 17, 31, 16, 14),
    "f": (6, 9, 8, 28, 8, 8, 8),
    "g": (0, 15, 17, 17, 15, 1, 14),
    "h": (16, 16, 22, 25, 17, 17, 17),
    "i": (4, 0, 12, 4, 4, 4, 14),
    "j": (2, 0, 6, 2, 2, 18, 12),
    "k": (16, 16, 18, 20, 24, 20, 18),
    "l": (12, 4, 4, 4, 4, 4, 14),
    "m": (0, 0, 26, 21, 21, 17, 17),
    "n": (0, 0, 22, 25, 17, 17, 17),
    "o": (0, 0, 14, 17, 17, 17, 14),
    "p": (0, 0, 30, 17, 30, 16, 16),
    "q": (0, 0, 13, 19, 15, 1, 1),
    "r": (0, 0, 22, 25, 16, 16, 16),
    "s": (0, 0, 14, 16, 14, 1, 30),
    "t": (8, 8, 28, 8, 8, 9, 6),
    "u": (0, 0, 17, 17, 17, 19, 13),
    "v": (0, 0, 17, 17, 17, 10, 4),
    "w": (0, 0, 17, 17, 21, 21, 10),
    "x": (0, 0, 17, 10, 4, 10, 17),
    "y": (0, 0, 17, 17, 15, 1, 14),
    "z": (0, 0, 31, 2, 4, 8, 31),
    " ": (0,) * 7,
    "-": (0, 0, 0, 31, 0, 0, 0),
}


CYCLE, HOLD = 40, 34  # seconds: the whole card builds once, holds, clears, and the loop restarts


@dataclass(frozen=True)
class Clock:
    """A card's slot in the shared loop: its elements appear from `start` seconds in and stay for HOLD."""

    start: float

    def on(self, kind: str, t: float) -> str:
        """Attributes that animate an element in at `start + t`: in (fade), up (rise), gl (glitch) or ty (typing)."""
        return f'class="{kind}" style="animation-delay:{self.start + t:.2f}s"'


# Cards build top to bottom. Keep (latest element delay + HOLD) < CYCLE so the card is briefly empty between loops.
PORTRAIT = NAME = Clock(0.0)
ABOUT = Clock(0.6)
STACK = Clock(1.0)
STATS = Clock(1.4)
STREAK = Clock(1.8)
PROJECTS = Clock(2.2)
FOOTER = Clock(3.0)

_OFF = 100 * HOLD / CYCLE
_LOOP_CSS = f""".in,.up,.ty,.gl{{animation:{CYCLE}s linear infinite both}}
.in{{animation-name:in}}.up{{animation-name:up}}.gl{{animation-name:gl}}
@keyframes gl{{0%{{opacity:0;animation-timing-function:step-end}}
.25%{{opacity:.9;transform:translateX(-5px);animation-timing-function:step-end}}
.45%{{opacity:0;animation-timing-function:step-end}}
.7%{{opacity:.6;transform:translateX(4px);animation-timing-function:step-end}}
.9%{{opacity:0;animation-timing-function:step-end}}
1.15%,{_OFF}%{{opacity:1;transform:none}}{_OFF + 0.5}%,100%{{opacity:0;transform:none}}}}
.sw{{opacity:0;animation:sweep 6s linear infinite}}@keyframes sweep{{0%,14%,100%{{opacity:0}}5%{{opacity:1}}}}
.ty{{animation-name:ty;transform-box:fill-box;transform-origin:right}}
@keyframes in{{0%{{opacity:0}}1%,{_OFF}%{{opacity:1}}{_OFF + 0.5}%,100%{{opacity:0}}}}
@keyframes up{{0%{{opacity:0;transform:translateY(8px)}}1.2%,{_OFF}%{{opacity:1;transform:none}}
{_OFF + 0.5}%,100%{{opacity:0;transform:none}}}}
@keyframes ty{{0%{{transform:scaleX(1);animation-timing-function:steps(24)}}1.5%{{transform:scaleX(0)}}
{_OFF}%{{transform:scaleX(0);animation-timing-function:step-end}}{_OFF + 0.01}%,100%{{transform:scaleX(1)}}}}
"""
_GLITCH_CSS = f""".fl0{{animation:flick 2.3s steps(1) infinite}}.fl1{{animation:flick 3.1s steps(1) infinite}}
.fl2{{animation:flick 1.7s steps(1) infinite}}.fl3{{animation:flick 4.3s steps(1) infinite}}
@keyframes flick{{0%,100%{{opacity:1}}30%{{opacity:0}}50%{{opacity:.9}}65%{{opacity:0}}85%{{opacity:.6}}}}
.tn0{{animation:tna 1.9s steps(1) infinite}}.tn1{{animation:tnb 2.6s steps(1) infinite}}
.tn2{{animation:tnc 1.6s steps(1) infinite}}.tn3{{animation:tna 3.1s steps(1) infinite reverse}}
.tn4{{animation:tnb 1.7s steps(1) infinite reverse}}.tn5{{animation:tnc 2.3s steps(1) infinite reverse}}
@keyframes tna{{0%{{fill:{RAMP[5]}}}15%{{fill:{RAMP[1]}}}30%{{fill:{RAMP[7]}}}50%{{fill:{RAMP[3]}}}
65%{{fill:{RAMP[6]}}}85%{{fill:{RAMP[2]}}}}}
@keyframes tnb{{0%{{fill:{RAMP[2]}}}20%{{fill:{RAMP[6]}}}35%{{fill:{RAMP[4]}}}55%{{fill:{RAMP[7]}}}
70%{{fill:{RAMP[1]}}}90%{{fill:{RAMP[5]}}}}}
@keyframes tnc{{0%{{fill:{RAMP[7]}}}25%{{fill:{RAMP[3]}}}45%{{fill:{RAMP[5]}}}60%{{fill:{RAMP[0]}}}
80%{{fill:{RAMP[6]}}}}}
.sl0{{animation:slide 2.1s steps(1) infinite}}.sl1{{animation:slide 3.4s steps(1) infinite reverse}}
@keyframes slide{{0%,100%{{transform:none;opacity:1}}25%{{transform:translateX(10px)}}50%{{opacity:0}}
75%{{transform:translateX(-8px);opacity:1}}}}
.tr0{{animation:tear 2.9s steps(1) infinite}}.tr1{{animation:tear 4.3s steps(1) infinite reverse}}
@keyframes tear{{0%{{transform:none;opacity:.9}}15%{{transform:translate(-12px,42px)}}30%{{opacity:0}}
45%{{transform:translate(8px,84px);opacity:.8}}60%{{transform:translate(0,18px)}}75%{{opacity:0}}
90%{{transform:translate(-6px,108px);opacity:.9}}}}
@keyframes jit{{0%,89%,100%{{transform:none}}90%{{transform:translateX(-8px)}}
93%{{transform:translateX(6px)}}96%{{transform:translateX(-3px)}}}}
.g0{{animation:jit 3.3s steps(1) infinite 2s}}.g1{{animation:jit 4.1s steps(1) infinite 2.6s}}
.g2{{animation:jit 2.9s steps(1) infinite 3.1s}}.g3{{animation:jit 5.2s steps(1) infinite 2.2s}}
.g4{{animation:jit 3.7s steps(1) infinite 3.6s}}.g5{{animation:jit 2.6s steps(1) infinite 2.4s}}
@media(prefers-reduced-motion:reduce){{[class^=tn],[class^=fl],[class^=sl],[class^=tr],[class^=g],.sw,[class^=sa],[class^=sn]{{animation:none}}}}"""
HEAT_S, FLARE_S = 0.7, 1.1  # seconds a name square takes to warm up; a background square's brief flare


def _pct(seconds: float) -> str:
    return f"{100 * seconds / CYCLE:.3f}%"


# Name squares warm through every contribution level to their own; background squares flare and cool back down.
# Both turn dark and vanish when the loop clears.
_START = f"0%{{fill:{DIM};opacity:0}}{_pct(0.15)}{{opacity:1}}"  # pop in as a dark square


def _end(fill: str) -> str:
    """Keyframes that hold `fill` until the loop clears, then go dark and vanish."""
    return f"{_OFF}%{{fill:{fill};opacity:1}}{_OFF + 0.5}%,100%{{fill:{DIM};opacity:0}}"


_HEAT_CSS = "".join(
    f".ht{lvl}{{animation:ht{lvl} {CYCLE}s linear infinite both}}@keyframes ht{lvl}{{{_START}"
    + "".join(f"{_pct(HEAT_S * (k + 1) / 4)}{{fill:{RED[k]}}}" for k in range(lvl))
    + f"{_pct(HEAT_S)}{{fill:{RED[lvl]}}}{_end(RED[lvl])}}}\n"
    for lvl in (2, 3)
) + (
    f".fx{{animation:fx {CYCLE}s linear infinite both}}@keyframes fx{{{_START}"
    f"{_pct(FLARE_S * 0.35)}{{fill:{RED[0]}}}{_pct(FLARE_S * 0.6)}{{fill:{RED[1]}}}"
    f"{_pct(FLARE_S * 0.8)}{{fill:{RED[0]}}}{_pct(FLARE_S)}{{fill:{DIM}}}{_end(DIM)}}}\n"
)
SWAP_AT = (7.0, 14.5, 21.0, 28.5)  # seconds into the loop when the name heat-glitches to the alias; inside the hold
SWAP_HOLD, SWAP_SPREAD, SWAP_STEP = 0.2, 0.08, 0.025  # alias hold start-to-cool; per-square stagger; heat step length
SWAP_GROUPS = 6  # squares are split into this many timing groups, staggered across SWAP_SPREAD


def _swap_css() -> str:
    """Step keyframes for the heat glitch. Alias squares (sa*) warm up through the contribution levels, hold, and cool
    away; name squares (sn*) dim out as the alias arrives and back as it leaves. Group k warms k-th, cools last."""
    out = []
    for k in range(SWAP_GROUPS):
        warm = [0.0, 1.0, 2.0]
        alias, name = [f"0%{{fill:{DIM};opacity:0}}"], ["0%{opacity:1}"]
        for start in SWAP_AT:
            t_in = start + SWAP_SPREAD * k / SWAP_GROUPS
            t_out = start + SWAP_HOLD + SWAP_SPREAD * (SWAP_GROUPS - 1 - k) / SWAP_GROUPS
            for step, fill, dim_to in zip(warm, (RED[0], RED[1], RED[3]), (0.6, 0.3, 0.0), strict=True):
                alias.append(f"{_pct(t_in + step * SWAP_STEP)}{{fill:{fill};opacity:1}}")
                name.append(f"{_pct(t_in + step * SWAP_STEP)}{{opacity:{dim_to}}}")
            for step, fill, back_to in zip(warm, (RED[1], RED[0], DIM), (0.3, 0.6, 1.0), strict=True):
                alias.append(f"{_pct(t_out + step * SWAP_STEP)}{{fill:{fill};opacity:{0 if fill == DIM else 1}}}")
                name.append(f"{_pct(t_out + step * SWAP_STEP)}{{opacity:{back_to}}}")
        timing = f"{CYCLE}s step-end infinite"
        out.append(
            f".sa{k}{{opacity:0;animation:sa{k} {timing}}}.sn{k}{{animation:sn{k} {timing}}}"
            f"@keyframes sa{k}{{{''.join(alias)}}}@keyframes sn{k}{{{''.join(name)}}}\n"
        )
    return "".join(out)


CSS = f"text{{font-family:{MONO};white-space:pre}}\n" + _LOOP_CSS + _HEAT_CSS + _swap_css() + _GLITCH_CSS


class ConfigError(ValueError):
    """profile.toml or data/github.json does not match the expected schema."""


@dataclass(frozen=True)
class Hero:
    name: str
    alias: str | None  # glitches in for a split second a few times per loop; same length as name
    tagline: str
    location: str
    avatar: Path
    mosaic: tuple[float, float, float, float]


@dataclass(frozen=True)
class Icon:
    view_box: str
    markup: str  # the icon's inner SVG, already checked by _icon


@dataclass(frozen=True)
class Tech:
    name: str
    icon: Icon


@dataclass(frozen=True)
class Project:
    name: str
    desc: str
    tags: tuple[str, ...]
    repo: str


@dataclass(frozen=True)
class Link:
    label: str
    url: str
    icon: Icon


@dataclass(frozen=True)
class Profile:
    hero: Hero
    about: tuple[str, ...]
    stack: tuple[Tech, ...]
    projects: tuple[Project, ...]
    contact: tuple[Link, ...]


@dataclass(frozen=True)
class Stats:
    start: date  # day of counts[0]
    counts: tuple[int, ...]  # contributions per day, oldest first
    commits: int
    prs: int
    issues: int
    stars: int
    repos: int
    languages: tuple[tuple[str, int], ...]  # (name, bytes), largest first


@dataclass(frozen=True)
class Run:
    days: int
    end: date


# ---------- input parsing (the only place untrusted input is checked) ----------


def _table(raw: object, keys: set[str], where: str, optional: frozenset[str] = frozenset()) -> dict[str, object]:
    if not isinstance(raw, dict):
        raise ConfigError(f"{where}: expected a table")
    unknown, missing = raw.keys() - keys - optional, keys - raw.keys()
    if unknown or missing:
        raise ConfigError(f"{where}: unknown keys {sorted(unknown)}, missing keys {sorted(missing)}")
    return raw


def _text(value: object, where: str, max_len: int) -> str:
    if not isinstance(value, str) or not 0 < len(value) <= max_len:
        raise ConfigError(f"{where}: expected text of 1-{max_len} characters")
    return value


def _array(value: object, where: str, max_items: int) -> list[object]:
    if not isinstance(value, list) or not 0 < len(value) <= max_items:
        raise ConfigError(f"{where}: expected a list of 1-{max_items} items")
    return value


def _texts(value: object, where: str, max_len: int, max_items: int) -> tuple[str, ...]:
    return tuple(_text(v, f"{where}[{i}]", max_len) for i, v in enumerate(_array(value, where, max_items)))


def _count(value: object, where: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 10**12:
        raise ConfigError(f"{where}: expected a non-negative integer")
    return value


def _pixel_text(value: object, where: str) -> str:
    text = _text(value, where, 13)
    if bad := set(text) - FONT.keys():
        raise ConfigError(f"{where}: unsupported characters {sorted(bad)} (use A-Z, a-z, 0-9, space, dash)")
    return text


def _hero_config(raw: object, base: Path) -> Hero:
    t = _table(raw, {"name", "tagline", "location", "avatar", "mosaic"}, "hero", optional=frozenset({"alias"}))
    name = _pixel_text(t["name"], "hero.name")
    alias = _pixel_text(t["alias"], "hero.alias") if "alias" in t else None
    if alias is not None and len(alias) != len(name):
        raise ConfigError(f"hero.alias: must be {len(name)} characters, the same length as hero.name")
    box = _array(t["mosaic"], "hero.mosaic", 4)
    nums = [float(v) for v in box if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1]
    if len(box) != 4 or len(nums) != 4:
        raise ConfigError("hero.mosaic: expected [left, top, right, bottom] fractions between 0 and 1")
    x0, y0, x1, y1 = nums
    if x0 >= x1 or y0 >= y1:
        raise ConfigError("hero.mosaic: left/top must be smaller than right/bottom")
    avatar = base / _text(t["avatar"], "hero.avatar", 200)
    if not avatar.is_file():
        raise ConfigError(f"hero.avatar: {avatar} does not exist")
    return Hero(
        name,
        alias,
        _text(t["tagline"], "hero.tagline", 56),
        _text(t["location"], "hero.location", 70),
        avatar,
        (x0, y0, x1, y1),
    )


def _icon(t: dict[str, object], base: Path, where: str) -> Icon:
    """Load the vendored icon a table names, refusing anything that could run code or fetch resources."""
    name = _text(t["icon"], f"{where}.icon", 40)
    if not re.fullmatch(r"[a-z0-9-]+", name):
        raise ConfigError(f'{where}.icon: expected the name of a file in src/icons, e.g. "python"')
    tint = _text(t["tint"], f"{where}.tint", 7) if "tint" in t else None
    if tint is not None and not re.fullmatch(r"#[0-9a-fA-F]{6}", tint):
        raise ConfigError(f"{where}.tint: expected a #rrggbb colour")
    path = base / "src" / "icons" / f"{name}.svg"
    if not path.is_file():
        raise ConfigError(f"{where}.icon: {path} does not exist")
    source = path.read_text(encoding="utf-8")
    root = ET.fromstring(source)
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        attrs = {k.rsplit("}", 1)[-1]: v for k, v in el.attrib.items()}
        if tag in {"script", "foreignObject", "image"} or any(k.startswith("on") for k in attrs):
            raise ConfigError(f"{where}.icon: {path.name} contains <{tag}> or an event handler")
        if any(k == "href" and not v.startswith("#") for k, v in attrs.items()):
            raise ConfigError(f"{where}.icon: {path.name} links to an external resource")
    match = re.fullmatch(r"\s*(?:<\?xml[^>]*\?>\s*)?<svg\b[^>]*>(.*)</svg>\s*", source, re.S)
    view_box = root.get("viewBox")
    if match is None or view_box is None:
        raise ConfigError(f"{where}.icon: {path.name} is not a single <svg> element with a viewBox")
    inner = match.group(1)
    if tint is not None:
        inner = f'<g fill="{tint}">{re.sub(r"""\sfill=("[^"]*"|'[^']*')""", "", inner)}</g>'
    return Icon(view_box, inner)


def _tech(raw: object, base: Path, where: str) -> Tech:
    t = _table(raw, {"name", "icon"}, where, optional=frozenset({"tint"}))
    return Tech(_text(t["name"], f"{where}.name", 10), _icon(t, base, where))


def _project(raw: object, where: str) -> Project:
    t = _table(raw, {"name", "desc", "tags", "repo"}, where)
    repo = _text(t["repo"], f"{where}.repo", 200)
    if not repo.startswith("https://github.com/"):
        raise ConfigError(f"{where}.repo: must be a https://github.com/ URL")
    return Project(
        _text(t["name"], f"{where}.name", 28),
        _text(t["desc"], f"{where}.desc", 54),
        _texts(t["tags"], f"{where}.tags", 14, 3),
        repo,
    )


def _link(raw: object, base: Path, where: str) -> Link:
    t = _table(raw, {"label", "url", "icon"}, where, optional=frozenset({"tint"}))
    url = _text(t["url"], f"{where}.url", 300)
    if not url.startswith(("https://", "mailto:")):
        raise ConfigError(f"{where}.url: must start with https:// or mailto:")
    return Link(_text(t["label"], f"{where}.label", 24), url, _icon(t, base, where))


def load_profile(path: Path) -> Profile:
    base = path.parent
    with path.open("rb") as fh:
        raw = _table(tomllib.load(fh), {"hero", "about", "stack", "projects", "contact"}, "profile")
    about = _table(raw["about"], {"lines"}, "about")
    return Profile(
        hero=_hero_config(raw["hero"], base),
        about=_texts(about["lines"], "about.lines", 80, 8),
        stack=tuple(_tech(v, base, f"stack[{i}]") for i, v in enumerate(_array(raw["stack"], "stack", 16))),
        projects=tuple(_project(v, f"projects[{i}]") for i, v in enumerate(_array(raw["projects"], "projects", 6))),
        contact=tuple(_link(v, base, f"contact[{i}]") for i, v in enumerate(_array(raw["contact"], "contact", 5))),
    )


def load_stats(path: Path) -> Stats:
    keys = {"calendar_start", "counts", "commits", "prs", "issues", "stars", "repos", "languages"}
    with path.open("rb") as fh:
        raw = _table(json.load(fh), keys, "stats")
    try:
        start = date.fromisoformat(_text(raw["calendar_start"], "stats.calendar_start", 10))
    except ValueError as exc:
        raise ConfigError("stats.calendar_start: expected a YYYY-MM-DD date") from exc
    langs = raw["languages"]
    if not isinstance(langs, dict) or not 0 < len(langs) <= 200:
        raise ConfigError("stats.languages: expected 1-200 languages mapped to byte counts")
    sizes = [(_text(k, "stats.languages key", 40), _count(v, f"stats.languages.{k}")) for k, v in langs.items()]
    if sum(size for _, size in sizes) == 0:
        raise ConfigError("stats.languages: byte counts are all zero")
    return Stats(
        start=start,
        counts=tuple(_count(v, f"stats.counts[{i}]") for i, v in enumerate(_array(raw["counts"], "stats.counts", 380))),
        commits=_count(raw["commits"], "stats.commits"),
        prs=_count(raw["prs"], "stats.prs"),
        issues=_count(raw["issues"], "stats.issues"),
        stars=_count(raw["stars"], "stats.stars"),
        repos=_count(raw["repos"], "stats.repos"),
        languages=tuple(sorted(sizes, key=lambda kv: -kv[1])),
    )


# ---------- shared SVG pieces ----------


def _width(text: str, size: float) -> float:
    return len(text) * size * CHAR_W


def _label(x: float, y: float, text: str, size: int, fill: str, *, bold: bool = False, anchor: str = "start") -> str:
    weight = ' font-weight="700"' if bold else ""
    fit = (
        f' textLength="{_width(text, size):.1f}" lengthAdjust="spacingAndGlyphs"'
        if anchor == "start"
        else f' text-anchor="{anchor}"'
    )
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}"{weight}{fit}>{escape(text)}</text>'


def _typed(x: float, y: float, size: int, clock: Clock, t: float, *segments: tuple[str, str, bool]) -> str:
    """Consecutive (text, fill, bold) runs on one line that type themselves in at time `t` on `clock`."""
    out, cx = [], x
    for text, fill, bold in segments:
        if text:
            out.append(_label(cx, y, text, size, fill, bold=bold))
            cx += _width(text, size)
    cover = (
        f'<rect {clock.on("ty", t)} x="{x - 1:.1f}" y="{y - size:.1f}" width="{cx - x + 3:.1f}" '
        f'height="{size * 1.4:.1f}" fill="{BG}"/>'
    )
    return "".join(out) + cover


def _sq(x: float, y: float, size: float, fill: str, on: str = "") -> str:
    """A contribution-style square; `on` (from Clock.on) makes it light up on a card's loop."""
    return f'<rect {on} x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" rx="{size / 6:.1f}" fill="{fill}"/>'


def _heading(y: int, name: str, command: str, clock: Clock, x: float = PAD) -> str:
    return (
        f"<g {clock.on('in', 0.0)}>"
        + _sq(x, y + 2, 10, RED[3])
        + _label(x + 20, y + 12, name, 15, TEXT, bold=True)
        + _label(x + 34 + _width(name, 15), y + 12, command, 12, MUTED)
        + "</g>"
    )


def _tile(x: float, y: float, w: float, h: float, on: str, inner: str) -> str:
    return (
        f'<g {on}><rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" rx="8" '
        f'fill="{TILE}" stroke="{BORDER}"/>{inner}</g>'
    )


def _icon_at(icon: Icon, x: float, y: float, size: int) -> str:
    return (
        f'<svg x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" '
        f'viewBox="{escape(icon.view_box)}">{icon.markup}</svg>'
    )


# ---------- header: glitched pixel portrait + name in squares ----------


def _avatar_cells(path: Path) -> tuple[bytes, list[bool]]:
    """Downsample to AV_CELLS² luminance values plus a mask of background cells (flood-filled from the edges)."""
    with Image.open(path) as img:
        side = min(img.size)
        left, top = (img.width - side) // 2, (img.height - side) // 2
        rgb = (
            img.convert("RGB")
            .crop((left, top, left + side, top + side))
            .resize((AV_CELLS, AV_CELLS), Image.Resampling.BOX)
        )
    colours = list(zip(*[iter(rgb.tobytes())] * 3, strict=True))
    corner = colours[0]
    is_bg = [False] * len(colours)
    edge = [
        i
        for i in range(len(colours))
        if i < AV_CELLS or i >= len(colours) - AV_CELLS or i % AV_CELLS in (0, AV_CELLS - 1)
    ]
    queue: deque[int] = deque(edge)
    budget = 5 * len(colours)  # each cell is enqueued at most once per neighbour, plus the edge seeds
    while queue:
        budget -= 1
        if budget < 0:
            raise RuntimeError("background flood fill exceeded its bound")
        i = queue.popleft()
        if is_bg[i] or sum((a - b) ** 2 for a, b in zip(colours[i], corner, strict=True)) > BG_TOLERANCE**2:
            continue
        is_bg[i] = True
        r, c = divmod(i, AV_CELLS)
        queue.extend(
            r2 * AV_CELLS + c2
            for r2, c2 in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1))
            if 0 <= r2 < AV_CELLS and 0 <= c2 < AV_CELLS and not is_bg[r2 * AV_CELLS + c2]
        )
    return rgb.convert("L").tobytes(), is_bg


def _glitch(rng: random.Random, kinds: str, x: int, y: int, w: int, h: int, tones: Sequence[str] = RAMP[2:]) -> str:
    """One scrambler rectangle (grid cells in, pixels out) running a random animation from `kinds` (st = static)."""
    kind = rng.choice(kinds.split())
    anim = (
        f'class="{kind}{rng.randrange({"tn": 6, "fl": 4, "sl": 2, "tr": 2}[kind])}" '
        f'style="animation-delay:-{rng.random() * 4:.1f}s" '
        if kind != "st"
        else ""
    )
    return (
        f'<rect {anim}x="{x * AV_PITCH}" y="{y * AV_PITCH}" '
        f'width="{w * AV_PITCH - 1}" height="{h * AV_PITCH - 1}" fill="{rng.choice(tones)}"/>'
    )


def _tone(value: int) -> int:
    """Index into RAMP for a cell's luminance."""
    return min(len(RAMP) - 1, value * len(RAMP) // 224)


def _mosaic(lum: bytes, is_bg: list[bool], hero: Hero, rng: random.Random) -> str:
    """Face scrambler: 2x2 blocks toned from the (already pixelated) face, some flickering or cycling, plus a sparse
    fringe over the hair and ears, blinking chunks, spikes, tear bars and stray streaks."""
    x0, y0, x1, y1 = (round(f * AV_CELLS) for f in hero.mosaic)

    def block(r: int, c: int, kinds: str) -> str | None:
        cells = [min(r + dr, AV_CELLS - 1) * AV_CELLS + min(c + dc, AV_CELLS - 1) for dr in (0, 1) for dc in (0, 1)]
        face = [lum[i] for i in cells if not is_bg[i]]
        if not face:
            return None
        level = max(1, min(len(RAMP) - 1, _tone(sum(face) // len(face)) + rng.choice((-1, 0, 0, 1, 2))))
        return _glitch(rng, kinds, c, r, 2, 2, (RAMP[level],))

    out = [b for r in range(y0, y1, 2) for c in range(x0, x1, 2) if (b := block(r, c, "st st st fl fl tn"))]
    for r in range(y0, y1 + 2, 2):  # ragged fringe: sparse blocks over the hair and ears either side of the core
        for c in range(max(0, x0 - 4), min(AV_CELLS - 1, x1 + 4), 2):
            if not x0 <= c < x1 and rng.random() < 0.3 and (b := block(r, c, "fl")):
                out.append(b)
    for _ in range(8):  # larger chunks that blink over the base layer
        w, h = rng.choice((4, 6)), rng.choice((2, 4))
        out.append(
            _glitch(rng, "fl", rng.randrange(x0, max(x0 + 1, x1 - w)), rng.randrange(y0, max(y0 + 1, y1 - h)), w, h)
        )
    for _ in range(9):  # spikes rising above the head
        h = rng.randrange(2, 7)
        out.append(_glitch(rng, "fl tn", rng.randrange(x0, x1 - 1), max(0, y0 + 2 - h), rng.choice((1, 2)), h))
    for _ in range(4):  # tear bars that jump down the face
        out.append(_glitch(rng, "tr", max(0, x0 - 3), y0, x1 - x0 + 6, 1, RAMP[5:]))
    for _ in range(12):  # stray streaks either side
        c = rng.choice((rng.randrange(max(0, x0 - 8), x0), rng.randrange(x1 - 1, min(AV_CELLS - 6, x1 + 6))))
        out.append(_glitch(rng, "sl", c, rng.randrange(y0, y1 + 3), rng.randrange(2, 6), 1, RAMP[4:]))
    return "".join(out)


def _avatar(hero: Hero, ox: int, oy: int, rng: random.Random) -> str:
    """The portrait as gapped squares with jittering slices; the face box is never drawn, only its scrambler."""
    lum, is_bg = _avatar_cells(hero.avatar)
    x0, y0, x1, y1 = (round(f * AV_CELLS) for f in hero.mosaic)
    cell = AV_PITCH - 1
    groups: dict[tuple[int, int, int], list[str]] = {}
    for i, value in enumerate(lum):
        r, c = divmod(i, AV_CELLS)
        if is_bg[i] or (x0 <= c < x1 and y0 <= r < y1):
            continue
        key = (r // BAND_ROWS, _tone(value), rng.randrange(10))
        groups.setdefault(key, []).append(f"M{ox + c * AV_PITCH} {oy + r * AV_PITCH}h{cell}v{cell}h-{cell}z")
    bands: dict[int, str] = {}
    for (band, level, bucket), cmds in sorted(groups.items()):
        bands[band] = bands.get(band, "") + (
            f'<path {PORTRAIT.on("in", bucket * 0.12)} d="{"".join(cmds)}" fill="{RAMP[level]}"/>'
        )
    glitchy = dict(zip(rng.sample(sorted(bands), k=min(5, len(bands))), range(5), strict=False))
    slices = "".join(
        f'<g class="g{glitchy[b]}">{markup}</g>' if b in glitchy else markup for b, markup in sorted(bands.items())
    )
    # The scrambler is the first thing each loop draws, and the face cells under it do not exist to show through.
    scrambler = f'<g transform="translate({ox} {oy})"><g class="g5">{_mosaic(lum, is_bg, hero, rng)}</g></g>'
    return f"<g {PORTRAIT.on('in', 0.0)}>{scrambler}</g>{slices}"


def _glyph_cells(text: str) -> set[tuple[int, int]]:
    """(column, row) of every lit square when `text` is drawn in the 5x7 font with one empty column between letters."""
    return {
        (i * 6 + gx, gy)
        for i, ch in enumerate(text)
        for gy, bits in enumerate(FONT[ch])
        for gx in range(5)
        if bits >> (4 - gx) & 1
    }


def _name(name: str, alias: str | None, x: int, top: int, pitch: int, rng: random.Random) -> str:
    """The name inside a grid of contribution squares: the whole grid flickers like a year of commits while the
    letter squares warm up to full red and stay lit. With an alias, the name heat-glitches to it now and then."""
    letters = _glyph_cells(name)
    size, grid, lit, out = pitch - 2, [], [], []
    for col in range(len(name) * 6 - 1):
        for row in range(7):
            cx, cy, t = x + col * pitch, top + row * pitch, NAME.start + 0.1 + rng.random() * 1.7
            grid.append(f"M{cx} {cy}h{size}v{size}h-{size}z")
            if (col, row) in letters:
                level = 3 if rng.random() < 0.85 else 2
                lit.append(
                    f'<rect class="ht{level}" style="animation-delay:{t:.2f}s" x="{cx}" y="{cy}" '
                    f'width="{size}" height="{size}" rx="{size / 6:.1f}"/>'
                )
            elif rng.random() < 0.45:
                out.append(
                    f'<rect class="fx" style="animation-delay:{t:.2f}s" x="{cx}" y="{cy}" '
                    f'width="{size}" height="{size}" rx="{size / 6:.1f}"/>'
                )
    markup = f'<path {NAME.on("in", 0.0)} d="{"".join(grid)}" fill="{DIM}"/>' + "".join(out)
    if alias is None:
        return markup + "".join(lit)
    name_sq = "".join(f'<g class="sn{rng.randrange(SWAP_GROUPS)}">{rect}</g>' for rect in lit)
    alias_sq = "".join(
        f'<rect class="sa{rng.randrange(SWAP_GROUPS)}" x="{x + col * pitch}" y="{top + row * pitch}" '
        f'width="{size}" height="{size}" rx="{size / 6:.1f}"/>'
        for col, row in sorted(_glyph_cells(alias))
    )
    return markup + name_sq + alias_sq


def _hero(hero: Hero, y: int) -> tuple[str, int]:
    rng = random.Random(hero.name)
    side = AV_CELLS * AV_PITCH
    x = PAD + side + 36
    pitch = min(16, (W - PAD - x) // (len(hero.name) * 6 - 1))
    top = y + (side - 7 * pitch - 76) // 2
    base = top + 7 * pitch
    text = (
        _typed(x, base + 40, 17, NAME, 2.0, (hero.tagline, TEXT, True))
        + f"<g {NAME.on('in', 2.6)}>"
        + _sq(x, base + 58, 10, RED[3])
        + _label(x + 20, base + 68, hero.location, 13, MUTED)
        + "</g>"
    )
    return _avatar(hero, PAD, y, rng) + _name(hero.name, hero.alias, x, top, pitch, rng) + text, side


# ---------- cards: each takes its top y, returns (markup, height), and animates on its own Clock ----------


def _about(lines: tuple[str, ...], y: int) -> tuple[str, int]:
    row, x, top, step = 28, PAD + 5, y + 50, min(0.35, 1.6 / len(lines))
    out = [
        _heading(y, "about", "git log --graph", ABOUT),
        f'<line {ABOUT.on("in", 0.1)} x1="{x}" y1="{top - 4}" x2="{x}" y2="{top - 4 + row * (len(lines) - 1)}" '
        f'stroke="{RED[1]}" stroke-width="2"/>',
    ]
    for i, line in enumerate(lines):
        ly, t = top + row * i, 0.2 + i * step
        sha = hashlib.sha1(line.encode(), usedforsecurity=False).hexdigest()[:7]
        out.append(
            f'<circle {ABOUT.on("in", t)} cx="{x}" cy="{ly - 4}" r="4.5" fill="{BG if i == 0 else RED[3]}" '
            f'stroke="{RED[3]}" stroke-width="2"/>'
        )
        head = "(HEAD → main) " if i == 0 else ""
        segments = ((f"{sha} ", MUTED, False), (head, RED[3], True), (line, TEXT, True))
        out.append(_typed(PAD + 26, ly, 13, ABOUT, t, *segments))
    return "".join(out), 50 + row * (len(lines) - 1) + 6


def _stack(stack: tuple[Tech, ...], y: int) -> tuple[str, int]:
    """Icon tiles that glitch on in shuffled order; while the card holds, a red highlight sweeps across them."""
    cols, gap, h = (10 if len(stack) <= 10 else 8), 8, 84
    w = (INNER - (cols - 1) * gap) / cols
    order = random.Random(len(stack)).sample(range(len(stack)), len(stack))
    out = [_heading(y, "stack", f"ls ~/stack | wc -l   {len(stack)}", STACK)]
    for i, tech in enumerate(stack):
        row, col = divmod(i, cols)
        x, ty = PAD + col * (w + gap), y + 32 + row * (h + gap)
        inner = (
            _icon_at(tech.icon, x + w / 2 - 18, ty + 14, 36)
            + _label(x + w / 2, ty + 70, tech.name, 12, SOFT, anchor="middle")
            + f'<rect class="sw" style="animation-delay:{col * 0.1 + row * 0.35:.2f}s" x="{x:.1f}" y="{ty}" '
            f'width="{w:.1f}" height="{h}" rx="8" fill="{RED[3]}" fill-opacity=".12" stroke="{RED[3]}" '
            f'stroke-width="1.5"/>'
        )
        out.append(_tile(x, ty, w, h, STACK.on("gl", 0.2 + order[i] * 0.12), inner))
    rows = -(-len(stack) // cols)
    return "".join(out), 32 + rows * (h + gap) - gap


def _bars(stats: Stats, y: int) -> tuple[str, int]:
    """Stat bars built from stacked blocks on a log scale; stats that are zero are left out."""
    values = (
        ("contributions", sum(stats.counts)),
        ("commits", stats.commits),
        ("active days", sum(c > 0 for c in stats.counts)),
        ("repos", stats.repos),
        ("PRs", stats.prs),
        ("issues", stats.issues),
        ("stars", stats.stars),
    )
    shown = [(name, value) for name, value in values if value > 0][:6]
    bw, step, floor = 60, min(124, 540 // max(1, len(shown))), y + 50 + MAX_BLOCKS * 14
    out = [_heading(y, "stats", "last 12 months", STATS)]
    for i, (name, value) in enumerate(shown):
        x, n = PAD + 20 + i * step, min(MAX_BLOCKS, math.ceil(math.log2(value + 1)))
        for k in range(n):
            fill = RED[3 - 3 * (n - 1 - k) // n]
            out.append(
                f'<rect {STATS.on("in", 0.1 + i * 0.1 + k * 0.06)} x="{x}" y="{floor - (k + 1) * 14}" '
                f'width="{bw}" height="11" rx="2" fill="{fill}"/>'
            )
        out.append(
            f"<g {STATS.on('in', 0.2 + i * 0.1 + n * 0.06)}>"
            + _label(x + bw / 2, floor - n * 14 - 8, f"{value:,}", 14, TEXT, bold=True, anchor="middle")
            + _label(x + bw / 2, floor + 16, name, 12, MUTED, anchor="middle")
            + "</g>"
        )
    return "".join(out), 50 + MAX_BLOCKS * 14 + 20


def _shares(sizes: Sequence[int]) -> list[int]:
    """Split 100 waffle cells in proportion to `sizes` (largest-remainder method)."""
    total = sum(sizes)
    cells = [size * 100 // total for size in sizes]
    by_remainder = sorted(range(len(sizes)), key=lambda i: -(sizes[i] * 100 % total))
    for i in by_remainder[: 100 - sum(cells)]:
        cells[i] += 1
    return cells


def _languages(stats: Stats, x: int, y: int) -> str:
    """A 10x10 waffle (one cell = 1% of code in public repos) with a legend for the top languages."""
    total = sum(size for _, size in stats.languages)
    parts = list(stats.languages[:4])
    if rest := total - sum(size for _, size in parts):
        parts.append(("other", rest))
    out, idx = [_heading(y, "languages", "public repos", STATS, x)], 0
    for part, cells in enumerate(_shares([size for _, size in parts])):
        for _ in range(cells):
            row, col = divmod(idx, 10)
            out.append(_sq(x + col * 14, y + 36 + row * 14, 11, LANG_FILLS[part], STATS.on("in", idx * 0.011)))
            idx += 1
    out.append(f"<g {STATS.on('in', 1.2)}>")
    for part, (name, size) in enumerate(parts):
        ly = y + 36 + part * 24
        out.append(
            _sq(x + 164, ly, 10, LANG_FILLS[part])
            + _label(x + 182, ly + 10, name, 12, SOFT)
            + _label(W - PAD, ly + 10, f"{100 * size / total:.1f}%", 12, MUTED, anchor="end")
        )
    return "".join(out) + "</g>"


def streaks(start: date, counts: Sequence[int]) -> tuple[Run | None, Run | None]:
    """(current, longest) runs of consecutive days with contributions; a current run may end yesterday."""
    runs: list[tuple[int, int]] = []
    begin: int | None = None
    for i, count in enumerate([*counts, 0]):
        if count > 0 and begin is None:
            begin = i
        elif count == 0 and begin is not None:
            runs.append((begin, i - 1))
            begin = None

    def as_run(span: tuple[int, int]) -> Run:
        return Run(span[1] - span[0] + 1, start + timedelta(days=span[1]))

    longest = max(runs, key=lambda span: span[1] - span[0], default=None)
    current = runs[-1] if runs and runs[-1][1] >= len(counts) - 2 else None
    return (as_run(current) if current else None, as_run(longest) if longest else None)


def _streak_text(stats: Stats, x: float, y: int) -> str:
    current, longest = streaks(stats.start, stats.counts)
    out = [
        f"<g {STREAK.on('in', 1.7)}>",
        _label(x, y + 18, f"{sum(stats.counts):,}", 24, RED[3], bold=True),
        _label(x, y + 38, "contributions in the last year", 12, MUTED),
    ]
    for i, (run, caption) in enumerate(((current, "current streak"), (longest, "longest streak"))):
        days = f"{run.days if run else 0} days"
        out.append(_label(x, y + 66 + i * 22, days, 15, TEXT, bold=True))
        out.append(_label(x + _width(days, 15) + 10, y + 66 + i * 22, caption, 12, MUTED))
    return "".join(out) + "</g>"


def _streak(stats: Stats, y: int) -> tuple[str, int]:
    """The contribution calendar (weeks as columns, Sunday on top) plus totals and streaks."""
    pitch, x0, y0 = 11, PAD + 34, y + 50
    offset = (stats.start.weekday() + 1) % 7
    active = [c for c in stats.counts if c]
    quartiles = statistics.quantiles(active, n=4) if len(active) > 1 else [0.0, 0.0, 0.0]
    dim, lit = [], []
    frame = [_label(PAD, y0 + row * pitch + 8, name, 11, MUTED) for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri"))]
    for i, count in enumerate(stats.counts):
        col, row = divmod(offset + i, 7)
        cx, cy, day = x0 + col * pitch, y0 + row * pitch, stats.start + timedelta(days=i)
        dim.append(f"M{cx} {cy}h9v9h-9z")
        if count:
            lit.append(_sq(cx, cy, 9, RED[sum(count > q for q in quartiles)], STREAK.on("in", 0.2 + col * 0.028)))
        if day.day == 1:
            frame.append(_label(cx, y0 - 8, day.strftime("%b"), 11, MUTED))
    columns = (offset + len(stats.counts) + 6) // 7
    return (
        _heading(y, "streak", "git log --since=1.year", STREAK)
        + f'<g {STREAK.on("in", 0.1)}><path d="{"".join(dim)}" fill="{DIM}"/>{"".join(frame)}</g>'
        + "".join(lit)
        + _streak_text(stats, x0 + columns * pitch + 24, y0)
    ), 50 + 7 * pitch


def _projects(projects: tuple[Project, ...], y: int) -> tuple[str, int]:
    gap, h = 16, 106
    w = (INNER - gap) / 2
    out = [_heading(y, "projects", "gh repo list --visibility public", PROJECTS)]
    for i, proj in enumerate(projects):
        x, ty = PAD + (i % 2) * (w + gap), y + 32 + (i // 2) * (h + gap)
        pill = x + 46 + _width(proj.name, 15)
        inner = [
            _sq(x + 16, ty + 17, 10, RED[3]),
            _label(x + 36, ty + 27, proj.name, 15, RED[3], bold=True),
            f'<rect x="{pill:.1f}" y="{ty + 13}" width="52" height="19" rx="9.5" fill="none" stroke="{BORDER}"/>',
            _label(pill + 26, ty + 26.5, "Public", 11, MUTED, anchor="middle"),
            _label(x + 16, ty + 56, proj.desc, 12, SOFT),
            f'<circle cx="{x + 21:.1f}" cy="{ty + 81}" r="4.5" fill="{RED[3]}"/>',
        ]
        tx = x + 34
        for k, tag in enumerate(proj.tags):
            inner.append(_label(tx, ty + 85, tag, 12, TEXT if k == 0 else MUTED, bold=k == 0))
            tx += _width(tag, 12) + 18
        out.append(_tile(x, ty, w, h, PROJECTS.on("up", i * 0.15), "".join(inner)))
    rows = -(-len(projects) // 2)
    return "".join(out), 32 + rows * (h + gap) - gap


def _contact(links: tuple[Link, ...], y: int) -> tuple[str, int]:
    gap, h = 12, 52
    w = (INNER - (len(links) - 1) * gap) / len(links)
    out = []
    for i, link in enumerate(links):
        x = PAD + i * (w + gap)
        left = x + (w - 32 - _width(link.label, 14)) / 2
        inner = _icon_at(link.icon, left, y + 15, 22) + _label(left + 32, y + 31, link.label, 14, TEXT, bold=True)
        out.append(_tile(x, y, w, h, PROJECTS.on("up", 0.6 + i * 0.12), inner))
    return "".join(out), h


def _footer(total: int, y: int) -> tuple[str, int]:
    """A `git push` sign-off: the object count is the year's contributions, and the bar fills as it 'pushes'."""
    message = f"Writing objects: 100% ({total:,}/{total:,}), done."
    bar_x = PAD + 20 + _width(message, 13) + 20
    cells = int((W - PAD - bar_x) // 10)
    bar = "".join(
        _sq(bar_x + k * 10, y + 51, 8, RED[2 + (k * 2 // cells)], FOOTER.on("in", 0.8 + k * 1.2 / cells))
        for k in range(cells)
    )
    out = [
        f'<line {FOOTER.on("in", 0.0)} x1="{PAD}" y1="{y}" x2="{W - PAD}" y2="{y}" stroke="{BORDER}"/>',
        _typed(PAD, y + 34, 14, FOOTER, 0.0, ("$ ", RED[3], True), ("git push origin main", TEXT, True)),
        _typed(PAD + 20, y + 60, 13, FOOTER, 0.7, (message, MUTED, False)),
        bar,
        f"<g {FOOTER.on('in', 2.2)}>"
        + _label(W - PAD, y + 34, "Everything up-to-date", 12, RED[3], anchor="end")
        + "</g>",
    ]
    return "".join(out), 72


def render_card(profile: Profile, stats: Stats) -> str:
    y, body = PAD, []

    def place(section: tuple[str, int], gap: int = GAP) -> None:
        nonlocal y
        body.append(section[0])
        y += section[1] + gap

    place(_hero(profile.hero, y))
    place(_about(profile.about, y))
    place(_stack(profile.stack, y))
    body.append(_languages(stats, PAD + 560, y))
    place(_bars(stats, y))
    place(_streak(stats, y))
    place(_projects(profile.projects, y), gap=20)
    place(_contact(profile.contact, y), gap=28)
    place(_footer(sum(stats.counts), y), gap=PAD - 8)
    title = f"{profile.hero.name}: {profile.hero.tagline}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{y}" viewBox="0 0 {W} {y}" role="img">'
        f"<title>{escape(title)}</title><style>{CSS}</style>"
        f'<rect x=".5" y=".5" width="{W - 1}" height="{y - 1}" rx="14" fill="{BG}" stroke="{BORDER}"/>'
        f"{''.join(body)}</svg>\n"
    )


def render_readme(p: Profile) -> str:
    def links(pairs: Sequence[tuple[str, str]]) -> str:
        return " · ".join(f'<a href="{escape(url)}">{escape(label)}</a>' for label, url in pairs)

    alt = f"{p.hero.name}: {p.hero.tagline}, {p.hero.location}. Stack: {', '.join(t.name for t in p.stack)}."
    return f"""<!-- Generated by generate.py from profile.toml and data/github.json; edit those, not this file. -->
<p align="center"><img src="assets/profile.svg" width="100%" alt="{escape(alt)}"/></p>
<p align="center">{links([(proj.name, proj.repo) for proj in p.projects])}</p>
<p align="center">{links([(link.label, link.url) for link in p.contact])}</p>
"""


def build(config: Path, stats: Path, out: Path) -> list[Path]:
    profile = load_profile(config)
    files = {
        out / "assets" / "profile.svg": render_card(profile, load_stats(stats)),
        out / "README.md": render_readme(profile),
    }
    (out / "assets").mkdir(parents=True, exist_ok=True)
    for path, content in files.items():
        path.write_text(content, encoding="utf-8")
    return list(files)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("profile.toml"))
    parser.add_argument("--stats", type=Path, default=Path("data/github.json"))
    parser.add_argument("--out", type=Path, default=Path("."))
    args = parser.parse_args()
    for path in build(args.config, args.stats, args.out):
        print(f"wrote {path} ({path.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
