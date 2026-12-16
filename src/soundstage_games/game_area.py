"""
The GameArea: the screen where the actual game happens.

Menus and dialogs handle their own keys. A GameArea hands every key
straight to the game instead, along with a frame-by-frame update, so
the game can do anything: move a player, fire, turn, run a clock.

A game can pass functions in:

    def key(event):
        if event.key == "up":
            player.step_forward()

    area = GameArea("Forest", on_key=key, on_update=tick)

or make its own kind of GameArea and fill in the methods:

    class Forest(GameArea):
        def on_key(self, event):
            ...
        def on_update(self, seconds):
            ...

What the game gets:

    on_key(event) for every key press, including repeats of a held key
    (event.repeat is True for those), and on_key_up(key) when any key
    comes back up. is_held(key) says whether a key is down right now,
    which suits movement: "while the up arrow is held, keep walking".

    on_update(seconds) every frame, with the seconds since the last
    one. Turn-based games can ignore it.

    speak, play and play_at, so the game logic stays short. play_at
    puts a sound at a spot in the world, placed for the player's ears
    (see positional.py). area.listener is where the player stands and
    which way they face.

    after(seconds, callback) for game timers, footsteps(surface) for
    the player's footsteps (see footsteps.py).

    set_zone(name) moves the player into a zone with a built-in ambience,
    like "forest" or "mansion": its sound crossfades in, its name is
    spoken, and footsteps made with footsteps() and no surface follow
    its ground (see ambience.py).

    track(name, x, y, priority) names a thing for mono assist, like
    "obstacle", and play_at(..., callout=name, priority=...) names a
    sound's source. While the player has mono assist on, area.mono
    calls named things out, chimes and pings its sonar (see
    mono_assist.py). F2 says what's around, then the area's title.

Escape and pausing: by default, Escape pauses the game and opens a
pause menu with Resume, Settings and Quit. While paused, on_update, game timers
and footsteps stop, and every sound on the effects, ambience and music
buses pauses where it is, then carries on when the game resumes. Menu
sounds still play. Pressing Escape again in the pause menu quits, so a
double press of Escape still means exit, but a single bump never ends
the game. Games can add their own pause menu items, like Save Game,
with add_pause_item. escape="exit" makes Escape quit at once instead,
and escape="game" hands Escape to on_key like any other key.

Anything else covering the GameArea, like an inventory menu the game
pushes, pauses it the same way.

Keys and pausing: the game only hears a key come up if it heard that
key go down, so the Enter that picks Resume never reaches the game.
If a key the game was holding, like an arrow for walking, comes up
while the game is paused, the game hears on_key_up for it as soon as it
resumes, so nothing keeps walking on its own.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from .accessible_object import Menu, MenuItem
from .ambience import CROSSFADE, AmbiencePlayer
from .app import Timer, Timers
from .footsteps import Footsteps
from .mono_assist import DEFAULT_FALLBACK_DISTANCE, MonoAssist, NamedSource
from .positional import DEFAULT_HEARING_DISTANCE, Listener, PositionalSound
from .screens import Screen

if TYPE_CHECKING:
    from .keys import KeyEvent
    from .mixer import Handle

# The buses that pause along with the game. The ui bus keeps playing,
# so the pause menu still has its sounds.
GAME_BUSES = ("effects", "footsteps", "ambience", "music")

ESCAPE_CHOICES = ("pause", "exit", "game")


class PauseMenu(Menu):
    """
    The menu Escape opens in a GameArea. Escape in here quits the game,
    so pressing Escape twice still means exit. Left Arrow does nothing,
    so it can't resume the game by accident.
    """

    def __init__(self, area: GameArea) -> None:
        """
        Make the pause menu for a GameArea.

        Args:
            area: The GameArea it pauses.
        """

        super().__init__("Pause")
        self.area = area

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Quit on Escape and ignore Left Arrow, otherwise act like a menu.

        Args:
            event: The key pressed.

        Returns:
            True if the menu used the key.
        """

        if event.key == "escape":
            if not event.repeat:
                self.area.quit_game()
            return True
        if event.key == "left" and not event.primary:
            return False
        return super().handle_key(event)


