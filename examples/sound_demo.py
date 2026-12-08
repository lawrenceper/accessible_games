"""
Sound demo: try the Synth and the Mixer by ear.

Every sound here is made with app.synth and played with app.mixer, and
the game never imports pygame.

Keys:
    1 to 4         the running game's menu blips: move, wrap, select, back
    5              a bell
    6              a falling whistle (a pitch sweep)
    7              a knock in a small room (reverb)
    W              starts or stops a looping wind
    Left, Right    moves the wind across your head
    Up, Down       turns the ambience bus (the wind's bus) up or down
    F1             help
    Escape         quit
    Control        silences speech

Run it:
    uv run python examples/sound_demo.py
"""

from soundstage_games import App, Screen

HELP = (
    "1 to 4 play menu blips. 5 is a bell, 6 a falling whistle, "
    "7 a knock in a small room. W starts or stops the wind. Left and right "
    "move the wind. Up and down change the ambience volume. Escape quits."
)


def menu_blip(synth, freq, duration, decay):
    """The running game's menu blip: a sine plus a soft octave, quickly fading."""
    tone = synth.tone(freq, duration, harmonics=[0.3])
    return tone * synth.envelope(duration, decay, attack=0.001)


def two_blips(synth, first, second):
    total = 0.18
    wave = synth.place(menu_blip(synth, first, 0.08, 30), 0, total)
    wave += synth.place(menu_blip(synth, second, 0.12, 25), 0.06, total)
    return synth.finish(wave, 0.4)


def make_sounds(app):
    synth = app.synth
    mixer = app.mixer

    mixer.load("ui.menu.move", synth.finish(menu_blip(synth, 800, 0.06, 55), 0.3))

    tick = menu_blip(synth, 660, 0.05, 60)
    wrap = synth.place(tick, 0, 0.12) + synth.place(tick, 0.06, 0.12) * 0.8
    mixer.load("ui.menu.wrap", synth.finish(wrap, 0.3))

    mixer.load("ui.menu.select", two_blips(synth, 660, 990))
    mixer.load("ui.menu.back", two_blips(synth, 990, 660))

    mixer.load("demo.bell", synth.finish(synth.bell(880, 1.5, decay=4), 0.5))

    whistle = synth.sweep(1800, 500, 0.5, curve=1.5) * synth.swell(0.5)
    mixer.load("demo.whistle", synth.finish(whistle, 0.4))

    knock = synth.lowpass(synth.noise(0.08, seed=11), 900)
    knock *= synth.envelope(0.08, decay=60)
    mixer.load("demo.knock", synth.finish(synth.reverb(knock, seed=12), 0.6))

    def gust(seconds):
        air = synth.bandpass(synth.noise(seconds, seed=21), 200, 1200, order=2)
        return air * (0.6 + 0.4 * synth.swell(seconds))

    wind = synth.loop(gust, 4.0, overlap=0.5)
    mixer.load("demo.wind", synth.finish(wind, 0.5))


class SoundScreen(Screen):
    def __init__(self):
        super().__init__("Sound demo. Press F1 for help")
        self.wind = None
        self.wind_pan = 0.0

    def on_pushed(self):
        make_sounds(self.app)

    def handle_key(self, event):
        mixer = self.app.mixer
        plays = {
            "1": ("ui.menu.move", "ui"),
            "2": ("ui.menu.wrap", "ui"),
            "3": ("ui.menu.select", "ui"),
            "4": ("ui.menu.back", "ui"),
            "5": ("demo.bell", "effects"),
            "6": ("demo.whistle", "effects"),
            "7": ("demo.knock", "effects"),
        }
        if event.key in plays:
            name, bus = plays[event.key]
            mixer.play(name, bus=bus)
        elif event.key == "w":
            self.toggle_wind()
        elif event.key in ("left", "right") and self.wind is not None:
            step = -0.25 if event.key == "left" else 0.25
            self.wind_pan = max(-1.0, min(1.0, self.wind_pan + step))
            self.wind.pan = self.wind_pan
            self.speak(f"pan {self.wind_pan:+.2f}")
        elif event.key in ("up", "down"):
            step = 0.1 if event.key == "up" else -0.1
            volume = round(mixer.bus_volume("ambience") + step, 1)
            mixer.set_bus_volume("ambience", max(0.0, min(1.0, volume)))
            self.speak(f"ambience {round(mixer.bus_volume('ambience') * 100)} percent")
        elif event.key == "f1":
            self.speak(HELP)
        else:
            return super().handle_key(event)
        return True

    def toggle_wind(self):
        if self.wind is not None and self.wind.is_playing:
            self.wind.stop(fade_out=1.0)
            self.wind = None
            self.speak("wind off")
        else:
            self.wind = self.app.mixer.play(
                "demo.wind", bus="ambience", pan=self.wind_pan, loop=True, fade_in=1.0
            )
            self.speak("wind on")


if __name__ == "__main__":
    App("Sound Demo", artist="Lawrence").run(SoundScreen())
