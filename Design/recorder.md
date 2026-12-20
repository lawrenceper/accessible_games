# Soundstage Recorder design

Status: draft, December 19, 2026.

This file covers the recorder only. The main design is in [soundstage-games-design.md](soundstage-games-design.md), MONO assist is in [mono_assist.md](mono_assist.md), and parental controls are in [stage_time.md](stage_time.md).

Anything that starts with "Proposed:" is a suggested default that has not been confirmed yet. Everything else is decided. The questions still open are collected at the end.

## What the recorder is

The recorder lets a player save what they heard in a game as an audio file, without screen recording software. Soundstage owns the mixer and the speech, so every game gets recording without writing any recording code.

The recorder does not capture live audio. While the player plays, it writes down what happened and when, like sheet music. When recording stops, it performs that sheet music into a file.

No keystrokes are ever recorded.

A working recorder already exists in the accessible survival game, in recorder.py. It is ported into Soundstage and extended, not rewritten from nothing. It already handles macOS saving speech as AIFF instead of WAV, by reading both formats by hand, and that part should be kept. Two things change in the port. Sound names come from the sound registry instead of being guessed from the sound bank, and the title and artist come from the game info instead of pyproject.toml.

Version one records game audio only. It never opens a microphone. Microphone commentary and real video come later, and both are described near the end of this file.

## Keys

These keys use Command on Mac and Control on Windows and Linux.

Command+R starts recording, and pressing it again stops and saves.

Command+P pauses the recording only. The game keeps running. Pressing it again resumes. Soundstage says "recording paused" and "recording resumed". Escape still pauses the game itself.

Command+Shift+R saves a snapshot from the always-on log.

On Windows and Linux, the Control key also silences speech, so pressing Control+R cuts off whatever is being spoken. The log records that cut like any other, so the file still matches what the player heard.

Proposed: these keys are reserved by Soundstage, and a game that tries to use one gets a clear error while it is being developed.

Proposed: pressing Command+P when nothing is recording says "not recording".

## The always-on log

The always-on log keeps the last few minutes so a player can save a moment after it happens. It is off by default.

The default length is five minutes. Proposed: the choices are two, five, ten and fifteen minutes.

When a snapshot is saved, some sounds may have started before the saved window, such as looping rain. The log needs to know the state of every playing sound at the start of the window, or that rain would be missing from the file.

Proposed: save a full state checkpoint every ten seconds, and start building from the last checkpoint before the window.

Proposed: keep the always-on log in memory only. Nothing reaches the disk unless the player asks for a snapshot.

Proposed: a snapshot can be saved during a normal recording, and does not interrupt it.

Proposed: pressing Command+Shift+R while the always-on log is off says "Instant recording is off. You can turn it on in Soundstage settings."

## What gets recorded

A normal recording includes gameplay, the game's own menus and the settings dialog. Time spent in the pause menu is skipped.

Tutorial mode is a setting that captures everything, including the pause menu and the main menu. It is meant for people making tutorials, for example for YouTube. Proposed: it is off by default.

Password fields and parental controls screens are never recorded, even in tutorial mode. For password fields, this includes the typing beeps, because counting the beeps would reveal how long the password is.

These private parts are never written to the event log at all. Leaving them out of the finished file is not enough, because the log is saved to disk for crash recovery.

Proposed: private time is cut from the timeline, like paused time, so a long silence does not give anything away either.

Proposed: when time is cut, sounds still playing across the cut get a short fade on each side, about ten milliseconds, so there is no click.

Proposed: the recorder's own sounds and messages, such as the start chime and "recording", are not in the file. The one exception is the skip chime for blocked scenes.

## Recording with MONO assist

When MONO assist is set to even or depth, the player hears everything in mono, with extra callouts, chimes and sonar pings. Someone listening to the recording on stereo speakers may not want any of that, so the player chooses what goes in the file.

The setting is called "MONO assist in recordings" and has two choices. "As I heard it" records the mono mix with the callouts, chimes and pings. "Stereo without MONO assist" records the normal stereo mix and leaves them out.

The default is "Stereo without MONO assist", because that is what most people making videos will want. When MONO assist is off, this setting does nothing.

This works because the file is built from the event log. The log always stores each sound's real stereo position, even while the player is hearing mono, and marks every MONO assist event so it can be left out later.

The choice only affects the recording. It never changes what the player hears during the game.

Proposed: the setting is read when the file is built, and separate tracks and captions follow it too, so left-out callouts do not show up as subtitles.

Proposed: removing a callout leaves everything else at its original time. If a callout cut off another sentence during play, that sentence stays cut off in the file.

## Games that block recording

A game can turn off recording completely in its game info. The record key then says "This game doesn't allow recording," and the always-on log never runs.

