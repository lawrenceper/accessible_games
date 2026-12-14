"""Tests for keyed and prioritized speech: the Speaker's line of messages."""

from soundstage_games import HIGH, LOW, NORMAL, URGENT, App, Screen
from soundstage_games.speech import RecordingSpeaker


class FakeClock:
    """A clock tests can move forward by hand."""

    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def talking_speaker():
    """A RecordingSpeaker whose lines last until finish() is called."""
    speaker = RecordingSpeaker()
    speaker.hold_speech = True
    speaker._clock = FakeClock()
    return speaker


# ---------- waiting in line ----------


def test_queued_message_waits_for_the_current_one():
    speaker = talking_speaker()
    speaker.speak("One")
    speaker.speak("Two", interrupt=False)
    assert speaker.history == ["One"]
    speaker.finish()
    assert speaker.history == ["One", "Two"]


def test_one_message_at_a_time():
    speaker = talking_speaker()
    speaker.speak("One")
    speaker.speak("Two", interrupt=False)
    speaker.speak("Three", interrupt=False)
    speaker.finish()
    assert speaker.history == ["One", "Two"]
    speaker.finish()
    assert speaker.history == ["One", "Two", "Three"]


def test_nothing_speaking_means_queued_speech_goes_at_once():
    speaker = RecordingSpeaker()
    speaker.speak("One", interrupt=False)
    speaker.speak("Two", interrupt=False)
    assert speaker.history == ["One", "Two"]


def test_higher_priority_waiting_goes_first():
    speaker = talking_speaker()
    speaker.speak("Busy", priority=URGENT)
    speaker.speak("Chat", interrupt=False, priority=LOW)
    speaker.speak("News", interrupt=False, priority=HIGH)
    speaker.speak("Normal", interrupt=False)
    speaker.finish()
    speaker.finish()
    speaker.finish()
    assert speaker.history == ["Busy", "News", "Normal", "Chat"]


def test_oldest_first_within_a_priority():
    speaker = talking_speaker()
    speaker.speak("Busy", priority=URGENT)
    for word in ("A", "B", "C"):
        speaker.speak(word, interrupt=False)
    for _ in range(3):
        speaker.finish()
    assert speaker.history == ["Busy", "A", "B", "C"]


# ---------- keys ----------


def test_new_message_replaces_a_waiting_one_with_the_same_key():
    speaker = talking_speaker()
    speaker.speak("Busy")
    speaker.speak("Speed 3", interrupt=False, key="speed")
    speaker.speak("Speed 4", interrupt=False, key="speed")
    speaker.speak("Speed 5", interrupt=False, key="speed")
    speaker.finish()
    speaker.finish()
    assert speaker.history == ["Busy", "Speed 5"]


def test_different_keys_both_wait():
    speaker = talking_speaker()
    speaker.speak("Busy")
    speaker.speak("Speed 3", interrupt=False, key="speed")
    speaker.speak("Energy 50", interrupt=False, key="energy")
    speaker.finish()
    speaker.finish()
    assert speaker.history == ["Busy", "Speed 3", "Energy 50"]


def test_replace_cuts_off_speech_with_the_same_key():
    speaker = talking_speaker()
    speaker.speak("Energy 50", interrupt=False, key="energy")
    speaker.speak("Energy 49", interrupt=False, key="energy", replace=True)
    assert speaker.history == ["Energy 50", "Energy 49"]
    assert speaker.silence_count == 1


def test_replace_leaves_other_keys_talking():
    speaker = talking_speaker()
    speaker.speak("Speed 3", interrupt=False, key="speed")
    speaker.speak("Energy 49", interrupt=False, key="energy", replace=True)
    assert speaker.history == ["Speed 3"]
    assert speaker.silence_count == 0


def test_without_replace_the_same_key_waits():
    speaker = talking_speaker()
    speaker.speak("Energy 50", interrupt=False, key="energy")
    speaker.speak("Energy 49", interrupt=False, key="energy")
    assert speaker.history == ["Energy 50"]
    speaker.finish()
    assert speaker.history == ["Energy 50", "Energy 49"]


# ---------- cutting off lower priority speech ----------


def test_higher_priority_cuts_off_lower_speech():
    speaker = talking_speaker()
    speaker.speak("Power-up left", interrupt=False, priority=LOW)
    speaker.speak("You got hurt", interrupt=False, priority=URGENT)
    assert speaker.history == ["Power-up left", "You got hurt"]
    assert speaker.silence_count == 1


def test_same_priority_waits_its_turn():
    speaker = talking_speaker()
    speaker.speak("Obstacle", interrupt=False, priority=HIGH)
    speaker.speak("Another", interrupt=False, priority=HIGH)
    assert speaker.history == ["Obstacle"]
    assert speaker.silence_count == 0


def test_lower_priority_never_cuts_off_higher():
    speaker = talking_speaker()
    speaker.speak("Obstacle", interrupt=False, priority=HIGH)
    speaker.speak("Chat", interrupt=False, priority=LOW)
    assert speaker.history == ["Obstacle"]
    speaker.finish()
    assert speaker.history == ["Obstacle", "Chat"]


def test_cutting_off_keeps_the_rest_of_the_line():
    speaker = talking_speaker()
    speaker.speak("Chat", interrupt=False, priority=LOW)
    speaker.speak("Later", interrupt=False, priority=LOW)
    speaker.speak("Hurt", interrupt=False, priority=URGENT)
    speaker.finish()
    assert speaker.history == ["Chat", "Hurt", "Later"]


