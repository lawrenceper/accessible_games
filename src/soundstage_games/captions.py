"""
The caption view: what the game says and plays, written in the window.

Games are played by ear, so the window is plain black by default. The
caption view is for anyone following along by eye: sighted friends and
family, low-vision players, deaf and hard-of-hearing players, and
anyone helping debug. Games get it for free and never draw anything
themselves.

Picture a TV with closed captions turned on. Along the top is a header
naming the screen you're on and the item you're on, like "Options:
Sound volume". Below it, the last few spoken lines scroll up like
subtitles, newest at the bottom, in large white text on black. Sounds
that have a caption show in square brackets in a pale blue, like
"[Water drips somewhere in the dark]", the way TV captions describe
sounds.

Captions are collected even while the view is hidden, so turning it on
shows what just happened. The App owns one as app.captions. It's off
unless the game passes App(captions=True) or the player starts the game
with the SOUNDSTAGE_CAPTIONS environment variable set to 1, which turns
it on for any game without changing its code. A setting for it comes
with the settings dialog.

This module is part of the Engine layer, so it may use pygame.
"""

from __future__ import annotations

from dataclasses import dataclass

import pygame

# How many captions are kept. The view shows as many of the newest as
# fit in the window.
CAPTION_LIMIT = 50

# Colours, as (red, green, blue): white speech, pale blue sound
# captions and a yellow header on black, all high contrast.
BACKGROUND = (0, 0, 0)
SPEECH_COLOUR = (255, 255, 255)
SOUND_COLOUR = (150, 220, 255)
HEADER_COLOUR = (255, 230, 0)

# Text sizes in pixels, large enough to read from across a room.
TEXT_SIZE = 40
HEADER_SIZE = 34
# Space around the edges and between lines, in pixels.
MARGIN = 24
LINE_GAP = 6


@dataclass(frozen=True)
class Caption:
    """
    One line in the caption view.

    text is what's shown. sound is True for a sound's caption, which is
    shown in square brackets, and False for something spoken.
    """

    text: str
    sound: bool = False

    @property
    def shown(self) -> str:
        """The text as the view shows it, with brackets for sounds."""
        return f"[{self.text}]" if self.sound else self.text


class Captions:
    """
    The caption view's lines, and drawing them.

    visible says whether the window shows them. sound_captions says
    whether sounds are captioned as well as speech. changes counts every
    change, so the App knows when to draw again.
    """

    def __init__(self, visible: bool = False, sound_captions: bool = True) -> None:
        """
        Start with no captions.

        Args:
            visible: Whether the window shows the captions.
            sound_captions: Whether sounds are captioned too.
        """

        self.visible = visible
        self.sound_captions = sound_captions
        self.lines: list[Caption] = []
        self.changes = 0
        self._fonts: tuple[pygame.font.Font, pygame.font.Font] | None = None

    def add_speech(self, text: str) -> None:
        """
        Add a spoken line. The Speaker calls this for everything it's
        asked to say, even while speech is muted.

        Args:
            text: What was said.
        """

        self._add(Caption(text))

    def add_sound(self, caption: str) -> None:
        """
        Add a sound's caption, unless sound captions are turned off.

        Args:
            caption: The sound's caption, like "Water drips".
        """

        if self.sound_captions and caption:
            self._add(Caption(caption, sound=True))

    def show(self) -> None:
        """Show the captions in the window."""
        self.visible = True
        self.changes += 1

    def hide(self) -> None:
        """Hide the captions, leaving the window plain black."""
        self.visible = False
        self.changes += 1

    def clear(self) -> None:
        """Forget every caption."""
        self.lines.clear()
        self.changes += 1

    def _add(self, caption: Caption) -> None:
        """
        Add one caption, dropping the oldest past the limit.

        Args:
            caption: The caption to add.
        """

        self.lines.append(caption)
        del self.lines[:-CAPTION_LIMIT]
        self.changes += 1

    # ---------- drawing ----------

    def draw(self, surface: pygame.Surface, header: str = "") -> None:
        """
        Draw the captions on a surface: the header along the top, then
        the newest captions along the bottom, as many as fit. A hidden
        view just fills it with black.

        Args:
            surface: Where to draw, usually the window.
            header: The screen and focused item, like "Options: Volume".
        """

        surface.fill(BACKGROUND)
        if not self.visible:
            return

        text_font, header_font = self._get_fonts()
        width, height = surface.get_size()
        room = width - 2 * MARGIN

        top = MARGIN
        if header:
            for line in wrap(header, header_font, room):
                image = header_font.render(line, True, HEADER_COLOUR)
                surface.blit(image, (MARGIN, top))
                top += header_font.get_linesize()
            top += LINE_GAP
            pygame.draw.line(
                surface, HEADER_COLOUR, (MARGIN, top), (width - MARGIN, top), 2
            )
            top += LINE_GAP * 2

        # Fill from the bottom up, newest first, until the header.
        bottom = height - MARGIN
        line_height = text_font.get_linesize()
        for caption in reversed(self.lines):
            colour = SOUND_COLOUR if caption.sound else SPEECH_COLOUR
            rows = wrap(caption.shown, text_font, room)
            needed = len(rows) * line_height + LINE_GAP
            if bottom - needed < top:
                break
            bottom -= needed
            for number, row in enumerate(rows):
                image = text_font.render(row, True, colour)
                surface.blit(image, (MARGIN, bottom + number * line_height))

    def _get_fonts(self) -> tuple[pygame.font.Font, pygame.font.Font]:
        """
        Load the text and header fonts the first time they're needed.
        They're pygame's own built-in font, so nothing has to be
        installed.

        Returns:
            (text font, header font).
        """

        if self._fonts is None:
            if not pygame.font.get_init():
                pygame.font.init()
            self._fonts = (
                pygame.font.Font(None, TEXT_SIZE),
                pygame.font.Font(None, HEADER_SIZE),
            )
        return self._fonts


def wrap(text: str, font: pygame.font.Font, width: int) -> list[str]:
    """
    Break text into rows that fit a width, between words. A single word
    too long for a row gets a row of its own.

    Args:
        text: The text to break up.
        font: The font it's drawn in.
        width: How wide a row can be, in pixels.

    Returns:
        The rows, at least one.
    """

    rows: list[str] = []
    row = ""
    for word in text.split():
        attempt = f"{row} {word}" if row else word
        if row and font.size(attempt)[0] > width:
            rows.append(row)
            row = word
        else:
            row = attempt
    rows.append(row)
    return rows