A game can also block certain parts only, such as a story ending. When the player reaches a blocked part while recording, the recording pauses by itself and Soundstage says "recording paused for this scene". It resumes by itself afterward. In the file, a short chime marks the skip.

The always-on log skips blocked parts too.

Proposed: games mark a blocked part with a `with` block, so recording comes back even if the scene raises an error:

```python
with app.recorder.blocked():
    play_ending()
```

A `with` block only suits code that runs start to finish. For scenes that last many frames, there is also a pair of calls, `block()` and `unblock()`.

Proposed: if the player had already paused the recording with Command+P, leaving a blocked part does not resume it.

Proposed: pressing Command+R inside a blocked part says "Recording isn't allowed in this scene."

## Parental controls

Parents can allow or block the recorder, as described in [stage_time.md](stage_time.md). When parental controls are turned on, the recorder starts out blocked.

The sound logo starts out locked on, and the parent can unlock it.

When the recorder is blocked, it writes no log and creates no file. This covers the always-on log, snapshots and crash recovery too, so an unfinished recording cannot be used to get around the block.

## What the player hears

When recording starts, a short chime plays and Soundstage says "recording" once. When recording stops, another chime plays. There are no repeated reminders.

When saving begins, Soundstage says "saving recording" once. While the file builds, a very soft chime plays every few seconds. It goes through the UI bus, so the UI volume controls it. It is skipped while the player is in the game area, where it could be mistaken for a game cue.

When the file is done, a chime plays and Soundstage says "recording saved".

Proposed: the soft chime plays every five seconds.

Proposed: if saving fails, for example because the disk is full, Soundstage says what went wrong in plain words and keeps the event log, so the player can try again.

Proposed: every one of these messages also appears in the caption view, so it still works with speech turned off.

## The event log

Each event stores the exact time it happened. Proposed: every event uses the same steady clock, Python's time.perf_counter, and the builder turns those times into sample positions. The clock on the wall can jump when the computer corrects it, so it is never used here. Pygame does not report how many samples it has played, so the mixer cannot be the clock.

A sound event stores which exact sound played, which bus it played on, its volume, its real stereo pan and whether it loops. Sounds and speech that come from MONO assist are marked as such, and switching MONO assist between off, even and depth is an event. Stopping a sound early is its own event. Volume and pan changes are events too, including the gliding, so a monster that walks from left to right does the same in the file.

Positional sounds play a bright copy and a muffled copy at once and fade between them as a sound moves behind the player. The log stores the level of both copies, or front and back would sound the same in the file.

Speech events store the text and the exact times the sentence started and ended, and whether it was cut off. The Speaker already keeps its own line of waiting messages and gives the engine one at a time, so the recorder logs what was actually spoken and does not need to copy the queue rules. A message that was replaced or went stale before it was spoken is never logged. If the text came from a function, the log stores the words that were spoken. Changes to the voice, rate, volume and pitch are logged when they happen.

When Use screen reader is on, live speech goes to the player's screen reader instead, which reads it in its own voice and at its own speed. The log still stores the text and when Soundstage sent it. Proposed: the file voices those lines with the game's own voice from the Speech settings, and the documentation says a recording won't sound like the player's screen reader.

Proposed: lines shown while speech is off are logged as captions only, so they appear in the SRT file but are not voiced in the recording.

Sounds with variants store which variant played. Procedural sounds store their random seed, or a pointer to the exact cached array. Without this, a footstep that varies each time would come out similar, but not the same. Reverb settings are stored so the tail matches.

Volume slider changes are logged per bus. Softening from hearing safety in stage_time.md is logged too.

Proposed: copy any sound that cannot be rebuilt from a seed into the recording's working folder. A pointer into the cache breaks if the cache is cleared or the game is updated before the file is built.

Proposed: the log on disk is JSON Lines, one event per line, with a version number on the first line. If a crash cuts off the last line, only that line is lost.

Proposed: write the log to disk once a second from a background thread, so a slow disk never stutters the game.

## Building the file

Mixing and writing happen on a background thread, so the player can keep playing.

Speech is rendered in its own separate process. Running a second speech engine next to the live one could disturb the live voice, especially on Mac. On macOS and Windows it is rendered with Prism's speak_to_memory. Linux is different, as described next.

The mix is built and written a few seconds at a time, never all at once. A 15-minute stereo recording held in memory as 32-bit float at 44.1 kHz is about 320 megabytes, which is too much for a Raspberry Pi.

Speech is always rendered at full volume and kept at its own sample rate. In the main mix it is converted to the mix's sample rate and turned down to the player's speech volume.

The old recorder's limiter turned down each block separately, which can crackle or pump. The new one must move its gain smoothly between blocks.

Proposed: render each distinct sentence once per voice setting and reuse it, since games repeat themselves a lot.

Proposed: include a multiprocessing freeze_support call in the startup path. Without it, a game packaged with PyInstaller could open a second copy of itself instead of the speech process.

