"""
The built-in interface sounds: menus, dialogs, controls and typing.

Every one is a recipe made with the Synth, so there are no audio files
to ship. They're soft, short and easy to tell apart, and they share a
family sound: a sine with a quiet octave on top, quickly fading, which
is the menu blip from the earlier running and survival games.

The App registers them all as built-ins, so a game can replace any of
them by registering its own sound under the same name.

A few patterns run through the set so the sounds teach themselves:
rising means forward or yes (select, open, checked), falling means back
or no (back, close, unchecked), clicks mean a key or button, a low
dull bonk means you hit a wall, and a softer mid bloop means the key
did nothing.
"""

# The note every blip is built around, and a few musical steps from it.
from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

import numpy as np

from .footstep_sounds import gravel
from .synth import Synth

if TYPE_CHECKING:
    from .sounds import SoundRegistry

# 660 hertz is close to the note E, a bit over an octave above middle
# C. A fifth is 3/2 times higher and an octave 2 times.
BASE = 660.0
FIFTH = BASE * 3 / 2
OCTAVE = BASE * 2


# The slider tick's pitches: 25 semitones make two octaves, from 600
# hertz at a slider's minimum up to 2,400 at its maximum, with 1,200 in
# the middle.
SLIDER_PITCHES = 25
SLIDER_LOW = 600.0

# How much louder than its written level every ui sound plays. Each
# recipe below gives its level next to the others (a menu move at 0.3,
# an error at 0.4), and this lifts the whole set together, so they stay
# balanced with each other but can be heard over a screen reader.
# They sounded a little quiet at 1.0. 1.7 is about 4.6 decibels
# louder, and the loudest sound still peaks at 0.68, under full volume.
LOUDNESS = 1.7

# ---------- building blocks ----------


def finish(synth: Synth, wave: np.ndarray, level: float) -> np.ndarray:
    """
    synth.finish, with the level raised by LOUDNESS.

    Args:
        synth: The Synth.
        wave: The wave to finish.
        level: How loud it is next to the other ui sounds.

    Returns:
        The finished wave.
    """
    return synth.finish(wave, level * LOUDNESS)


def blip(synth: Synth, freq: float, duration: float, decay: float) -> np.ndarray:
    """
    One soft tick: a sine at freq plus a quiet octave on top for a
    little sparkle, with a fast attack and a quick fade. Bigger decay
    numbers fade faster.
    """

    tone = synth.tone(freq, duration, harmonics=[0.3])
    return tone * synth.envelope(duration, decay, attack=0.001)


def notes(
    synth: Synth,
    freqs: Sequence[float],
    gap: float,
    length: float = 0.1,
    decay: float = 28,
) -> np.ndarray:
    """Blips one after another, gap seconds apart, each a little quieter."""
    total = gap * (len(freqs) - 1) + length
    wave = synth.place(blip(synth, freqs[0], length, decay), 0, total)
    for number, freq in enumerate(freqs[1:], start=1):
        note = blip(synth, freq, length, decay) * (0.9**number)
        wave += synth.place(note, gap * number, total)
    return wave


def click(
    synth: Synth,
    seed: int,
    length: float = 0.02,
    low: float = 2000,
    high: float = 7000,
) -> np.ndarray:
    """
    A tiny tick of filtered noise, like a key or a switch. It starts
    after 5 milliseconds of silence, because synth.finish() fades the first
    4 milliseconds of every sound in, which would soften the very snap
    that makes a click sound like a click.
    """

    lead_in = 0.005
    wave = synth.bandpass(synth.noise(length, seed), low, high, order=2)
    wave *= synth.envelope(length, decay=250, attack=0.0005)
    return synth.place(wave, lead_in, length + lead_in)


def glide(synth: Synth, start_hz: float, end_hz: float, duration: float) -> np.ndarray:
    """A smooth pitch glide that swells in and out."""
    return synth.sweep(start_hz, end_hz, duration) * synth.swell(duration)


# ---------- the app ----------


