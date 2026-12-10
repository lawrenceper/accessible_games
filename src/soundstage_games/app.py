"""
The App: the Engine that runs every Soundstage game.

The App owns pygame. It opens the window, runs the main loop, turns
pygame's key presses into framework KeyEvents, hands them to the screen
on top of the stack, pumps speech once per frame, and shuts everything
down cleanly. Nothing above this layer ever touches pygame.

A whole game's startup can be this short:

    app = App("Dice Game", artist="Lawrence", copyright="2026 Lawrence",
              license="MIT")
    app.run(MainMenu())

Headless mode, for tests: App(..., headless=True) uses SDL's dummy
video driver and a silent RecordingSpeaker. Tests can then call
press("down") to simulate keys and read app.speaker.history to check
exactly what a player would hear, with no window and no sound.
SDL's dummy audio driver stands in for a sound card, so app.mixer still
works, and app.mixer.history lists every sound played by name.

The App also owns the Mixer, a Synth that matches its sample rate, and
the sound registry, so games register sounds with app.sounds.register
(usually as recipes that use the Synth) and play them with
app.sounds.play. The registry makes every sound when the game starts.
"""

import os

import pygame

from .cache import SoundCache
from .keys import KeyEvent, translate
from .mixer import DEFAULT_SAMPLE_RATE, Mixer
from .sounds import SoundRegistry
from .speech import RecordingSpeaker, default_speaker
from .synth import Synth

WINDOW_SIZE = (640, 480)

# Played the moment a game has loaded, on every platform, so the player
# knows it's running even before the first words are spoken.
READY_SOUND = "ui.app.ready"


def ready_chime(synth, seed=0):
    """
    A soft rising two-note chime: a bell at 660 hertz, then one at 990
    (a musical fifth higher) 70 milliseconds later. It moves into the
    built-in sound library once that exists.
    """

    total = 0.3
    low = synth.bell(660, total, decay=18, brightness=0.2)
    high = synth.bell(990, total, decay=18, brightness=0.2)
    wave = synth.place(low, 0, total) + synth.place(high, 0.07, total) * 0.9
    return synth.finish(wave, 0.35)


class App:
    def __init__(
        self,
        title,
        artist="",
        copyright="",
        license="",
        speaker=None,
        headless=False,
        fps=60,
        sample_rate=DEFAULT_SAMPLE_RATE,
        cache_folder=None,
    ):
        """
        title, artist, copyright and license describe the game, which
        has its own license separate from the framework's.

        speaker can be any Speaker. If left out, it's default_speaker(),
        or a RecordingSpeaker in headless mode.

        sample_rate is how many samples a second the Mixer and Synth use.

        cache_folder is where made sounds are kept so the next start is
        quick, ~/.soundstage/cache if left out. Headless games don't use
        a cache unless given a folder, so tests never touch the real one.
        """

        self.title = title
        self.artist = artist
        self.copyright = copyright
        self.license = license
        self.headless = headless
        self.fps = fps

        if speaker is None:
            speaker = RecordingSpeaker() if headless else None
        self._speaker = speaker
        self.mixer = Mixer(sample_rate)
        self.synth = Synth(sample_rate)
        cache = None
        if cache_folder is not None or not headless:
            cache = SoundCache(cache_folder)
        self.sounds = SoundRegistry(self.mixer, self.synth, cache, game_name=title)
        self.sounds.register(
            READY_SOUND,
            ready_chime,
            caption="Game ready",
            description="A soft rising chime that plays when the game has loaded.",
            bus="ui",
            builtin=True,
        )

        self.screens = []
        self.running = False
        self._started = False
        self._clock = None

    # ---------- the screen stack ----------

    @property
    def top(self):
        """The screen on top of the stack, or None if it's empty."""
        return self.screens[-1] if self.screens else None

    def push(self, screen):
        """Put a screen on top and announce it."""
        screen.app = self
        self.screens.append(screen)
        screen.on_pushed()
        screen.announce()

    def pop(self):
        """
        Take the top screen off and re-announce the one underneath.
        Popping the last screen ends the game.
        """

        if not self.screens:
            return None

        screen = self.screens.pop()
        screen.on_popped()
        if self.top is None:
            self.quit()
        else:
            self.top.announce()
        return screen

    # ---------- speech ----------

    @property
    def speaker(self):
        # Speech starts lazily, after the window exists, because on
        # macOS it's happiest starting once pygame is up.
        if self._speaker is None:
            self._speaker = default_speaker()
        return self._speaker

    # ---------- keys ----------

    def press(self, key, text="", **modifiers):
        """
        Simulate a key press, as if the player typed it. Mostly for
        tests, like app.press("down") or app.press("s", control=True).
        """

        self.handle_key(KeyEvent(key, text, **modifiers))

    def handle_key(self, event):
        """
        Send a KeyEvent through the framework.

        Control on its own silences speech from anywhere, like a real
        screen reader. Everything else goes to the top screen.
        """

        if event.key == "control":
            self.speaker.silence()
            return
        if self.top is not None:
            self.top.handle_key(event)

    # ---------- running ----------

    def start(self):
        """Open the window and get pygame ready. run() calls this for you."""
        if self._started:
            return

        if self.headless:
            os.environ["SDL_VIDEODRIVER"] = "dummy"
            os.environ["SDL_AUDIODRIVER"] = "dummy"

        pygame.display.init()
        pygame.display.set_mode(WINDOW_SIZE)
        pygame.display.set_caption(self.title)
        self.mixer.start()
        self.sounds.load_all()
        self._clock = pygame.time.Clock()
        self._started = True
        self.running = True

    def step(self, seconds):
        """
        Run one frame: read pygame events, pump speech, slide any volume
        or pan glides along, and update the top screen. Tests can call this directly to move time forward.
        """

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.quit()
            elif event.type == pygame.KEYDOWN:
                key_event = translate(event.key, event.mod, event.unicode)
                if key_event is not None:
                    self.handle_key(key_event)

        self.speaker.pump()
        self.mixer.update(seconds)
        if self.top is not None:
            self.top.update(seconds)

    def run(self, first_screen=None):
        """
        Start the game and keep it going until it quits. The ready chime
        plays first, then the first screen, if given, is pushed and
        announced right away.
        """

        self.start()
        try:
            self.sounds.play(READY_SOUND)
            if first_screen is not None:
                self.push(first_screen)
            while self.running:
                seconds = self._clock.tick(self.fps) / 1000
                self.step(seconds)
        finally:
            self.shutdown()

    def quit(self):
        """Ask the main loop to stop after this frame."""
        self.running = False

    def shutdown(self):
        """Stop speech and sound and close pygame. Safe to call more than once."""
        self.mixer.shutdown()
        if self._speaker is not None:
            self._speaker.shutdown()
        if self._started:
            pygame.quit()
            self._started = False
        self.running = False