def test_finished_speech_is_not_cut_off():
    speaker = talking_speaker()
    speaker.speak("Chat", interrupt=False, priority=LOW)
    speaker.speaking = False
    speaker.speak("Hurt", interrupt=False, priority=URGENT)
    assert speaker.silence_count == 0
    assert speaker.history == ["Chat", "Hurt"]


# ---------- stale messages ----------


def test_stale_messages_are_dropped():
    speaker = talking_speaker()
    speaker.speak("Busy")
    speaker.speak("Speed 12", interrupt=False, max_age=2.0)
    speaker._clock.now += 3.0
    speaker.finish()
    assert speaker.history == ["Busy"]
    assert not speaker.waiting


def test_fresh_messages_are_kept():
    speaker = talking_speaker()
    speaker.speak("Busy")
    speaker.speak("Speed 12", interrupt=False, max_age=2.0)
    speaker._clock.now += 1.0
    speaker.finish()
    assert speaker.history == ["Busy", "Speed 12"]


# ---------- text made when spoken ----------


def test_a_function_is_called_when_spoken():
    speaker = talking_speaker()
    energy = {"value": 70}
    speaker.speak("Busy")
    speaker.speak(lambda: f"Energy {energy['value']}", interrupt=False)
    energy["value"] = 63
    speaker.finish()
    assert speaker.last == "Energy 63"


def test_a_failing_function_is_skipped():
    def broken():
        raise RuntimeError("oops")

    speaker = RecordingSpeaker()
    speaker.speak(broken)
    speaker.speak("Still talking")
    assert speaker.history == ["Still talking"]


def test_a_function_returning_nothing_is_skipped():
    speaker = RecordingSpeaker()
    speaker.speak(lambda: "")
    speaker.speak(lambda: None)
    assert speaker.history == []


def test_skipped_text_does_not_hold_up_the_line():
    speaker = talking_speaker()
    speaker.speak("Busy")
    speaker.speak(lambda: "", interrupt=False)
    speaker.speak("Next", interrupt=False)
    speaker.finish()
    assert speaker.history == ["Busy", "Next"]


# ---------- interrupting and silencing ----------


def test_interrupt_forgets_everything_waiting():
    speaker = talking_speaker()
    speaker.speak("One")
    speaker.speak("Two", interrupt=False, priority=URGENT)
    speaker.speak("Three", interrupt=False)
    speaker.speak("Menu item")
    speaker.finish()
    assert speaker.history == ["One", "Two", "Menu item"]
    assert not speaker.waiting


def test_silence_forgets_everything_waiting():
    speaker = talking_speaker()
    speaker.speak("One")
    speaker.speak("Two", interrupt=False)
    speaker.silence()
    speaker.finish()
    assert speaker.history == ["One"]
    assert speaker.current is None


def test_clear_waiting_lets_the_current_line_finish():
    speaker = talking_speaker()
    speaker.speak("One")
    speaker.speak("Two", interrupt=False)
    silences = speaker.silence_count
    speaker.clear_waiting()
    assert speaker.speaking
    assert speaker.silence_count == silences
    speaker.finish()
    assert speaker.history == ["One"]


def test_muted_lines_still_reach_history_in_order():
    speaker = talking_speaker()
    speaker.set_muted(True)
    speaker.speak("Chat", interrupt=False, priority=LOW)
    speaker.speak("Hurt", interrupt=False, priority=URGENT)
    assert speaker.history == ["Chat", "Hurt"]
    assert not speaker.busy


def test_listeners_hear_lines_when_spoken_not_when_asked():
    speaker = talking_speaker()
    heard = []
    speaker.listeners.append(heard.append)
    speaker.speak("One")
    speaker.speak("Speed 3", interrupt=False, key="speed")
    speaker.speak("Speed 4", interrupt=False, key="speed")
    assert heard == ["One"]
    speaker.finish()
    assert heard == ["One", "Speed 4"]


def test_busy_counts_waiting_messages():
    speaker = talking_speaker()
    assert not speaker.busy
    speaker.speak("One")
    speaker.speak("Two", interrupt=False)
    speaker.speaking = False
    assert speaker.busy
    speaker.update()
    speaker.finish()
    assert not speaker.busy


# ---------- through the App and screens ----------


def test_app_waits_for_the_line_before_after_speech_timers():
    app = App("Queue Test", headless=True)
    app.start()
    app.speaker.hold_speech = True
    fired = []
    app.speaker.speak("One")
    app.speaker.speak("Two", interrupt=False)
    app.after(0.5, lambda: fired.append(True), after_speech=True)
    app.speaker.speaking = False
    app.step(1.0)
    assert fired == []
    app.speaker.finish()
    app.step(1.0)
    assert fired == [True]
    app.shutdown()


def test_screens_pass_keys_and_priorities_through():
    app = App("Queue Test", headless=True)
    app.speaker.hold_speech = True
    screen = Screen("Field")
    app.push(screen)
    screen.speak("Speed 3", interrupt=False, key="speed", priority=LOW)
    screen.speak("Speed 4", interrupt=False, key="speed", priority=LOW)
    screen.speak("Hurt", interrupt=False, priority=URGENT)
    assert app.speaker.last == "Hurt"
    app.speaker.finish()
    assert app.speaker.history[-2:] == ["Hurt", "Speed 4"]


def test_priorities_are_ordered():
    assert LOW < NORMAL < HIGH < URGENT
