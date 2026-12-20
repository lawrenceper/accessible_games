# Soundstage Games

A framework for building self-voicing, accessible audio games in Python, for blind and visually impaired players and anyone who games by ear.

Status: early construction. The old accessible_games module, which used espeak-ng directly, has been retired. Soundstage Games is being rebuilt from the ground up following the plan in [soundstage-games-design.md](soundstage-games-design.md). Nothing here is ready for games to use yet.

## Why this exists

It's hard to find self-voicing games that are fully open source. Many audio games still rely on the BGT framework, which is old and may not keep running on future versions of Windows. Other games only run on one platform, or their developers had to write their own helper library from scratch.

Soundstage Games aims to fix that. One shared Python package handles the window, the event loop, keyboard input, speech, focus and audio, so game authors never have to touch pygame. They write menus, dialogs, game logic and sounds, and the framework makes it all speak, sound good, and behave the same way in every game. The hope is that hobbyists, blind and visually impaired developers, and developers anywhere can build great open-source audio games that run on macOS, Windows and Linux.

## Requirements

Python 3.11 or newer.

Soundstage Games uses pygame-ce for the window, keyboard and audio, and pyttsx3 for speech. Both install automatically with the package.

pyttsx3 speaks with your system's built-in voices on macOS and Windows. On Linux, Soundstage Games talks through speech-dispatcher instead, the same speech system the Orca screen reader uses, so it follows your Orca voice settings. Most desktop Linux systems already have it. If not, install speech-dispatcher through your package manager, for example sudo apt install speech-dispatcher on Ubuntu or Raspberry Pi OS.

## Working on the framework

This project uses [uv](https://docs.astral.sh/uv/). From the repository folder, install everything with:

```bash
uv sync
```

Run the tests with:

```bash
uv run pytest
```

The speech event tester speaks every key you press, which helps check how pyttsx3 behaves on your computer:

```bash
uv run python tools/speech_event_demo.py
```

The screen stack demo is a tiny game built on the framework. Arrow through some rooms, press Enter to go in, and Escape to come back:

```bash
uv run python examples/stack_demo.py
```

## License

Soundstage Games is released under the MIT License. See [LICENSE](LICENSE). Each game built on it can choose its own license.

## Contributing

Contributions are welcome! Have a read through the design document first, since it explains how the pieces fit together.

## built with AI development.

I understand that AI assisted development is debated among the developer community, and that's why I take it seriously.


I my silver developer, and they don't have the resources to hire programmers to help me build this all myself. In addition, some of the mathematics are difficult to understand.

I avoid copyright issues by not including pre-recorded sounds or sample samples. All sounds produced by sound stage, menu things, footsteps sounds, ambient textures, reverb, was drafted with client assistance and was approved by a human and tuned by ear. This means no complicated or big wave files, only pure procedural synthesis and math. 