"""
Screen stack demo: the smallest real game built on Soundstage Games.

It never imports pygame. It only uses the framework's App, Screen and
key names, which is the whole point.

Keys on the main screen:
    Up and Down    move through the rooms
    Enter          go into the room you're on
    Any letter     speaks "you pressed the E key"
    F1             help
    Escape         quit

Inside a room:
    Enter          describe the room again
    Escape         go back to the main screen
    Control        silences speech, anywhere

Run it:
    uv run python examples/stack_demo.py
"""

from soundstage_games import App, Screen

ROOMS = [
    ("Kitchen", "Something is bubbling on the stove."),
    ("Library", "Old books creak on the shelves."),
    ("Garden", "Crickets chirp somewhere in the grass."),
]


class RoomScreen(Screen):
    def __init__(self, name, description):
        super().__init__(name)
        self.description = description

    def announce(self):
        self.speak(f"{self.title}. {self.description}")

    def handle_key(self, event):
        if event.key == "enter":
            self.announce()
            return True
        return super().handle_key(event)


class MainScreen(Screen):
    def __init__(self):
        super().__init__("Soundstage demo")
        self.index = 0

    def current_room(self):
        name, _ = ROOMS[self.index]
        return f"{name}, {self.index + 1} of {len(ROOMS)}"

    def announce(self):
        self.speak(f"{self.title}. {self.current_room()}")

    def handle_key(self, event):
        if event.key in ("up", "down"):
            step = -1 if event.key == "up" else 1
            self.index = (self.index + step) % len(ROOMS)
            self.speak(self.current_room())
        elif event.key == "enter":
            self.app.push(RoomScreen(*ROOMS[self.index]))
        elif event.key == "f1":
            self.speak(
                "Up and down arrows pick a room. Enter goes in. "
                "Escape goes back, or quits from here. Control stops speech."
            )
        elif event.key == "escape":
            self.app.pop()  # popping the last screen ends the game
        elif len(event.key) == 1 and event.key.isalpha():
            self.speak(f"You pressed the {event.key.upper()} key")
        else:
            return False
        return True


def main():
    app = App(
        "Soundstage Demo",
        artist="Lawrence",
        copyright="2026 Lawrence",
        license="MIT",
    )
    app.run(MainScreen())


if __name__ == "__main__":
    main()
