"""
Silent speech driver check.

Starts this computer's speech backend the way Soundstage Games does and
reports what it finds, without saying anything out loud. GitHub Actions
runs it on Windows and macOS, where nobody can listen, to catch a
broken driver early.

    pyttsx3 (macOS, Windows): starts the engine, lists voices, then runs
        the external loop (startLoop(False), a few iterate() calls,
        endLoop()), which is the mode the Pyttsx3Speaker depends on.
    speech-dispatcher (Linux): connects to its socket. CI machines don't
        run speech-dispatcher, so on Linux this only reports and never
        fails.

Exits with 1 if the pyttsx3 check fails, so CI marks it red.

Run it:
    uv run python tools/check_speech_driver.py
"""

import sys


def check_pyttsx3() -> None:
    """
    Start pyttsx3, list its voices, and run its external loop briefly,
    printing what it finds. Any failure raises.
    """

    import pyttsx3

    engine = pyttsx3.init()
    driver = type(engine.proxy._driver).__module__.rsplit(".", 1)[-1]
    voices = engine.getProperty("voices") or []
    print(f"pyttsx3 driver: {driver}")
    print(f"voices found: {len(voices)}")
    if voices:
        print(f"first voice: {voices[0].name}")

    engine.startLoop(False)
    for _ in range(5):
        engine.iterate()
    engine.endLoop()
    print("external loop: works")


def check_speech_dispatcher() -> None:
    """Try connecting to speech-dispatcher and print whether it worked."""
    from soundstage_games.speech_dispatcher import SpeechDispatcherSpeaker

    speaker = SpeechDispatcherSpeaker()
    connected = speaker._sock is not None
    print(f"speech-dispatcher connected: {connected}")
    speaker.shutdown()


def main() -> int:
    """
    Run the check for this computer's speech backend.

    Returns:
        0 if it passed, or 1 if the pyttsx3 check failed.
    """

    print(f"platform: {sys.platform}")
    if sys.platform.startswith("linux"):
        check_speech_dispatcher()
        return 0

    try:
        check_pyttsx3()
    except Exception as error:  # noqa: BLE001 - report any failure plainly
        print(f"pyttsx3 check failed: {type(error).__name__}: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
