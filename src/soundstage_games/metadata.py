"""
Game info: the license and content notes every game passes to its App.

Every game built on Soundstage Games has its own copyright and license,
separate from the framework's MIT license. A game passes them to its
App next to its title, artist and copyright:

    app = App(
        "Night Runner",
        artist="Example Studio",
        copyright="2026 Example Studio",
        license=License.MIT,
        content_notes=[ContentNote.SCARY_SOUNDS, ContentNote.BEING_CHASED],
    )

A game with nothing to declare says so on purpose, with
content_notes=ContentNote.NONE. Leaving content notes out raises
MissingContentNotesError when the game runs, so no game starts without
telling parents what's in it.

A license that isn't on the list can be a CustomLicense, like
CustomLicense("EUPL-1.2", "European Union Public Licence 1.2").

Content notes are the developer's own description, not a formal rating
like ESRB or PEGI, so they never use letters or symbols that look like
one.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class CustomLicense:
    """
    A license that isn't in License, with its own code and spoken name.

    The code goes in a recording's file tags, so use the license's SPDX
    code if it has one, or one starting with "LicenseRef-" if it doesn't.
    """

    code: str
    spoken: str

    def __post_init__(self) -> None:
        """
        Make sure both the code and the spoken name are real text.

        Raises:
            TypeError: If either isn't text.
            ValueError: If either is blank.
        """

        for name in ("code", "spoken"):
            value = getattr(self, name)
            if not isinstance(value, str):
                raise TypeError(f"a CustomLicense's {name} must be text")
            if not value.strip():
                raise ValueError(f"a CustomLicense's {name} can't be blank")

    def __str__(self) -> str:
        """The friendly name, for speaking."""
        return self.spoken


class License(Enum):
    """
    The license a game is shared under.

    Each one has an SPDX code, the standard short name that goes in a
    recording's file tags, and a friendly name that's spoken.
    """

    MIT = ("MIT", "MIT License")
    APACHE_2 = ("Apache-2.0", "Apache License 2.0")
    BSD_2_CLAUSE = ("BSD-2-Clause", "BSD 2-Clause License")
    BSD_3_CLAUSE = ("BSD-3-Clause", "BSD 3-Clause License")
    GPL_2_OR_LATER = (
        "GPL-2.0-or-later",
        "GNU General Public License, version 2 or later",
    )
    GPL_3_ONLY = ("GPL-3.0-only", "GNU General Public License, version 3 only")
    GPL_3_OR_LATER = (
        "GPL-3.0-or-later",
        "GNU General Public License, version 3 or later",
    )
    LGPL_3_OR_LATER = (
        "LGPL-3.0-or-later",
        "GNU Lesser General Public License, version 3 or later",
    )
    AGPL_3_OR_LATER = (
        "AGPL-3.0-or-later",
        "GNU Affero General Public License, version 3 or later",
    )
    MPL_2 = ("MPL-2.0", "Mozilla Public License 2.0")
    ISC = ("ISC", "ISC License")
    ZLIB = ("Zlib", "zlib License")
    UNLICENSE = ("Unlicense", "The Unlicense")
    CC0 = ("CC0-1.0", "Creative Commons Zero 1.0")
    # SPDX sets "LicenseRef-" aside for licenses that aren't on its list.
    PROPRIETARY = ("LicenseRef-Proprietary", "Proprietary license")

    def __init__(self, code: str, spoken: str) -> None:
        """
        Keep a license's code and friendly name.

        Args:
            code: The SPDX code, like "MIT".
            spoken: The friendly name, like "MIT License".
        """

        self.code = code
        self.spoken = spoken

    def __str__(self) -> str:
        """The friendly name, for speaking."""
        return self.spoken


class ContentNote(Enum):
    """
    One kind of content a parent might want to know about.

    The set is fixed, so a note means the same thing in every game.
    NONE says on purpose that a game has nothing to declare.
    """

    NONE = "none"
    SCARY_SOUNDS = "scary sounds, like screams"
    SUDDEN_LOUD_SOUNDS = "sudden loud sounds, like gunshots and explosions"
    FLASHING_LIGHTS = (
        "flashing lights, like strobe lights, that could cause seizures"
    )
    BEING_CHASED = "being chased"
    CARTOON_VIOLENCE = "cartoon violence"
    REALISTIC_VIOLENCE = "realistic violence"
    STRONG_LANGUAGE = "strong language, like swearing or hateful words"
    SAD_THEMES = "sad or upsetting themes"
    GAMBLING_THEMES = "gambling themes, with no real money"
    REAL_MONEY_GAMBLING = "gambling with real money or prizes"
    ADULT_CONTENT = "adult content, not suitable for children"
    ONLINE_FEATURES = "online features, like chat or playing with other people"
    ADVERTISEMENTS = "advertisements, like spoken ads between levels"
    IN_GAME_PURCHASES = "in-game purchases that cost real money"

    def __str__(self) -> str:
        """The note in words, for speaking."""
        return self.value


class MissingContentNotesError(Exception):
    """Raised when a game runs without declaring its content notes."""

    def __init__(self, title: str) -> None:
        """
        Make the error, with a message that says how to fix it.

        Args:
            title: The game's title.
        """

        super().__init__(
            f"{title} didn't declare its content notes. Pass content_notes "
            "to App, like App(..., content_notes=[ContentNote.SCARY_SOUNDS]), "
            "or App(..., content_notes=ContentNote.NONE) if the game has "
            "nothing to declare."
        )


def check_license(
    license: License | CustomLicense | None,
) -> License | CustomLicense | None:
    """
    Make sure a game's license is a License or a CustomLicense, or None
    if it isn't given.

    Args:
        license: What the game passed.

    Returns:
        The same license.

    Raises:
        TypeError: If it's anything else, like the text "MIT".
    """

    if license is None or isinstance(license, (License, CustomLicense)):
        return license
    raise TypeError(
        "license must be a License, like license=License.MIT, or a "
        f"CustomLicense(code, spoken), not {license!r}"
    )


def check_content_notes(
    notes: ContentNote | Iterable[ContentNote] | None,
) -> tuple[ContentNote, ...] | None:
    """
    Make sure a game's content notes are real ContentNotes, and tidy
    them up.

    Args:
        notes: One ContentNote, a list of them, ContentNote.NONE, or
            None if the game left them out.

    Returns:
        The notes in the order given, without repeats. ContentNote.NONE
        gives an empty tuple, and None stays None, so App.run can tell a
        game that left them out from one with nothing to declare.

    Raises:
        TypeError: If a note isn't a ContentNote.
        ValueError: If the list is empty, or mixes NONE with other notes.
    """

    if notes is None:
        return None
    if isinstance(notes, ContentNote):
        notes = [notes]
    if isinstance(notes, str) or not isinstance(notes, Iterable):
        raise TypeError(
            f"content notes must be ContentNotes, like "
            f"ContentNote.SCARY_SOUNDS, not {notes!r}"
        )

    tidy: list[ContentNote] = []
    for note in notes:
        if not isinstance(note, ContentNote):
            raise TypeError(
                f"content notes must be ContentNotes, like "
                f"ContentNote.SCARY_SOUNDS, not {note!r}"
            )
        if note not in tidy:
            tidy.append(note)

    if not tidy:
        raise ValueError(
            "content notes can't be an empty list. Use ContentNote.NONE "
            "if the game has nothing to declare."
        )
    if ContentNote.NONE in tidy:
        if len(tidy) > 1:
            raise ValueError(
                "ContentNote.NONE can't be mixed with other content notes."
            )
        return ()
    return tuple(tidy)


def describe_notes(notes: tuple[ContentNote, ...] | None, detail: str = "") -> str:
    """
    Say a game's content notes in one sentence.

    Args:
        notes: The checked notes, from check_content_notes.
        detail: The game's optional sentence of detail.

    Returns:
        Something like "Content notes: scary sounds, like screams; being
        chased.", or "Content notes: none." Empty if the notes were left
        out.
    """

    if notes is None:
        return ""
    listed = "; ".join(str(note) for note in notes) or "none"
    sentence = f"Content notes: {listed}."
    detail = detail.strip()
    if detail:
        sentence = f"{sentence} {detail}"
    return sentence
