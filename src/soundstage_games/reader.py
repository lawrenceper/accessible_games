"""
Reader: reading a document line by line, by ear.

Think of it like a finger on a page of braille. The TextReader keeps
the finger on one line at a time. Up and Down slide it one sentence,
Control (or Command on macOS) plus Up and Down jump a whole paragraph,
and H and the number keys hop between headings like NVDA and JAWS.
Space reads everything from the finger onward, and the finger follows
along, so stopping leaves you where the reading stopped.

A document arrives as Blocks: each is a paragraph or a heading. The
Markdown parsing that makes Blocks lives in help.py. The reader splits
each paragraph into sentences, and each sentence is one line.

The TextReader isn't a screen on its own, so the Console's output can
use the same keys later. HelpReader is the screen that wraps it for
game help, rules and stories.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .help import HelpDocument
from .number import Number
from .screens import Screen, joined

if TYPE_CHECKING:
    from .keys import KeyEvent

# A sentence ends at a period, question mark or exclamation mark (maybe
# followed by a closing quote or bracket), then a space, as long as the
# next word doesn't start with a small letter, like '"Run!" she said.'
_SENTENCE_END = re.compile(r"""(?:(?<=[.!?])|(?<=[.!?]["')\]]))\s+(?![a-z])""")

HEADING_LEVELS = range(1, 7)

# Seconds after Space starts reading when Space again is ignored. The
# voice can take a moment to be heard, and a second press in that time
# would otherwise stop the reading before it was ever heard. Decided
# December 22, 2026.
READ_GRACE = 2.0


@dataclass(frozen=True)
class Block:
    """
    One piece of a document: a paragraph, or a heading.

    heading is 0 for a paragraph, or 1 to 6 for a heading at that
    level, like a Markdown "##" heading is level 2.
    """

    text: str
    heading: int = 0


@dataclass(frozen=True)
class Line:
    """
    One line the reader can sit on: a sentence, or a whole heading.

    paragraph is which Block it came from, counting from 0, so the
    reader knows which lines belong together.
    """

    text: str
    paragraph: int
    heading: int = 0

    @property
    def spoken(self) -> str:
        """
        What the line sounds like: the text, plus the heading level for
        a heading, like "How to play, heading level 2".
        """

        if self.heading:
            return f"{self.text}, heading level {Number(self.heading)}"
        return self.text


def split_sentences(text: str) -> list[str]:
    """
    Split a paragraph into sentences.

    Line breaks inside the paragraph count as spaces, so it doesn't
    matter how the file was wrapped. Short forms like "e.g." will split
    too early, which is fine for game help.

    Args:
        text: The paragraph.

    Returns:
        The sentences, with no empty ones.
    """

    text = " ".join(text.split())
    return [part for part in _SENTENCE_END.split(text) if part]


def lines_from_blocks(blocks: list[Block]) -> list[Line]:
    """
    Turn Blocks into Lines: a heading stays whole, and a paragraph
    becomes one Line per sentence.

    Args:
        blocks: The document's paragraphs and headings, in order.

    Returns:
        The lines, in order. Blank blocks are left out.
    """

    lines = []
    for index, block in enumerate(blocks):
        if block.heading:
            text = " ".join(block.text.split())
            if text:
                lines.append(Line(text, index, block.heading))
            continue
        for sentence in split_sentences(block.text):
            lines.append(Line(sentence, index))
    return lines


class TextReader:
    """
    Keeps a place in a list of Lines and moves it around by reading keys.

    The move methods each return the index of the line to go to, or
    None when there's nowhere to go. handle_key does the moving and the
    talking for a screen.
    """

    def __init__(
        self, lines: list[Line], clock: Callable[[], float] = time.monotonic
    ) -> None:
        """
        Start on the first line.

        Args:
            lines: What to read.
            clock: A function that returns the time in seconds, so tests
                can move time along.
        """

        self.lines = lines
        self.position = 0
        self.clock = clock
        # True while Space is reading everything.
        self.reading = False
        # When Space last started reading, for the grace time.
        self._started_at = 0.0

    @property
    def current(self) -> Line | None:
        """The line the reader is on, or None for an empty document."""
        return self.lines[self.position] if self.lines else None

    # ---------- where each key goes ----------

    def next_line(self) -> int | None:
        """
        Find the next line.

        Returns:
            Its index, or None at the end.
        """

        return self.position + 1 if self.position + 1 < len(self.lines) else None

    def previous_line(self) -> int | None:
        """
        Find the line before.

        Returns:
            Its index, or None at the start.
        """

        return self.position - 1 if self.lines and self.position > 0 else None

    def _paragraph_start(self, index: int) -> int:
        """
        Find the first line of the paragraph a line is in.

        Args:
            index: Any line in the paragraph.

        Returns:
            The index of the paragraph's first line.
        """

        paragraph = self.lines[index].paragraph
        while index > 0 and self.lines[index - 1].paragraph == paragraph:
            index -= 1
        return index

    def next_paragraph(self) -> int | None:
        """
        Find the first line of the next paragraph.

        Returns:
            Its index, or None when this is the last paragraph.
        """

        if not self.lines:
            return None
        paragraph = self.lines[self.position].paragraph
        for index in range(self.position + 1, len(self.lines)):
            if self.lines[index].paragraph != paragraph:
                return index
        return None

    def previous_paragraph(self) -> int | None:
        """
        Find the start of this paragraph, or of the one before if the
        reader is already at this one's start, like a word processor.

        Returns:
            Its index, or None at the very start.
        """

        if not self.lines:
            return None
        start = self._paragraph_start(self.position)
        if start < self.position:
            return start
        if start == 0:
            return None
        return self._paragraph_start(start - 1)

    def next_heading(self, level: int = 0) -> int | None:
        """
        Find the next heading.

        Args:
            level: 1 to 6 for a heading at that level only, or 0 for any.

        Returns:
            Its index, or None when there isn't one.
        """

        for index in range(self.position + 1, len(self.lines)):
            if self._is_heading(index, level):
                return index
        return None

    def previous_heading(self, level: int = 0) -> int | None:
        """
        Find the heading before.

        Args:
            level: 1 to 6 for a heading at that level only, or 0 for any.

        Returns:
            Its index, or None when there isn't one.
        """

        for index in range(self.position - 1, -1, -1):
            if self._is_heading(index, level):
                return index
        return None

    def _is_heading(self, index: int, level: int) -> bool:
        """
        Check whether a line is a heading.

        Args:
            index: Which line.
            level: The level it must be, or 0 for any.

        Returns:
            True when it's a heading at that level.
        """

        heading = self.lines[index].heading
        return heading > 0 and (level == 0 or heading == level)

    def section(self) -> Line | None:
        """
        Find the heading the reader is under.

        Returns:
            The nearest heading at or before the reader, or None.
        """

        for index in range(self.position, -1, -1):
            if self.lines and self.lines[index].heading:
                return self.lines[index]
        return None

    def paragraph_text(self) -> str:
        """
        Get the whole paragraph the reader is in, for paragraph moves.

        Returns:
            Every line of the paragraph joined, or the heading's text.
        """

        if not self.lines:
            return ""
        line = self.lines[self.position]
        if line.heading:
            return line.spoken
        same = [each.text for each in self.lines if each.paragraph == line.paragraph]
        return " ".join(same)

    # ---------- keys ----------

    def handle_key(self, event: KeyEvent, screen: Screen) -> bool:
        """
        Do a reading key: move, then speak where the reader landed.

        Up and Down move a line. Primary (Command on macOS, Control
        elsewhere) plus Up and Down move a paragraph and read all of it.
        H and Shift plus H go to the next and previous heading, and 1 to
        6 (with Shift for previous) go to a heading at that level. Home
        and End, or Command plus Left and Right on macOS, go to the
        start and end. Space reads everything from here on with a start
        sound, and Space again stops with a stop sound, except in the
        first READ_GRACE seconds, when it's ignored. With nowhere to go, it plays the edge bonk and says
        "Top of document" or "Bottom of document".

        Args:
            event: The key.
            screen: The screen to speak and play sounds through.

        Returns:
            True when it was a reading key.
        """

        key = event.key
        if key == "space":
            if not event.repeat:
                self._toggle_reading(screen)
            return True

        if key in ("up", "down") and event.primary:
            down = key == "down"
            target = self.next_paragraph() if down else self.previous_paragraph()
            return self._go(target, screen, forward=down, whole_paragraph=True)
        if key == "down":
            return self._go(self.next_line(), screen, forward=True)
        if key == "up":
            return self._go(self.previous_line(), screen, forward=False)
        if key == "home" or (key == "left" and event.command):
            return self._go(0 if self.position > 0 else None, screen, forward=False)
        if key == "end" or (key == "right" and event.command):
            last = len(self.lines) - 1
            return self._go(
                last if self.position < last else None, screen, forward=True
            )

        if key == "h" or (key.isdigit() and int(key) in HEADING_LEVELS):
            level = 0 if key == "h" else int(key)
            if event.shift:
                target = self.previous_heading(level)
            else:
                target = self.next_heading(level)
            if target is None:
                self._no_heading(screen, level, before=event.shift)
                return True
            return self._go(target, screen, forward=not event.shift)
        return False

    def _go(
        self,
        target: int | None,
        screen: Screen,
        forward: bool,
        whole_paragraph: bool = False,
    ) -> bool:
        """
        Move to a line and speak it. When there's nowhere to go, bonk and
        say "Top of document" or "Bottom of document".

        Args:
            target: The line to move to, or None for nowhere.
            screen: The screen to speak and play sounds through.
            forward: True when moving toward the end of the document.
            whole_paragraph: Whether to read the whole paragraph instead
                of the one line.

        Returns:
            True, since the key was used either way.
        """

        self.reading = False
        if target is None:
            screen.app.sounds.play("ui.edge")
            screen.speak("Bottom of document" if forward else "Top of document")
            return True
        self.position = target
        if whole_paragraph:
            screen.speak(self.paragraph_text())
        else:
            screen.speak(self.lines[target].spoken)
        return True

    def _no_heading(self, screen: Screen, level: int, before: bool) -> None:
        """
        Bonk and say there's no heading that way.

        Args:
            screen: The screen to speak and play sounds through.
            level: The level asked for, or 0 for any.
            before: True when looking backward.
        """

        self.reading = False
        screen.app.sounds.play("ui.edge")
        which = "previous" if before else "next"
        if level:
            screen.speak(f"No {which} heading at level {Number(level)}")
        else:
            screen.speak(f"No {which} heading")

    def _toggle_reading(self, screen: Screen) -> None:
        """
        Start reading everything from here, or stop if already reading.

        Each line is queued as a function, so the reader moves onto a
        line at the moment it starts being spoken. Reading uses the
        game's own voice even in screen reader mode, because the game
        can't always tell when a screen reader finishes a sentence.
        Stopping with Space or Control leaves the reader on the line that
        was cut off. The start sound plays at once, since the voice can
        take a moment to be heard, and Space is ignored for READ_GRACE
        seconds so a second press doesn't stop it unheard.

        Args:
            screen: The screen to speak through.
        """

        speaker = screen.app.speaker
        if self.reading and speaker.busy:
            if self.clock() - self._started_at < READ_GRACE:
                return
            self.reading = False
            speaker.silence()
            screen.app.sounds.play("ui.reader.stop")
            return
        if not self.lines:
            screen.app.sounds.play("ui.edge")
            return
        self.reading = True
        self._started_at = self.clock()
        screen.app.sounds.play("ui.reader.start")
        for index in range(self.position, len(self.lines)):
            screen.speak(
                self._reach(index),
                interrupt=index == self.position,
                own_voice=True,
            )

    def _reach(self, index: int) -> Callable[[], str]:
        """
        Make the function that moves the reader to a line as it's spoken.

        Args:
            index: The line.

        Returns:
            A function that moves there and returns the line's words.
        """

        def arrive() -> str:
            """
            Move the reader here and say the line.

            Returns:
                What the line sounds like.
            """

            self.position = index
            return self.lines[index].spoken

        return arrive


class HelpReader(Screen):
    """
    A reading window for game help, rules and stories.

    It opens saying "Help window opened", the title and the first line,
    and Escape closes it, saying "Help window closed" before the screen
    underneath. F2 says the title, the heading the reader is under and
    which line it's on.
    """

    def __init__(self, title: str, blocks: list[Block]) -> None:
        """
        Make a help window.

        Args:
            title: What it's called, like "How to play".
            blocks: The document's paragraphs and headings, in order.
        """

        super().__init__(title)
        self.reader = TextReader(lines_from_blocks(blocks))
        self._just_opened = False

    @classmethod
    def from_file(cls, title: str, path: str | Path) -> HelpReader:
        """
        Make a help window from a Markdown file, parsed by help.py.

        Args:
            title: What it's called, like "How to play".
            path: The Markdown (.md) file to read.

        Returns:
            The new help window.

        Raises:
            ValueError: When the path isn't a Markdown file.
        """

        document = HelpDocument(Path(path))
        return cls(title, [Block(text, heading) for text, heading in document.content])

    @property
    def focus_name(self) -> str:
        """The line the reader is on, for the caption view."""
        line = self.reader.current
        return line.spoken if line else ""

    def on_pushed(self) -> None:
        """Remember to say "Help window opened" this once."""
        self._just_opened = True

    def announce(self, prefix: str = "") -> None:
        """
        Say the title and the line the reader is on.

        Args:
            prefix: Something to say first, like "Menu closed".
        """

        opened = "Help window opened" if self._just_opened else ""
        self._just_opened = False
        line = self.reader.current
        self.speak(joined(prefix, opened, self.title, line.spoken if line else "Blank"))

    def where_am_i(self) -> None:
        """Say the title, the heading the reader is under, and the line number."""
        reader = self.reader
        if not reader.lines:
            self.speak(joined(self.title, "Blank"))
            return
        section = reader.section()
        line_number = (
            f"Line {Number(reader.position + 1)} of {Number(len(reader.lines))}"
        )
        self.speak(joined(self.title, section.text if section else "", line_number))

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Close on Escape, otherwise pass reading keys to the reader.

        Args:
            event: The key.

        Returns:
            True when the key was used.
        """

        if event.key == "escape" and len(self.app.screens) > 1:
            if not event.repeat:
                self.app.pop(prefix="Help window closed")
            return True
        return self.reader.handle_key(event, self)