def ready(synth: Synth, seed: int) -> np.ndarray:
    """
    A soft rising two-note chime: a bell at 660 hertz, then one a fifth
    higher 70 milliseconds later, so players know the game has loaded.
    """

    total = 0.3
    low = synth.bell(BASE, total, decay=18, brightness=0.2)
    high = synth.bell(FIFTH, total, decay=18, brightness=0.2)
    wave = synth.place(low, 0, total) + synth.place(high, 0.07, total) * 0.9
    return finish(synth, wave, 0.35)


# ---------- menus ----------


def menu_move(synth: Synth, seed: int) -> np.ndarray:
    """Arrowing through a menu: one short, soft tick at 800 hertz."""
    return finish(synth, blip(synth, 800, 0.06, 55), 0.3)


def menu_wrap(synth: Synth, seed: int) -> np.ndarray:
    """
    Wrapping from the bottom of a menu back to the top, or the other
    way: a lower tick with a second one right behind, like a double-click.
    """

    total = 0.12
    tick = blip(synth, BASE, 0.05, 60)
    wave = synth.place(tick, 0, total) + synth.place(tick, 0.06, total) * 0.8
    return finish(synth, wave, 0.3)


def menu_select(synth: Synth, seed: int) -> np.ndarray:
    """Choosing an item: two quick notes a fifth apart, rising, a confident yes."""
    return finish(synth, notes(synth, [BASE, FIFTH], 0.06, 0.12, 25), 0.4)


def menu_back(synth: Synth, seed: int) -> np.ndarray:
    """Leaving a menu: the select notes the other way round, falling, a polite no."""
    return finish(synth, notes(synth, [FIFTH, BASE], 0.06, 0.12, 25), 0.4)


def menu_open(synth: Synth, seed: int) -> np.ndarray:
    """
    Opening a submenu: three quick notes climbing up to the octave, like
    select with an extra step, for going one level deeper.
    """

    return finish(synth, notes(synth, [BASE, FIFTH, OCTAVE], 0.045, 0.1, 30), 0.4)


# ---------- dialogs ----------


def dialog_open(synth: Synth, seed: int) -> np.ndarray:
    """
    A dialog appearing: a soft upward glide with a small bell landing on
    top, like something rising up in front of you.
    """

    total = 0.22
    rise = glide(synth, 440, 880, 0.12) * 0.5
    bell = synth.bell(880, 0.14, decay=22, brightness=0.25)
    wave = synth.place(rise, 0, total) + synth.place(bell, 0.08, total)
    return finish(synth, wave, 0.35)


def dialog_close(synth: Synth, seed: int) -> np.ndarray:
    """A dialog going away: the opening glide in reverse, settling downward."""
    total = 0.22
    fall = glide(synth, 880, 440, 0.12) * 0.5
    bell = synth.bell(440, 0.14, decay=22, brightness=0.25)
    wave = synth.place(fall, 0, total) + synth.place(bell, 0.08, total)
    return finish(synth, wave, 0.35)


# ---------- controls ----------


def focus_move(synth: Synth, seed: int) -> np.ndarray:
    """
    Tabbing to the next or previous control in a dialog or the Console:
    a tiny, crisp tick with a faint high ping, lighter than a typing click.
    """

    total = 0.03
    wave = synth.place(click(synth, seed, 0.012, 3000, 9000), 0, total)
    wave += synth.place(blip(synth, 2200, 0.02, 140), 0.005, total) * 0.5
    return finish(synth, wave, 0.22)


def button_press(synth: Synth, seed: int) -> np.ndarray:
    """
    Pressing a button: a crisp click with a small low thump under it,
    like pushing a real button until it bottoms out.
    """

    total = 0.06
    thump = blip(synth, 180, 0.05, 70)
    wave = synth.place(click(synth, seed), 0, total) + synth.place(thump, 0, total)
    return finish(synth, wave, 0.35)