## Speech on Linux

This is the biggest technical risk in the design.

On Linux, live speech talks to Speech Dispatcher directly. Speech Dispatcher plays speech, but it is not a way to save speech to a file, and Prism's Speech Dispatcher route can't render to memory either. So on Linux the recorder renders speech with pyttsx3, which uses eSpeak NG, and the voice in the file may not match the voice the player heard.

Proposed: test this on the Raspberry Pi before building anything else in the recorder. If the voice cannot match, use the closest eSpeak NG voice and say so in the documentation.

Rendered speech may also run slightly longer or shorter than live speech. The log's start and stop times always win, so drift cannot build up.

## File formats

WAV can be 32-bit float, 24-bit or 16-bit. FLAC can be 24-bit or 16-bit, because FLAC does not support 32-bit float.

FLAC has a compression setting with three choices. High is level 8, medium is level 6 and low is level 4. All three sound identical, since FLAC is lossless. The setting only appears when FLAC is selected.

The default is FLAC, 16-bit, medium compression.

Proposed: use the soundfile library to write files. It has been tested for this design with version 0.14.0 and it writes every format above. It takes compression as a number from 0 to 1, so level 8 is 1.0, level 6 is 0.75 and level 4 is 0.5.

Proposed: add dither when writing 16-bit files, so quiet reverb tails fade out cleanly.

Proposed: a normal WAV file cannot go past 4 gigabytes, which is about three hours and 20 minutes of 32-bit float stereo at 44.1 kHz. Switch to the RF64 version of WAV automatically for anything longer.

## Separate tracks

A setting saves separate tracks, also called stems, next to the full mix. Proposed: it is off by default.

Each bus with a volume slider gets its own stereo file, and so does speech. Right now that means effects, footsteps, ambience, music, interface and voice. The reverb gets its own file too. It isn't a bus, but every echo already plays apart from its dry sound. The files are named with the game title, an underscore and the bus, such as `My Game_footsteps.wav` or `My Game_reverb.wav`. They are all saved in one folder with the full mix.

The full mix is what the player heard, except that MONO assist is left out by default. The tracks keep the volumes the player heard and are not normalized.

Voice is the exception. Its track is at full volume and its own sample rate. This means that adding all the tracks together gives louder speech than the full mix, until the voice track is turned down.

Proposed: all the tracks start at the same moment and have the same length, so they line up when imported into an editor.

Proposed: if the voice changes during a recording and the new one has a different sample rate, the voice track uses the higher of the two.

Proposed: the sound logo and spoken watermark are in the full mix only. The tracks have matching silence there, so they still line up.

## Watermark and tags

Every recording carries a title, an artist, a copyright line and a license. These come from the game info each game passes to its App.

The license is a Python enum made for Soundstage. Its values are SPDX codes, the standard short names for open source licenses, plus a proprietary option. The spoken watermark reads a friendly name, and the file tag gets the exact code:

```python
class License(Enum):
    MIT = "MIT"
    GPL_3_ONLY = "GPL-3.0-only"
    APACHE_2 = "Apache-2.0"
    PROPRIETARY = "LicenseRef-Proprietary"
```

Proposed: "LicenseRef-" is the prefix SPDX sets aside for licenses that are not on its list, so the proprietary option uses it.

The game's license covers the game. It should not be read as the player's license for their own recording. Proposed: the spoken watermark says "game license" to keep that clear.

Every file is also tagged "Recorded with Soundstage Games". This tag is always there.

A sound logo of about two seconds plays at the very start. Players can turn it off, unless a parent has it locked on.

Proposed: the order is the sound logo, the spoken watermark, three seconds of silence, then the game.

In testing, FLAC kept every tag, but WAV dropped the license tag. Proposed: for WAV, put the license code at the end of the copyright tag as well.

## Captions

Every recording comes with an SRT caption file, built from the log. YouTube accepts these as subtitles, and they open in any text editor.

Caption times are counted from the start of the finished file, so they must include the logo, the watermark and the silence, and must leave out any time that was cut.

Proposed: the SRT file has the same name as the audio file.

## Where recordings go

Recordings are saved in a folder called Soundstage Recordings, with a subfolder for each game. Players can change the folder in settings.

Files are named with the game title, the date and the time. Proposed: the folder is inside the player's Music folder, or their home folder if there is no Music folder.

Proposed: the date and time are written like this, with no colons, because Windows does not allow them in file names:

```text
Soundstage Recordings/
    Accessible Survival Game/
        Accessible Survival Game 2026-12-16 15-42-10.flac
        Accessible Survival Game 2026-12-16 15-42-10.srt
```

Proposed: with separate tracks on, the recording gets its own folder with that same name, holding the mix, the captions and the tracks.

Proposed: build under a temporary name and rename the file when it is complete, so a half-built file never looks finished.

