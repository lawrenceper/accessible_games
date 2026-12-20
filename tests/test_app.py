"""Tests for the App engine and the screen stack, all headless."""

import sys
import time
import warnings

import pygame
import pytest

from soundstage_games import App, ContentNote, Screen
from soundstage_games.app import macos_run_loop, wait_in_run_loop


class CountingScreen(Screen):
    """A screen that speaks a number and changes it with up and down."""

    def __init__(self, title="Counter"):
        super().__init__(title)
        self.count = 0
        self.seconds = 0.0

    def handle_key(self, event):
        if event.key in ("up", "down"):
            self.count += 1 if event.key == "up" else -1
            self.speak(str(self.count))
            return True
        return super().handle_key(event)

    def update(self, seconds):
        self.seconds += seconds


@pytest.fixture
def app():
    game = App(
        "Test Game",
        artist="Tester",
        headless=True,
        content_notes=ContentNote.NONE,
    )
    yield game
    game.shutdown()


def test_game_info_is_kept(app):
    assert app.title == "Test Game"
    assert app.artist == "Tester"


def test_pushing_a_screen_speaks_its_title(app):
    app.push(Screen("Main menu"))
    assert app.speaker.history == ["Main menu"]


def test_only_the_top_screen_hears_keys(app):
    bottom = CountingScreen("Bottom")
    top = CountingScreen("Top")
    app.push(bottom)
    app.push(top)
    app.press("up")
    assert top.count == 1
    assert bottom.count == 0


def test_escape_pops_and_reannounces_the_screen_underneath(app):
    app.push(Screen("Main menu"))
    app.push(Screen("Options"))
    app.press("escape")
    assert [screen.title for screen in app.screens] == ["Main menu"]
    assert app.speaker.last == "Main menu"


def test_escape_on_the_last_screen_does_nothing(app):
    app.push(Screen("Main menu"))
    app.running = True
    app.press("escape")
    assert len(app.screens) == 1
    assert app.running


def test_popping_the_last_screen_quits(app):
    app.push(Screen("Main menu"))
    app.running = True
    app.pop()
    assert not app.running


def test_control_silences_speech(app):
    app.push(Screen("Main menu"))
    before = app.speaker.silence_count
    app.press("control")
    assert app.speaker.silence_count == before + 1


def test_new_speech_interrupts_old_speech(app):
    app.push(CountingScreen())
    before = app.speaker.silence_count
    app.press("down")
    app.press("down")
    assert app.speaker.history[-2:] == ["-1", "-2"]
    assert app.speaker.silence_count == before + 2


def test_step_reads_real_pygame_key_events(app):
    app.start()
    screen = CountingScreen()
    app.push(screen)

    pygame.event.post(
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP, mod=0, unicode="")
    )
    app.step(0.016)

    assert screen.count == 1
    assert app.speaker.last == "1"
    assert screen.seconds == pytest.approx(0.016)


def test_window_close_quits(app):
    app.start()
    app.push(Screen("Main menu"))
    pygame.event.post(pygame.event.Event(pygame.QUIT))
    app.step(0.016)
    assert not app.running


def test_sounds_are_made_before_the_window_opens(app):
    windows_seen = []

    def blip(synth, seed):
        windows_seen.append(pygame.display.get_init())
        return synth.finish(synth.tone(440, 0.05), 0.3)

    app.sounds.register("blip", blip)
    app.start()
    assert windows_seen == [False]
    assert pygame.display.get_surface() is not None


def test_the_window_is_painted_black_when_it_opens(app):
    app.start()
    surface = pygame.display.get_surface()
    assert surface.get_at((0, 0))[:3] == (0, 0, 0)
    assert surface.get_at((surface.get_width() - 1, surface.get_height() - 1))[:3] == (
        0,
        0,
        0,
    )