def checkbox_checked(synth: Synth, seed: int) -> np.ndarray:
    """Checking a box: a click, then a bright little tick a fifth higher, rising."""
    total = 0.12
    wave = synth.place(click(synth, seed), 0, total) * 0.7
    wave += synth.place(
        notes(synth, [OCTAVE, OCTAVE * 3 / 2], 0.035, 0.07, 45), 0.01, total
    )
    return finish(synth, wave, 0.3)


def checkbox_unchecked(synth: Synth, seed: int) -> np.ndarray:
    """Unchecking a box: the same click, then the tick falling instead."""
    total = 0.12
    wave = synth.place(click(synth, seed), 0, total) * 0.7
    wave += synth.place(
        notes(synth, [OCTAVE * 3 / 2, OCTAVE], 0.035, 0.07, 45), 0.01, total
    )
    return finish(synth, wave, 0.3)


def slider_tick(synth: Synth, seed: int) -> np.ndarray:
    """
    Moving a slider one step: the tiniest tick in the set, at one of
    SLIDER_PITCHES pitches a semitone apart. The seed picks the pitch,
    from SLIDER_LOW for a slider's minimum up two octaves for its
    maximum, so a Slider plays variant 0 at the bottom and the last
    variant at the top.
    """

    freq = SLIDER_LOW * 2 ** (seed / 12)
    return finish(synth, blip(synth, freq, 0.03, 90), 0.25)


def combo_change(synth: Synth, seed: int) -> np.ndarray:
    """
    Changing a combo box's choice: a quick airy flick, like flipping a
    card over to the next one.
    """

    length = 0.07
    air = synth.bandpass(synth.noise(length, seed), 1500, 5000, order=2)
    wave = air * synth.swell(length) + blip(synth, 1000, length, 50) * 0.3
    return finish(synth, wave, 0.3)


# ---------- typing ----------


def text_type(synth: Synth, seed: int) -> np.ndarray:
    """
    Typing a character: a tiny typewriter-style click. It comes in
    variants, so fast typing never sounds like a copy machine.
    """

    return finish(synth, click(synth, seed, 0.018, 2500, 8000), 0.25)


def text_space(synth: Synth, seed: int) -> np.ndarray:
    """
    Typing a space: the typing click, a little lower and a touch longer,
    the way a real space bar sounds deeper than the letter keys.
    """

    return finish(synth, click(synth, seed, 0.026, 1500, 5500), 0.25)


def text_password(synth: Synth, seed: int) -> np.ndarray:
    """
    Typing a character into a password field: a soft pitched tap, like a
    keypad button, so it's clearly not regular typing. Password fields
    play this instead of saying "star" for every character.
    """

    tap = blip(synth, 950, 0.035, 90)
    wave = click(synth, seed, 0.015, 1500, 5000) * 0.5
    wave = synth.place(wave, 0, 0.04) + synth.place(tap, 0.005, 0.04)
    return finish(synth, wave, 0.25)


def text_backspace(synth: Synth, seed: int) -> np.ndarray:
    """Deleting a character: a softer, duller, lower click than typing."""
    wave = click(synth, seed, 0.025, 600, 2500)
    # The low blip starts with the click, after its 5 millisecond lead-in.
    wave += synth.place(blip(synth, 420, 0.025, 120), 0.005, 0.03) * 0.4
    return finish(synth, wave, 0.22)


def console_submit(synth: Synth, seed: int) -> np.ndarray:
    """
    Pressing Enter in the Console: a firm click and a small bell, like
    the ding at the end of a typewriter line.
    """

    total = 0.25
    bell = synth.bell(OCTAVE, 0.22, decay=16, brightness=0.3)
    wave = synth.place(click(synth, seed, 0.03, 1500, 6000), 0, total)
    wave += synth.place(bell, 0.02, total) * 0.8
    return finish(synth, wave, 0.35)


# ---------- reading ----------


def reader_start(synth: Synth, seed: int) -> np.ndarray:
    """
    Space starting to read everything in a help window: two soft bells
    climbing a whole octave, like a voice taking a breath to begin.
    """

    total = 0.3
    low = synth.bell(BASE, 0.18, decay=18, brightness=0.2)
    high = synth.bell(OCTAVE, 0.2, decay=16, brightness=0.2)
    wave = synth.place(low, 0, total) + synth.place(high, 0.09, total) * 0.9
    return finish(synth, wave, 0.35)