class GameArea(Screen):
    """
    The screen where the game itself is played. See the top of this file.
    """

    def __init__(
        self,
        title: str,
        on_key: Callable[[KeyEvent], None] | None = None,
        on_key_up: Callable[[str], None] | None = None,
        on_update: Callable[[float], None] | None = None,
        escape: str = "pause",
        hearing_distance: float = DEFAULT_HEARING_DISTANCE,
        warning_times: dict[str, float] | None = None,
        fallback_distance: float = DEFAULT_FALLBACK_DISTANCE,
    ) -> None:
        """
        Make a game area.

        Args:
            title: Its name, spoken when it opens, like "Forest".
            on_key: A function called with each KeyEvent, or None.
            on_key_up: A function called with each key's name as it
                comes up, or None.
            on_update: A function called every frame with the seconds
                since the last one, or None.
            escape: What Escape does: "pause" opens the pause menu,
                "exit" leaves the game at once, and "game" passes it to
                on_key like any other key.
            hearing_distance: How far away positional sounds fade out
                completely, in the game's own units.
            warning_times: Seconds before contact that mono assist
                calls things out, for the player's "slow", "medium" and
                "fast" warning settings, or None for 4, 2.5 and 1.25.
            fallback_distance: Mono assist calls out anything this
                close, even if the player isn't getting closer.

        Raises:
            ValueError: For an unknown escape choice.
        """

        if escape not in ESCAPE_CHOICES:
            raise ValueError(f"escape must be one of {ESCAPE_CHOICES}, not {escape!r}")
        super().__init__(title)
        self._on_key = on_key
        self._on_key_up = on_key_up
        self._on_update = on_update
        self.escape = escape
        self.hearing_distance = hearing_distance
        self.listener = Listener()
        self.mono = MonoAssist(self, warning_times, fallback_distance)
        self.ambience = AmbiencePlayer(self)
        self.timers = Timers()
        self.paused = False
        self._pause_items: list[MenuItem] = []
        self._positional: list[PositionalSound] = []
        self._handles: list[Handle] = []
        self._paused_handles: list[Handle] = []
        self._footsteps: list[Footsteps] = []
        # Keys the game heard go down and hasn't yet heard come up.
        self._keys_down: set[str] = set()

    # ---------- for games to fill in ----------

    def on_key(self, event: KeyEvent) -> None:
        """
        A key was pressed. Calls the on_key function, if one was given.
        Games that make their own GameArea can fill this in instead.

        Args:
            event: The key pressed.
        """

        if self._on_key is not None:
            self._on_key(event)

    def on_key_up(self, key: str) -> None:
        """
        A key came back up. Calls the on_key_up function, if given.

        Args:
            key: The name of the key that came up.
        """

        if self._on_key_up is not None:
            self._on_key_up(key)

    def on_update(self, seconds: float) -> None:
        """
        A frame went by. Calls the on_update function, if given.

        Args:
            seconds: The seconds since the last frame.
        """

        if self._on_update is not None:
            self._on_update(seconds)

    # ---------- helpers for games ----------

    def is_held(self, key: str) -> bool:
        """
        Check whether a key is down right now.

        Args:
            key: The key's name, like "up".

        Returns:
            True while it's held.
        """

        return key in self.app.held_keys

    def play(
        self,
        name: str,
        pan: float = 0.0,
        volume: float = 1.0,
        loop: bool = False,
        fade_in: float = 0.0,
    ) -> Handle:
        """
        Play a registered sound, not placed anywhere in particular. The
        GameArea stops it when the game closes.

        Args:
            name: The sound's name, like "door.open".
            pan: -1 for left, 0 for centre, 1 for right.
            volume: Multiplies the registered volume.
            loop: Whether to keep playing until stopped.
            fade_in: Seconds to fade in over.

        Returns:
            The sound's Handle.
        """

        handle = self.app.sounds.play(
            name, pan=pan, volume=volume, loop=loop, fade_in=fade_in
        )
        self._handles.append(handle)
        return handle

    def play_at(
        self,
        name: str,
        x: float,
        y: float,
        volume: float = 1.0,
        loop: bool = False,
        fade_in: float = 0.0,
        callout: str | None = None,
        priority: int = 3,
    ) -> PositionalSound:
        """
        Play a registered sound at a spot in the world. Its pan, volume
        and muffling follow the listener and the sound as they move.

        Args:
            name: The sound's name.
            x: Where it is, east.
            y: Where it is, north.
            volume: Multiplies the registered volume.
            loop: Whether to keep playing until stopped.
            fade_in: Seconds to fade in over.
            callout: A short name for mono assist to call it out by,
                like "monster", or None to leave it unnamed. It's
                watched while the sound plays.
            priority: How serious it is for mono assist, from 1 to 5.

        Returns:
            The PositionalSound, to move or stop it later.
        """

        sound = self.app.sounds.play_at(
            name,
            self.listener,
            x,
            y,
            volume=volume,
            loop=loop,
            fade_in=fade_in,
            hearing_distance=self.hearing_distance,
        )
        if callout is not None:
            sound.source = self.track(callout, x, y, priority)
        self._positional.append(sound)
        return sound

    def track(self, name: str, x: float, y: float, priority: int = 3) -> NamedSource:
        """
        Name a thing for mono assist, like an obstacle the game plays
        short pings for. Move it with move_to and call remove when it's
        gone.

        Args:
            name: What it's called out as, short, like "obstacle".
            x: Where it is, east.
            y: Where it is, north.
            priority: How serious it is, from 1 to 5. 5 is spoken first
                and gets the sonar.

        Returns:
            The NamedSource.
        """

        return self.mono.track(name, x, y, priority)

    def after(
        self, seconds: float, callback: Callable[[], None], after_speech: bool = False
    ) -> Timer:
        """
        Call callback once, seconds from now, counting only time the game
        isn't paused. Returns the Timer, which can be cancelled.

        Args:
            seconds: How long to wait.
            callback: The function to call, taking nothing.
            after_speech: True to start counting only once speech has
                finished.

        Returns:
            The new Timer.
        """

        return self.timers.add(seconds, callback, after_speech)

    def footsteps(
        self,
        surface: str | None = None,
        on_step: Callable[[], None] | None = None,
        volume: float = 1.0,
    ) -> Footsteps:
        """
        Make footsteps that this GameArea keeps on time, and pauses with
        the game. With no surface, they follow the zone's ground (see
        set_zone), on gravel until there's a zone. With a surface, they
        stay on that ground whatever the zone.

        Args:
            surface: The ground to keep to, like "grass", or None to
                follow the zone.
            on_step: An optional function called each time a foot lands.
            volume: How loud the steps are, from 0 to 1.

        Returns:
            The Footsteps.
        """

        steps = Footsteps(self.app.sounds, surface or "gravel", on_step, volume)
        if surface is None:
            steps.follow(self.ambience.zone)
        self._footsteps.append(steps)
        return steps

    def all_footsteps(self) -> list[Footsteps]:
        """
        Every Footsteps this GameArea keeps on time.

        Returns:
            A list of them, in the order they were made.
        """

        return list(self._footsteps)

    def zone_footsteps(self) -> list[Footsteps]:
        """
        Every Footsteps of this area that follows the zone.

        Returns:
            The Footsteps.
        """

        return [steps for steps in self._footsteps if steps.following]

    def set_zone(
        self, name: str | None, announce: bool = True, fade: float = CROSSFADE
    ) -> None:
        """
        Move the player into a zone with a built-in ambience, like
        "forest", "rainy city" or "mansion". Its sound crossfades in,
        its name is spoken, and footsteps that follow the zone switch to
        its ground. Setting the same zone again does nothing.

        Args:
            name: The ambience's name (see ambience.AMBIENCES), or None
                for silence.
            announce: Whether to say the zone's name.
            fade: Seconds to crossfade over.
        """

        self.ambience.set_zone(name, announce, fade)

    @property
    def zone(self) -> str | None:
        """The name of the zone the player is in, or None."""
        return self.ambience.zone.name if self.ambience.zone else None

    def add_pause_item(
        self,
        name: str,
        on_activate: Callable[[MenuItem], None] | None = None,
        hint: str = "",
    ) -> None:
        """
        Add a game's own item to the pause menu, like Save Game. Game
        items come between Resume and Settings.

        Args:
            name: The item's name.
            on_activate: The function called with the item when chosen.
            hint: How to use it, spoken after a pause.
        """

        self._pause_items.append(MenuItem(name, on_activate, hint))

    # ---------- pausing and quitting ----------

    def pause(self) -> None:
        """Open the pause menu."""
        menu = PauseMenu(self)
        menu.add_item("Resume", lambda item: self.app.pop())
        for item in self._pause_items:
            if item.parent is not None:
                item.parent.remove_child(item)
            menu.add_child(item)
        menu.add_item("Settings", lambda item: self.app.open_settings())
        quit_name = (
            "Quit to main menu" if self.app.screens[0] is not self else "Quit game"
        )
        menu.add_item(quit_name, lambda item: self.quit_game())
        self.app.push(menu)

    def where_am_i(self) -> None:
        """
        Answer F2. With mono assist on, say everything in range with its
        direction first, like "obstacle behind Forest", or "nothing in
        view Forest". Otherwise just say the title.
        """

        if self.mono.on:
            self.speak(f"{self.mono.where_am_i()} {self.title}")
        else:
            self.speak(self.title)

    def quit_game(self) -> None:
        """Leave the game, closing anything on top of it too."""
        self.app.pop_through(self)

    # ---------- the Screen side ----------

    def handle_key(self, event: KeyEvent) -> bool:
        """
        Pass the key to the game, except Escape, which pauses or exits
        unless the game asked to handle it itself.

        Args:
            event: The key pressed.

        Returns:
            True, since a GameArea takes every key.
        """

        if event.key == "escape" and self.escape != "game":
            if not event.repeat:
                if self.escape == "pause":
                    self.pause()
                else:
                    self.quit_game()
            return True
        if not event.repeat:
            self._keys_down.add(event.key)
        self.on_key(event)
        return True

    def key_up(self, key: str) -> None:
        """
        Pass a key coming up to the game, if the game heard it go down.

        Args:
            key: The name of the key that came up.
        """

        if key in self._keys_down:
            self._keys_down.discard(key)
            self.on_key_up(key)

    def update(self, seconds: float) -> None:
        """
        Run one frame of the game: timers, footsteps, the game's own
        update, then move every positional sound to match.

        Args:
            seconds: The seconds since the last frame.
        """

        self.timers.update(seconds, self.app.is_speaking)
        self.ambience.update(seconds)
        for steps in self._footsteps:
            steps.update(seconds)
        self.on_update(seconds)
        playing = []
        for sound in self._positional:
            if sound.is_playing:
                playing.append(sound)
            elif sound.source is not None:
                sound.source.remove()
        self._positional = playing
        for sound in self._positional:
            sound.update()
        self.mono.update(seconds)
        self._handles = [handle for handle in self._handles if handle.is_playing]

    def on_covered(self) -> None:
        """Something opened on top, so pause the game's sounds."""
        self.paused = True
        self._paused_handles += self.app.mixer.pause_buses(GAME_BUSES)

    def on_uncovered(self) -> None:
        """Back on top, so carry on the game's sounds, and tell the game
        about any held keys that came up while it was paused."""
        self.paused = False
        for handle in self._paused_handles:
            handle.resume()
        self._paused_handles.clear()
        for key in sorted(self._keys_down - self.app.held_keys):
            self._keys_down.discard(key)
            self.on_key_up(key)

    def on_popped(self) -> None:
        """
        The game closed, so stop its sounds, footsteps and timers. Sounds
        paused by the pause menu are stopped too, never resumed, even
        ones the game played straight through the mixer, like a looping
        engine, so quitting can't bring them back.
        """
        self.paused = False
        self._keys_down.clear()
        self.timers.cancel_all()
        for steps in self._footsteps:
            steps.stop()
        for sound in self._positional:
            sound.stop()
        for source in self.mono.sources:
            source.remove()
        self.mono.reset()
        self.ambience.stop()
        for handle in self._handles:
            handle.stop()
        for handle in self._paused_handles:
            handle.stop()
        self._positional.clear()
        self._handles.clear()
        self._paused_handles.clear()