## Quitting and crashes

If the player quits while recording, Soundstage says "saving recording", stops the recording and saves it on the way out. The quit waits for the file to finish. If the recording is huge, it finishes on the next launch instead.

Proposed: huge means the file is expected to take more than 30 seconds. Soundstage says "Your recording will finish saving next time you play."

If the game crashes, the log is already on disk. On the next launch, Soundstage says "A recording didn't finish. Want to save it?" and builds whatever it got.

Proposed: answering no deletes the log, after one confirmation.

## Settings

The recorder settings are the file format, the bit depth, the FLAC compression, separate tracks, tutorial mode, MONO assist in recordings, the sound logo, the always-on log, its length and the recordings folder. They are stored in the same settings.json as everything else.

## Testing

Proposed: build a short scripted session with a looping sound, a moving sound, interrupted speech, a pause, a password field and a blocked scene. Then check these things automatically.

The log contains nothing at all from the password field.

The finished file has the expected length once the cut time is removed.

Building the same log twice gives the same audio, apart from dither.

The tracks, without voice, add up to the full mix without voice, as long as the limiter never had to act.

A session played with MONO assist on, built as stereo without MONO assist, has the same sounds at the same times and positions as the log, with no callouts, chimes or pings.

A log that is cut off in the middle of a line still builds.

Listening tests by ear are still needed on Mac and on the Raspberry Pi, mainly for speech.

## Build order

Proposed: first, test saving speech to a file on Mac and on the Raspberry Pi. Second, the event log and its hooks into the mixer and speech. Third, the full mix with FLAC and WAV. Fourth, tags, watermark, logo and captions. Fifth, separate tracks. Sixth, the always-on log. Seventh, crash recovery and quitting. Parental control hooks come last, once Stage Time exists.

## Later: microphone commentary

This section is not part of version one. Do not build it, or show its settings, until the game audio recorder is finished.

Microphone commentary lets a player talk over their game, like a let's play.

The audio section of Soundstage settings gets an input device picker. Its first choice is "No microphone", and that is always the default. Soundstage never opens a microphone unless the player has picked one.

The picker uses the sounddevice library, which can list input devices and open the one the player chose. This does not touch the game's output or the live speech, so it can be built without changing either of them.

Proposed: the choice goes back to "No microphone" each time the game starts, so a microphone is never left on by accident from last time.

Proposed: the microphone is only open while a recording is running. It closes when the recording stops or is paused.

Proposed: when a recording starts with a microphone, Soundstage says "recording with microphone" instead of "recording".

Proposed: the always-on log never uses the microphone, even when one is picked.

Proposed: the microphone is cut everywhere game audio is cut, including password fields, parental controls and blocked scenes. Otherwise it could pick up typing, or speech coming out of the speakers.

Proposed: parents get a separate choice for the microphone, and it starts out blocked even after they allow the recorder.

Unlike everything else in the recorder, the microphone is real audio. It has to be written to disk during play, then lined up with the event log when the file is built. The microphone and the game's output can run at very slightly different speeds, so a long recording needs correcting or the voice will drift out of time.

Proposed: the microphone is always saved as its own track as well as in the mix, so a cough can be fixed without losing the game audio.

Proposed: if the microphone is unplugged, the game audio keeps recording, and Soundstage says "microphone disconnected" once.

### Room reverb on the microphone

Players can turn on room reverb for their microphone, so they sound like they are in the same room as their character. It is off by default. It uses Soundstage's own reverb, described in the main design.

The reverb is added while the file is built, not live. The event log already knows which reverb was active and when, so if the character walks from a cave into a hallway, the player's voice changes with it. The player does not hear the reverb on their own voice during the game.

With separate tracks on, the microphone track stays dry, with no reverb. The microphone's reverb goes into the reverb track together with the game's, so an editor can turn the whole room up or down at once. The full mix has both.

Proposed: the microphone uses the same reverb settings as the game's own sounds in that room, with one slider for how much of the microphone is sent to it.

Proposed: when the game has no reverb active, such as in a menu, the microphone stays dry.

Proposed: when the room changes, the old reverb tail rings out while the new one fades in, so there is no click or sudden jump.

### Microphone problems

Players using speakers will have game sound leak into the microphone. That leaked sound would also get reverb a second time when room reverb is on. Proposed: the help text recommends headphones.

On Mac, the system asks for microphone permission the first time. Proposed: if permission is refused, Soundstage says so and records the game without the microphone.

## Later: video

Real video, with captions drawn on a plain background, would need ffmpeg or a library built on it. That is a large extra dependency with its own licensing questions.

## Open questions

Should Stage Time messages be recorded, such as "Five minutes left on stage"? Proposed: no, because a parent's custom message could be personal.

Should a recording that is paused with Command+P stay paused if the player quits to another game, or save at that point? Proposed: save it, the same as any other quit.