def reader_stop(synth: Synth, seed: int) -> np.ndarray:
    """
    Space stopping the reading: the start bells the other way round,
    falling an octave, like closing the book.
    """

    total = 0.3
    high = synth.bell(OCTAVE, 0.18, decay=18, brightness=0.2)
    low = synth.bell(BASE, 0.2, decay=16, brightness=0.2)
    wave = synth.place(high, 0, total) + synth.place(low, 0.09, total) * 0.9
    return finish(synth, wave, 0.35)


# ---------- problems ----------


def edge_bonk(synth: Synth, seed: int) -> np.ndarray:
    """
    Trying to go past the edge, where there's nothing further: a dull,
    short bonk, like knocking on a wooden door. From the running game.
    """

    tone = synth.tone(180, 0.12) + 0.5 * synth.tone(287, 0.12)
    return finish(synth, tone * synth.envelope(0.12, 40), 0.4)


def error(synth: Synth, seed: int) -> np.ndarray:
    """
    Something went wrong: two low, slightly buzzy notes on the same
    pitch, like a gentle "uh-uh". Clear, but never harsh.
    """

    total = 0.24
    note = synth.tone(220, 0.1, harmonics=[0.5, 0.25])
    note = synth.lowpass(note * synth.envelope(0.1, 25, attack=0.004), 1500)
    wave = synth.place(note, 0, total) + synth.place(note, 0.12, total) * 0.85
    return finish(synth, wave, 0.4)


def nothing(synth: Synth, seed: int) -> np.ndarray:
    """
    A key that does nothing here: a soft, rounded "bloop" in the middle
    of the range that sinks a little, like a quiet "hmm?". It's kept well
    above the wall's low wooden bonk so the two never get mixed up, and
    gentler than an error, since nothing went wrong.
    """

    wave = glide(synth, 620, 480, 0.1) + 0.25 * glide(synth, 1240, 960, 0.1)
    return finish(synth, synth.lowpass(wave, 2500), 0.32)


# ---------- registering them ----------


def volume_sample(synth: Synth, seed: int) -> np.ndarray:
    """
    A clear bell ringing out, played on a bus when its volume slider
    moves while the game is paused, so the player hears how loud that
    bus is now.

    Args:
        synth: The Synth.
        seed: Not used, since every bell is the same.

    Returns:
        The wave.
    """

    return finish(synth, synth.bell(BASE, 0.6, decay=7, brightness=0.3), 0.5)


def footsteps_sample(synth: Synth, seed: int) -> np.ndarray:
    """
    One step on gravel, played on the footsteps bus when its volume
    slider moves while the game is paused, since a footstep shows how
    loud footsteps are better than a bell.

    Args:
        synth: The Synth.
        seed: Not used, since it's always the same step.

    Returns:
        The wave.
    """

    return gravel(synth, 0)


# The buses a volume slider's sample can play on, each registered as
# ui.volume.{bus}. The ui bus has none, since its slider's own tick
# already plays on it.
VOLUME_SAMPLE_BUSES = ("effects", "footsteps", "ambience", "music")