def test_the_window_is_repainted_when_the_desktop_asks(app):
    app.start()
    surface = pygame.display.get_surface()
    surface.fill((255, 255, 255))
    pygame.event.post(pygame.event.Event(pygame.WINDOWEXPOSED))
    app.step(0.016)
    assert surface.get_at((0, 0))[:3] == (0, 0, 0)
    assert app.running


@pytest.mark.filterwarnings("ignore:.*MainMenu")
def test_run_pushes_the_first_screen_and_shuts_down(app):
    class QuitAtOnce(Screen):
        def update(self, seconds):
            self.app.quit()

    app.run(QuitAtOnce("Quick game"))
    assert app.speaker.history == ["Quick game"]
    assert not pygame.display.get_init()


@pytest.mark.parametrize("control_key", [pygame.K_LCTRL, pygame.K_RCTRL])
def test_either_control_key_silences_speech(app, control_key):
    app.start()
    app.push(Screen("Main menu"))
    before = app.speaker.silence_count
    pygame.event.post(
        pygame.event.Event(
            pygame.KEYDOWN, key=control_key, mod=pygame.KMOD_CTRL, unicode=""
        )
    )
    app.step(0.016)
    assert app.speaker.silence_count == before + 1


class QuitsAtOnce(Screen):
    def on_pushed(self):
        self.app.quit()


@pytest.mark.filterwarnings("ignore:.*MainMenu")
def test_run_plays_the_ready_chime_before_speaking():
    game = App("Chime Test", headless=True, content_notes=ContentNote.NONE)
    game.run(QuitsAtOnce("Hello"))
    assert game.mixer.history == ["ui.app.ready"]
    assert game.speaker.history == ["Hello"]


# ---------- waiting for each frame ----------


def test_frames_take_about_a_sixtieth_of_a_second(app):
    # Busy machines, like GitHub's shared ones, can be slow at random, so this
    # test reports its timings and warns when they're off instead of failing.
    # Run pytest with -s to see the printed timings every time.
    app.start()
    app._wait_for_next_frame()
    began = time.monotonic()
    seconds = [app._wait_for_next_frame() for _ in range(10)]
    elapsed = time.monotonic() - began
    expected = 10 / 60
    report = (
        f"10 frames took {elapsed:.3f} seconds (expected about {expected:.3f}); "
        f"the frames reported {sum(seconds):.3f} seconds in total"
    )
    print(report)
    if abs(elapsed - expected) > 0.08 or abs(sum(seconds) - elapsed) > 0.03:
        warnings.warn(f"Frame timing was off: {report}", stacklevel=1)
    assert all(second >= 0 for second in seconds)


@pytest.mark.skipif(sys.platform != "darwin", reason="the run loop is macOS only")
def test_macos_waits_in_the_run_loop(app):
    app.start()
    assert app._run_loop is not None
    began = time.monotonic()
    wait_in_run_loop(app._run_loop, began + 0.05)
    assert time.monotonic() - began >= 0.05


@pytest.mark.skipif(sys.platform == "darwin", reason="other systems have no run loop")
def test_other_systems_use_pygames_clock():
    assert macos_run_loop() is None


# ---------- timers ----------


def test_a_timer_calls_its_function_once_its_time_is_up(app):
    app.start()
    rang = []
    app.after(0.5, lambda: rang.append("ring"))
    app.step(0.3)
    assert rang == []
    app.step(0.3)
    assert rang == ["ring"]
    app.step(1.0)
    assert rang == ["ring"]


def test_a_cancelled_timer_never_calls_its_function(app):
    app.start()
    rang = []
    timer = app.after(0.5, lambda: rang.append("ring"))
    app.step(0.3)
    timer.cancel()
    timer.cancel()
    app.step(1.0)
    assert rang == []
    assert not timer.waiting


def test_finished_and_cancelled_timers_are_dropped(app):
    app.start()
    app.after(0.1, lambda: None)
    app.after(5.0, lambda: None).cancel()
    app.step(0.2)
    assert app.timers._timers == []