def register_ui_sounds(sounds: SoundRegistry) -> None:
    """
    Register every built-in interface sound on the ui bus.

    Args:
        sounds: The game's sound registry.
    """

    def add(
        name: str,
        recipe: Callable[[Synth, int], np.ndarray],
        caption: str,
        description: str,
        variants: int = 1,
    ) -> None:
        """
        Register one ui sound as a built-in.

        Args:
            name: The sound's name.
            recipe: The recipe that makes it.
            caption: A short phrase for the caption view.
            description: A sentence for the sound tutorial.
            variants: How many takes to make.
        """

        sounds.register(
            name,
            recipe,
            caption=caption,
            description=description,
            bus="ui",
            variants=variants,
            builtin=True,
        )

    add(
        "ui.app.ready",
        ready,
        "Game ready",
        "A soft rising chime that plays when the game has loaded.",
    )
    add(
        "ui.menu.move",
        menu_move,
        "Menu move",
        "A short soft tick as you move up or down a menu.",
    )
    add(
        "ui.menu.wrap",
        menu_wrap,
        "Menu wraps",
        "A double tick when a menu wraps around from one end to the other.",
    )
    add(
        "ui.menu.select",
        menu_select,
        "Selected",
        "Two rising notes when you choose a menu item.",
    )
    add(
        "ui.menu.open",
        menu_open,
        "Submenu opens",
        "Three climbing notes when a submenu opens.",
    )
    add("ui.menu.back", menu_back, "Back", "Two falling notes when you leave a menu.")
    add(
        "ui.dialog.open",
        dialog_open,
        "Dialog opens",
        "A soft rising glide and bell when a dialog appears.",
    )
    add(
        "ui.dialog.close",
        dialog_close,
        "Dialog closes",
        "A soft falling glide and bell when a dialog goes away.",
    )
    add(
        "ui.focus.move",
        focus_move,
        "Next control",
        "A tiny tick when Tab moves to another control in a dialog or the console.",
    )
    add(
        "ui.button.press",
        button_press,
        "Button pressed",
        "A crisp click with a low thump when you press a button.",
    )
    add(
        "ui.checkbox.checked",
        checkbox_checked,
        "Checked",
        "A click and a rising tick when you check a box.",
    )
    add(
        "ui.checkbox.unchecked",
        checkbox_unchecked,
        "Unchecked",
        "A click and a falling tick when you uncheck a box.",
    )
    add(
        "ui.slider.tick",
        slider_tick,
        "Slider moves",
        "A tiny tick each time a slider moves, higher for bigger values.",
        variants=SLIDER_PITCHES,
    )
    add(
        "ui.combo.change",
        combo_change,
        "Choice changes",
        "A quick airy flick when a combo box changes to another choice.",
    )
    add(
        "ui.text.type",
        text_type,
        "Typing",
        "A tiny click for each character you type.",
        variants=6,
    )
    add(
        "ui.text.space",
        text_space,
        "Space",
        "A slightly lower click when you type a space, like a real space bar.",
        variants=3,
    )
    add(
        "ui.text.password",
        text_password,
        "Password character",
        "A soft pitched tap for each character typed into a password.",
        variants=4,
    )
    add(
        "ui.text.backspace",
        text_backspace,
        "Deleted",
        "A softer, lower click when you delete a character.",
        variants=3,
    )
    add(
        "ui.console.submit",
        console_submit,
        "Entered",
        "A click and a small bell when you press Enter in the console.",
    )
    add(
        "ui.reader.start",
        reader_start,
        "Reading starts",
        "Two soft bells climbing an octave when Space starts reading help.",
    )
    add(
        "ui.reader.stop",
        reader_stop,
        "Reading stops",
        "Two soft bells falling an octave when Space stops reading help.",
    )
    add(
        "ui.edge",
        edge_bonk,
        "Edge",
        "A dull wooden bonk when you can't go any further.",
    )
    add(
        "ui.error",
        error,
        "Error",
        "Two low notes, like uh-uh, when something goes wrong.",
    )
    add(
        "ui.nothing",
        nothing,
        "Nothing happens",
        "A soft sinking bloop, like hmm?, when a key does nothing here.",
    )
    # The volume sample bells play on the bus they measure, not the ui
    # bus, and have no caption, since the slider already says its value.
    for bus in VOLUME_SAMPLE_BUSES:
        footsteps = bus == "footsteps"
        sounds.register(
            f"ui.volume.{bus}",
            footsteps_sample if footsteps else volume_sample,
            description=(
                "A footstep, when you change the footsteps volume."
                if footsteps
                else f"A bell on the {bus} bus, when you change its volume."
            ),
            bus=bus,
            builtin=True,
            positional=False,
        )