def test_a_timer_made_by_a_timer_starts_on_the_next_frame(app):
    app.start()
    rang = []

    def first():
        rang.append("first")
        app.after(0.0, lambda: rang.append("second"))

    app.after(0.1, first)
    app.step(0.2)
    assert rang == ["first"]
    app.step(0.016)
    assert rang == ["first", "second"]


def test_timers_work_without_frames_through_update_timers(app):
    rang = []
    app.after(1.0, lambda: rang.append("ring"))
    app.update_timers(1.0)
    assert rang == ["ring"]


def test_pop_says_a_prefix_before_the_screen_underneath(app):
    app.push(Screen("Main"))
    app.push(Screen("Options"))
    app.pop("Menu closed")
    assert app.speaker.last == "Menu closed. Main"


# ---------- key repeat ----------


class RecordingScreen(Screen):
    """Remembers every key event and release it gets."""

    def __init__(self):
        super().__init__("Recorder")
        self.events = []
        self.released = []

    def handle_key(self, event):
        self.events.append(event)
        return True

    def key_released(self, key):
        self.released.append(key)


def test_holding_a_key_repeats_it(app):
    app.start()
    screen = RecordingScreen()
    app.push(screen)
    app.hold("down")
    app.step(0.5)
    app.step(0.5)
    app.step(0.25)
    assert [event.repeat for event in screen.events] == [False, True, True]
    app.release("down")
    app.step(5.0)
    assert len(screen.events) == 3
    assert screen.released == ["down"]


def test_a_quick_press_never_repeats(app):
    app.start()
    screen = RecordingScreen()
    app.push(screen)
    app.press("down")
    app.step(5.0)
    assert len(screen.events) == 1


def test_real_pygame_key_up_stops_the_repeat(app):
    app.start()
    screen = RecordingScreen()
    app.push(screen)
    pygame.event.post(
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, mod=0, unicode="")
    )
    app.step(0.016)
    app.step(1.0)
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_DOWN, mod=0))
    app.step(0.016)
    app.step(5.0)
    assert [event.repeat for event in screen.events] == [False, True]
    assert screen.released == ["down"]


def test_losing_window_focus_stops_the_repeat(app):
    app.start()
    screen = RecordingScreen()
    app.push(screen)
    app.hold("down")
    pygame.event.post(pygame.event.Event(pygame.WINDOWFOCUSLOST))
    app.step(5.0)
    assert len(screen.events) == 1


def test_holding_escape_only_goes_back_once(app):
    app.start()
    app.push(Screen("Main"))
    app.push(Screen("Middle"))
    app.push(Screen("Top"))
    app.hold("escape")
    app.step(2.0)
    assert [screen.title for screen in app.screens] == ["Main", "Middle"]


def test_an_after_speech_timer_waits_until_speech_ends(app):
    rang = []
    app.after(0.5, lambda: rang.append("ring"), after_speech=True)
    app.speaker.speaking = True
    app.update_timers(2.0)
    assert rang == []
    app.speaker.speaking = False
    app.update_timers(0.4)
    assert rang == []
    app.update_timers(0.2)
    assert rang == ["ring"]


def test_a_plain_timer_ignores_speech(app):
    rang = []
    app.after(0.5, lambda: rang.append("ring"))
    app.speaker.speaking = True
    app.update_timers(0.6)
    assert rang == ["ring"]


def test_real_games_get_every_footstep_and_headless_ones_none():
    from soundstage_games.footstep_sounds import SURFACES

    headless = App("Quiet", headless=True)
    assert not headless.sounds.has("footstep.walk.grass")
    every = App("Loud", headless=True, footsteps=True)
    for surface in SURFACES:
        assert every.sounds.has(f"footstep.run.{surface}")


def test_a_game_can_ask_for_more_sound_channels():
    app = App("Busy", headless=True, channels=48)
    assert app.mixer.channels == 48
