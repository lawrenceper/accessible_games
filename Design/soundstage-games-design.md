# Soundstage Games: Accessible Games Framework Design

Status: brainstorm draft, version 0.6.1, December 7, 2026. Sections marked "Open question" are things we still need to decide together.

About this copy: the main copy of this design lives with the Soundstage Games project. This copy sits in Audible Adventure's design folder so anyone reading the Audible Adventure proposal can see the architecture it's built on. If the two ever disagree, the Soundstage Games copy wins.

## AI-Assisted brainstorming session with Claude

Written December 5, 2026. Version 0.6 edited December 7, 2026, with Claude. Version 0.6.1 answers the 0.6 open questions, from a voice session the same day.

## What changed in version 0.6.1

Every open question from 0.6 is now decided, plus two new ones that came up while reviewing it.

Console: only Tab moves from the output back to the command line, so letter keys in the output stay free for reading shortcuts. Escape on a half-typed command clears the line first. History and output limits are settings. Fast output is spoken in one-second batches, and if speech falls too far behind it skips ahead.

Footsteps: a new Footsteps class owns the walking and running sound on its own timer, with walk, run, stop and set surface. Its caption shows only when walking or running starts.

Sound themes: players can pick a theme for menu and interface sounds. Games still choose everything else, like footsteps.

Caching: rendered sounds are cached in the .soundstage folder in the player's home folder, as NumPy .npz files.

Game info: every game passes in its title, artist, copyright and license.

Settings key: Command plus Comma on macOS, or Control plus Comma on Windows and Linux, opens the Soundstage settings from anywhere.

Control hints: one hint delay setting, like one second, decides when hints come. With speech on, the hint comes that long after the name finishes speaking. With speech muted, it comes that long after the name appears in the caption view. F3 turns speech on and off.

Knowing when speech finishes: the Speaker polls pyttsx3's isBusy property once per frame after the pump, with the word-count estimate as a backup if isBusy gets stuck.

## What changed in version 0.6

The Sound Kit is new. Soundstage Games now ships its own synthesizer, so games can build sounds from noise, sweeps, tones and filters by calling one class instead of writing the math themselves. It also ships a full set of built-in sounds: walking and running footsteps on several ground surfaces, plus menu, dialog, edit box and other interface sounds. Every sound is registered by name and loaded automatically when the game starts.

The Console screen is new. It works like a command line: type a command, press Enter, and the game answers. Up Arrow brings back earlier commands so you can repeat one over and over, and Tab moves to the output so you can read back what the game said. Text adventures, chat-style games and MUD clients all need this.

Sound captions are new. Every registered sound can carry a short caption, like "water drips somewhere in the dark", which the caption view shows when the sound plays. Together with a new text-only setting, this lets deaf and hard-of-hearing players follow along too.

The roadmap has been reordered to fit the Sound Kit and the Console, and new open questions have been added.

## Project basics

Name: Soundstage Games. Repository: currently accessible_games on GitHub, which started as a small speech and pygame helper module. It will grow into Soundstage Games, and the repository will move to a GitHub organization and be renamed to match. License: MIT, so other developers can freely build their own games on it. That works fine alongside the dependencies, since pygame-ce is LGPL, pyttsx3 is MPL, and NumPy and SciPy are BSD, and all of these allow use from an MIT project.

PyPI note, checked December 5, 2026: the plain name "soundstage" is already taken on PyPI by an unrelated project for spatial sound rendering in Blender. "soundstage-games" was free when checked. Decided: publish on PyPI as soundstage-games, and import it in code as soundstage_games, which avoids clashing with the other package. The full name stays at Soundstage Games, with no extra "Accessible" in front.

## The big idea

One shared Python package owns every line of pygame-ce code. Games built on top of it never import pygame. A game author (a person, or Claude Code working for them) only writes accessible objects, menus, dialogs, game logic and sounds. The framework handles the window, the event loop, keyboard input, speech, focus and audio.

The goal is speed and clarity. A card game should be buildable from menus and dialogs alone. A survival game should be a game area plus game logic its author can read and understand, without pygame boilerplate in the way. A game shouldn't have to invent its own menu clicks or footsteps either: they come built in, and sound good out of the box.

## Design principles

Speech first. Every object knows how to describe itself in words before anything else. Visuals are optional and secondary.

No pygame leaks. Games see framework types only: key names, sounds, objects and callbacks. If a game ever needs to import pygame, that's a gap in the framework to fix.

One base class. Every accessible thing inherits shared screen reader traits, so behaviour stays consistent across every game.

Predictable keys. The same keys do the same things everywhere: Tab moves focus, Enter activates, Escape goes back, arrows navigate.

Sound out of the box. Every control and screen has a built-in sound, and every sound can be replaced. A game with no sound code at all still sounds finished.

Testable without sound. Every screen can run headless with a fake speaker that records what would have been said, so tests (and Claude) can check exactly what a blind player would hear.

## Architecture layers

Layer one is the Engine. It starts pygame-ce, opens the window, runs the main loop and the clock, turns raw pygame events into framework key events, and shuts everything down cleanly. Nothing above this layer touches pygame.

Layer two is Speech. It wraps pyttsx3 behind a Speaker interface so the backend can be swapped later.

Layer three is Audio. It has two parts. The Mixer plays WAV files and NumPy arrays. The Sound Kit makes sounds: the synthesizer, the sound registry, and the built-in sound library.

Layer four is the Accessible UI: the base object, controls, dialogs, menus, the help reader, the console and the game area.

Layer five is the game itself, written by the game's author.

## The Engine and screens

The Engine keeps a stack of screens. A screen is one of: Menu, Dialog, HelpReader, Console or GameArea. Only the top screen gets keyboard input. Pushing a screen speaks its title. Popping a screen returns focus to the screen underneath and re-announces where you are.

A game's entire startup might look like creating an App, pushing a main menu, and calling run. That's the whole thing.

Game info (decided in 0.6.1): when a game creates its App, it passes in its title, artist, copyright and license, since every game built on Soundstage Games has its own copyright and license, separate from the framework's MIT license. The framework uses these in three places: an About item it can add to the main menu, the Recorder's spoken watermark, and the name of the game's sound cache file.

Visual text display (decided): the window stays blank by default. An optional setting turns on a caption view that shows the last few spoken lines in large, high-contrast text, plus the name of the focused object. It's for sighted friends or family following along, low-vision players, deaf and hard-of-hearing players, and anyone helping debug. It's built into the Engine, so games get it for free and never draw anything themselves. The same spoken-line history also feeds the headless test speaker.

Caption view as built (December 13, 2026): every line the Speaker is asked to say goes into the caption view, even while speech is muted, and so does the caption of any sound that has one, except interface sounds, which would bury the speech. The window shows a yellow header naming the screen and the focused item, like "Options: Volume", then the newest lines along the bottom in large white text on black, with sound captions in pale blue square brackets. It's off by default. Until the settings dialog exists, a game can pass App(captions=True), or anyone can turn it on for any game by setting the SOUNDSTAGE_CAPTIONS environment variable to 1. It's only drawn again when something changes, never every frame. It hasn't been checked by a sighted person yet, so a sighted helper confirming it really appears is a next step.

Sound captions in the caption view (new in 0.6): when a sound with a caption plays, the caption view shows it in square brackets, like "[Water drips somewhere in the dark]", the same way closed captions on TV describe sounds. A setting turns sound captions on or off separately from spoken lines.

Text-only mode (new in 0.6): a setting turns speech off and the caption view on, so a deaf player can play the whole game by reading. Sound effects keep playing unless the player also turns them down. The opposite, audio-only, is simply the default: speech on and caption view off.

Control hints and the hint delay (decided in 0.6.1): there's one hint delay setting, for example one second, and it works the same way whether speech is on or off. With speech on, focus lands on an object, its name is spoken and shown in the caption view, and once speech finishes, the framework waits the hint delay and then speaks the hint and shows it. With speech muted or text-only mode on, there's no speech to wait for, so the name shows in the caption view right away and the hint shows exactly one hint delay later. Pressing a key before the hint arrives cancels it either way. Since F1 and F2 go through the Speaker like everything else, what they say also shows in the caption view.

Mute speech key (decided in 0.6.1): F3 turns speech on and off from anywhere, next to F1 for help and F2 for where am I. It's separate from the Control key, which only silences the current sentence. Turning speech off says "speech off" first, and turning it back on says "speech on", so the player always knows which state they're in. While speech is off, everything still goes into the caption view and the spoken-line history. Like the other keys, F3 can be rebound in the keymap.

Getting focus quickly (December 10, 2026): screen readers need the game window to answer right away. The App does its slow startup work, starting the mixer and making sounds, before it opens the window, then paints the window once so the desktop really shows it, which Wayland on the Pi needs before a window can take focus. On macOS, the App waits for each frame inside the macOS run loop instead of sleeping, so it can answer VoiceOver's questions instantly. Sleeping made VoiceOver freeze for a second or two whenever a player Command Tabbed into a game.

## Speech layer

pyttsx3 is the first backend. pyttsx3's runAndWait call blocks, so the framework doesn't use it. Instead it uses pyttsx3's external event loop mode, which already worked in an earlier project: start the engine loop once with the driver loop turned off, then pump it once per frame from the Engine's main loop, right next to the clock tick. That keeps speech on the main thread with no extra threads, so it never fights with pygame.

Interrupt rules, carried over from earlier working code: pressing Control silences speech right away, like a real screen reader, and every navigation key (the arrows and Tab) calls engine stop before speaking the new item, so arrowing quickly through a menu never piles up old announcements.

Platforms: fully cross-platform, so macOS, Windows and Linux, including the Raspberry Pi. pyttsx3 runs speech on macOS (nsss) and Windows (sapi5). Linux is different (found December 8, 2026, testing on the Pi): pyttsx3 2.99's espeak driver can't run in external loop mode, never starts speaking from say() in that mode, and plays each sentence with aplay while the game waits, so speech can't be interrupted. So on Linux the framework uses a SpeechDispatcherSpeaker instead. It talks to speech-dispatcher (the speech system the Orca screen reader uses) directly over speech-dispatcher's own socket, using its text protocol, SSIP, with only Python's built-in socket module. That means no subprocess and nothing outside Python for PyInstaller to find. One connection stays open for the whole game, so messages always arrive in order, and CANCEL self stops the game's own speech instantly for screen-reader-style interrupts. It also uses the player's Orca voice and rate. Best of all, speech-dispatcher sends an event when each sentence ends or is cancelled, so on Linux the Speaker knows exactly when speech finishes, with a generous word-count guess only as a safety net. If speech-dispatcher isn't running, the Speaker starts it once with speech-dispatcher --spawn, the same way spd-say does. default_speaker() picks speech-dispatcher on Linux and pyttsx3 everywhere else. Every speech feature still gets tested on all three platforms.

Knowing when speech has finished: there's no reliable way yet to tell when pyttsx3 is done talking, so the design doesn't depend on it. Queuing leans on pyttsx3 itself: calling say several times already lines the messages up inside the engine, and calling stop cuts off the current one and clears that queue. So the framework doesn't need its own "is it done yet" check just to queue and interrupt.

Where knowing the end really helps (for example, timing the control hint pause), there are two layers (decided in 0.6.1). The main approach is polling: every frame, right after pumping the pyttsx3 loop, the Speaker checks the engine's isBusy property and keeps its own is-speaking flag. When isBusy goes from true to false, speech has finished, and that's when the hint delay starts. This is much simpler than hooking up callbacks with pyttsx3's connect method, since it's one check in the main loop. The catch is that isBusy is flipped by the same driver events underneath, so it's only as reliable as the finished-utterance event, and on some drivers it can get stuck on true after a stop. So as a fallback, the Speaker also estimates how long a message should take from its word count and the current speech rate. If isBusy is still true well past that estimate, the Speaker treats the speech as done anyway. Most features only need a rough answer, so this is fine even on drivers where isBusy isn't trustworthy.

The control hint doesn't need either one to be exact. It uses a timer that only starts counting once the Speaker says speech has finished (App.after with after_speech=True, built December 12, 2026), waits the hint delay, and then speaks the hint. If speech starts again before the hint comes, the countdown starts over. If the player presses a key first, the timer gets cancelled. The hint delay setting lets players make hints come sooner or later.

Things to verify early in phase one: that the pump works on every platform we care about (the macOS, Windows and Linux espeak drivers have each had their own quirks with the external loop), that stop cuts speech off cleanly mid-sentence on each, and that speech doesn't stutter if the frame rate drops during heavy audio work. On macOS, also test with VoiceOver running, since VoiceOver can grab some key combinations before the game ever sees them.

Every speak call takes the text plus an interrupt flag. Interrupt true means stop whatever is talking and say this now, which is the default for focus changes. Interrupt false means queue it after the current speech, useful for things like game events.

Keyed and prioritized speech (decided December 13, 2026, borrowed from the running game's speech queue): the Speaker keeps its own line of waiting messages and hands the speech engine one at a time, starting the next when the Speaker says the last one finished. A queued message can also carry these, and every one is optional:

A key names what the message is about, like "speed" or "energy". A new message replaces any waiting message with the same key, so holding a key never stacks up "speed 3, speed 4, speed 5".

A priority says how urgent it is. Priorities are named levels: LOW, NORMAL (the default), HIGH and URGENT. Mono assist callouts sit in their own band above all of them, ordered among themselves by their 1 to 5 source priority. Waiting messages are spoken highest priority first, oldest first within a priority. One rule applies to all speech: a new message with a higher priority than the sentence being spoken cuts it off right away, and one with the same or lower priority waits its turn.

replace=True lets a message cut off the sentence being spoken when that sentence has the same key, because it's a fresher answer about the same thing, like pressing a status key twice.

max_age drops a message that waited too long, since "Speed 12" that waited four seconds is probably wrong by now.

The text can also be a function, called at the moment of speaking, so "Energy 63 percent" is always the current number rather than the number when the key was pressed.

Interrupt true still stops everything, the current sentence and every waiting message, and says the new one now. Control does the same. Lines reach the history and the caption view when they're actually spoken (or would be, while muted), so a message that was replaced or went stale never shows up. Mono assist keeps its own waiting callouts, since it gathers them during its cooldown anyway, which is how Control can stop a callout without clearing mono assist's line.

The Speaker interface means we can later add other backends without changing any game code: the macOS say command, a direct VoiceOver or NVDA output library, or a silent test speaker that records text into a list.

Player settings: speech rate, volume, voice, a verbosity level (for example, whether to say "button" after every button name), the hint delay, and whether speech is muted.

Screen reader output (decided): pyttsx3 is the default and the only backend built at first. Sending speech straight to the player's own screen reader is a later, optional backend, added behind the same Speaker interface so no game code changes. Notes for whoever builds it (likely Claude Code): on Windows, libraries such as accessible_output2 or Tolk can send text to NVDA and JAWS; on Linux, speech-dispatcher can do this. macOS is the hard one, because there's no clean, supported way for Python to make VoiceOver speak, so the Mac may stay on pyttsx3 or the say command. If a screen reader backend can't be found at runtime, the framework falls back to pyttsx3 automatically. Players pick their backend in the shared settings.

## AccessibleObject, the base class

This part follows an existing design for accessible windows. The core idea is a hierarchy: everything is built as a tree of objects. Qt is mentioned below only as an example of the same general idea, since it also builds windows as a tree. The framework doesn't copy Qt's code or API and doesn't depend on Qt. The classes, names and behaviour are designed fresh for audio-first games. Everything is an AccessibleObject: not just the small controls like the edit box, button, combo box, slider and checkbox, but also the containers, meaning the dialog, the menu, the help reader, the console and the game area. Because they all inherit from the same class, they all get the same screen reader traits for free.

Shared screen reader traits:

The name, which is spoken first, like "Start Game". The role, like button, edit box, combo box, slider, menu, menu item or dialog. The control hint, which explains how to use the control, like "press Enter to activate" or "use left and right arrows to adjust." The value, if it has one, like "50 percent" or the current text. The description, which is optional extra info about what the control is for. The state, which covers enabled or disabled, checked or unchecked, and expanded or collapsed. The position in its parent, spoken as "3 of 7".

The object tree: every AccessibleObject can have a parent and a list of children. A dialog's children are its controls, a menu's children are its menu items, and a group can hold related controls. Because there's no visual layout, the tree doesn't decide where things go on screen. It decides two things instead: focus order (Tab follows the children in the order they were added, like a vertical stack in Qt or SwiftUI) and announcements (entering a container speaks its name, like "Audio settings, group").

A Group container lets a big settings dialog organize controls into named sections without needing separate dialogs.

The control hint is spoken after a short pause when an object gets focus, but only while the player is still sitting on it, so fast arrowing never hears hints. Hints can be turned off in settings for experienced players, and the help key, F1, always speaks them on demand.

Shared behaviour:

A method that builds the spoken announcement from those traits, respecting the verbosity setting. Focus and blur hooks, each of which plays the object's built-in sound by default (see the Sound Kit), which a game can change or turn off. A key handling method that returns true if the object used the key and false to pass it up to its parent. An on_change callback for anything with a value, and an on_activate callback for anything you can press.

A standard "where am I" key - the F2 key - re-speaks the current object at any time, along with its parent path, like "Audio settings, in Settings dialog." A "help" key - F1 - speaks the control hint and description. F3 turns speech on and off (see the Engine and screens).

## Controls

Button: Enter or Space activates it.

TextBox: typing echoes characters, with optional word echo. Left and right arrows move the cursor and speak the character under it. Home and End on Windows and Linux, or Command plus Left Arrow and Command plus Right Arrow on macOS, move the cursor to the start or end. Backspace speaks the deleted character. Up and down could read the whole contents or lines at a time. The usual select all, copy, and paste keys that work in the OS work in this text box too. Password mode (decided December 10, 2026): it never speaks "star", or anything else, for each character, because hearing one word repeated over and over is tiring, and a sound is quicker and nicer. Each typed character plays the password tap (ui.text.password) instead. Backspace plays the Backspace sound without saying which character was deleted. Left and right arrows play the tap for each character passed over instead of speaking it. Reading the whole field, like with up or down, says how many characters it holds, such as "8 characters", so the player can still check their typing without anything being revealed. Selecting and moving by word (decided December 14, 2026): Shift plus any key that moves the cursor selects as it goes, saying what was selected or unselected, like "c, selected". Option plus Left and Right Arrow on macOS, or Control plus Left and Right elsewhere, move to the start of the previous or next word and say the word. Typing, Backspace, Delete, cut and paste work on the selection, and Left or Right without Shift drops it at its start or end. Option plus Backspace or Delete on macOS, or Control plus them elsewhere, deletes back to the start of the word, or on to the start of the next one, and says what was deleted.

Slider: has a minimum, maximum and step. Left and right (or up and down) change it by one step. Page Up and Page Down on Windows and Linux, or Command plus Up Arrow and Command plus Down Arrow on macOS, change it by a bigger step. Home and End on Windows and Linux, or Command plus Left Arrow and Command plus Right Arrow on macOS, jump to the minimum and maximum. It speaks the new value every time, and can optionally play a pitch that rises with the value, or a click that's panned in the stereo field.

Slider as decided and built (December 13, 2026): a slider moves between stops. They start at the minimum and go up by the step, and the maximum is always the last stop, even when the range isn't a whole number of steps, so 0 to 100 in steps of 30 gives 0, 30, 60, 90 and 100 with a shorter last step, the way Windows and macOS sliders work. Going down from 100 lands on 90. Each stop is worked out as the minimum plus a count of steps, so decimal steps like 0.1 never drift. This was picked over evenly spacing a set number of stops (like NumPy's linspace), which would quietly change the author's step. The value is spoken as a percentage of the way from minimum to maximum, like "seventy percent", the way screen readers read sliders, and a game can add the real value after it, like "fifty percent, one point two five". The bigger step is five stops. Holding an arrow works like the menus: ticks while it repeats, and the value spoken when the key comes up. The tick's pitch always follows the value, low for small values and high for big ones, over two octaves. Moving past either end plays the edge bonk and says the value again.

ComboBox: up and down cycle through the options and speak each one. First-letter typing jumps to matching options. As built (December 13, 2026): Up and Down wrap around, playing the combo change sound or the wrap sound, and Home and End jump to the ends. Holding Up or Down plays the sounds and speaks the option landed on when the key comes up.

Checkbox: Space toggles it and speaks "checked" or "unchecked". This one wasn't on the original list but it's small and very common in settings screens.

Every control plays its built-in sounds from the Sound Kit: a key click while typing, a tick on each slider step, a two-note up or down sound on checkboxes, and so on.

## Dialog

A Dialog holds a list of controls (edit boxes, buttons, sliders, checkboxes, and so on). Tab and Shift Tab move focus forward and back, wrapping around. Opening a dialog speaks its title, then the first focused control. Enter triggers the default button if the focused control doesn't use Enter itself. Escape cancels. When it closes, the dialog returns a result to the game, such as the button pressed plus the value of every control.

Results (decided): dialogs never block. Each button gets its own function passed in when it's created, for example an OK button with a start game function and a Cancel button with a go back function. When the player presses a button, the framework calls that button's function and passes it the dialog's current values (every text box, slider, combo box and checkbox, looked up by name), so the function doesn't have to dig through controls itself. By default, pressing a button closes the dialog before the function runs. A button can be set to keep the dialog open instead, which is handy for things like a "Test Voice" button in a speech settings dialog. Escape counts as pressing the Cancel button if there is one.

Opening a dialog speaks "{name} dialog". "Dialog closed" is only spoken when the player leaves with Escape or the cancel button. When a button closes the dialog and opens something new, the framework stays quiet and lets the new screen speak, so announcements never pile up or delay the game. For example, a map editing screen says "map edit dialog" when it appears, and "dialog closed" only if the player escapes out of it.

Dialogs play a built-in open sound and close sound, so players hear the dialog appear before the title is even spoken.

As built (December 13, 2026): a button that closes the dialog plays the close sound, and one that keeps it open plays the button press sound. A button's function can return a few words, like "Settings saved", which are said just before the screen underneath is announced again, so the new announcement never cuts them off. Escape works the same way with the cancel button, saying "Dialog closed" first, and pressing the cancel button itself says "Dialog closed" too, since it does exactly what Escape does (decided December 14, 2026). Every dialog comes with an OK button and a Cancel button (decided December 14, 2026). OK is the default button and Cancel is the cancel button, and they always stay last in the Tab order, however many controls are added. A game passes their functions when it makes the dialog, and a dialog that needs different buttons, like Yes and No, can leave them out. A dialog at the bottom of the stack ignores Escape, like the main menu. Holding Tab moves quietly and speaks the control the player lands on when they let go. Control hints come after a pause, like menu item hints.

## Menu

Much simpler than a dialog. It's just a list of menu items. Up and down move between items and speak each one with its position. Enter activates. Escape goes back or closes. Home and End on Windows and Linux, or Command plus Left Arrow and Command plus Right Arrow on macOS, jump to the first and last items. First-letter navigation jumps to items. Submenus are just menu items that push another menu. They're their own kind of item, Submenu, spoken with the role "submenu" instead of "menu item", like "Options. Submenu. 2 of 3", so players know which items lead to another menu (December 11, 2026). Submenus can be opened by pressing the Right Arrow key or the Enter key, just like in a real GUI app, since a submenu is just another menu in the object hierarchy. Left Arrow closes a submenu just like Escape does, playing the back sound and saying "Menu closed" (decided December 12, 2026). The bottom menu ignores both.

Wrapping (decided): menus wrap around. Pressing down on the last item goes to the first item, and pressing up on the first item goes to the last. A short, quiet wrap sound plays when this happens, so players can tell they jumped from the bottom to the top instead of just landing on another item. The position announcement ("1 of 5") backs that up. The wrap sound can be turned off in settings. Tab in dialogs wraps the same way.

Menus are announced the same way as dialogs: "{title} menu" when the menu opens, and "menu closed" only when the player leaves with Escape. For example, a main menu says "main menu" when it opens. Choosing Start Game says nothing extra, and the game area speaks next.

Menu sounds come from the Sound Kit: moving, wrapping, selecting, opening a submenu and going back each have their own built-in sound.

## HelpReader

A reading view for game help, rules and stories, designed like a mini document reader for blind players. Text loads from a string or a file, maybe Markdown so headings carry meaning.

Up and down move by line. Control/Command plus up and down move by paragraph. H or shift H jumps between headings. Number keys work like NVDA and JAWS: pressing 1 through 6 jumps to the next heading at that level (so 2 jumps to the next level-two heading), and Shift plus a number jumps to the previous one. Home and End on Windows or Linux, or Command plus Left Arrow and Command plus Right Arrow on macOS, go to the start and end. Space reads everything from the current spot, and pressing it again stops reading. Escape closes it.

Opening the help viewer speaks "help window opened", and closing it with Escape speaks "help window closed".

The reading part of the HelpReader is built as its own reusable piece, so the Console's output area can use the same reading keys (see Console).

## GameArea

Where the actual game happens. When a GameArea is on top of the stack, keyboard events go straight to a callback the game supplies. The game receives framework key events with friendly key names, not pygame constants, plus whether the event was a press or a release.

The GameArea also offers an update callback called every frame with the time since the last frame, for real-time games like the runner and survival games. Turn-based games can simply ignore it. Games can also ask whether a key is currently held, which helps with movement.

The GameArea gets a speak method and a play sound method so the game logic stays short. Playing a sound only needs its registered name, like play("footstep.walk.wood").

How it's built (December 12, 2026): games pass on_key, on_key_up and on_update functions, or make their own GameArea and fill in those methods. Every key press goes to on_key, including repeats of a held key, and every key coming up goes to on_key_up. is_held(key) says whether a key is down. The GameArea also has its own timers (after), which stop while the game is paused, and footsteps(surface), which it keeps on time. Anything opening on top of a GameArea, the pause menu or a game's own inventory menu, pauses it the same way, and resuming says the game's title again. Keys and pausing (decided December 12, 2026): the game only hears a key come up if it heard it go down, so the Enter that picks Resume never reaches it. If a key the game was holding, like a walking arrow, comes up while the game is paused, the game hears it come up as soon as it resumes, so nothing keeps moving on its own.

Escape in a GameArea (decided): by default, the framework owns Escape. Pressing it pauses the game (stopping the update callback and pausing game sounds) and opens a built-in pause menu with Resume, Settings and Quit to Main Menu. Pressing Escape again while the pause menu is open quits, so the old "Escape means exit" habit from earlier games still works, just as a double press, and an accidental bump mid-run never kills the game. A game can switch this off with a setting and get instant exit on Escape instead, or handle Escape entirely itself. Games can also add their own items to the pause menu, such as Save Game. As built (December 12, 2026): game items come between Resume and Quit. Quit is called "Quit to main menu", or "Quit game" when there's no screen underneath the game. Escape in the pause menu goes back to the main menu, the same as Quit. Left Arrow does nothing in the pause menu, so it can't resume the game by accident. Pausing pauses every sound on the effects, ambience and music buses where it is, while the ui bus keeps playing for the pause menu's own sounds. All of this is still to be tried by ear.

## Console (new in 0.6)

A Console is a GameArea with a command line built in, for games where you type what you want to do: text adventures, chat-style games, MUD clients, or a debug console. It keeps everything a GameArea has, including the update callback, speak, play sound and the Escape pause menu, so ambient sounds can keep playing while the player thinks.

A Console has two parts, and Tab moves between them: the command line, where you type, and the output, a growing transcript of everything the game has said.

The command line works like a terminal prompt. It's a one-line TextBox, so typing, echo, cursor movement, Backspace, Home, End, select all, copy and paste all work the same way they do everywhere else. Enter sends the command to a callback the game supplies, plays a built-in submit sound, and clears the line. Pressing Enter on an empty line does nothing, so a stray press never sends a blank command.

Escape on the command line (decided in 0.6.1): if the line has a half-typed command, Escape clears it, like many terminals. If the line is already empty, Escape opens the pause menu as usual.

On the command line, Up and Down Arrow always mean command history, which overrides the TextBox's own Up and Down behaviour, since the command line is only ever one line.

Command history: Up Arrow brings back the previous command, and pressing it again goes further back, so repeating the same command over and over is just Up Arrow then Enter. Down Arrow moves forward again. Going past the newest command brings back whatever you had half-typed before you started going through history, so nothing gets lost. Each recalled command is spoken. When you reach the oldest command, an edge sound plays and the command is spoken again. Pressing Enter on a command that's the same as the last one doesn't add a duplicate to the history. The history is kept per game and can be saved between sessions through the settings helper.

Limits (decided in 0.6.1): by default the Console keeps the last 20 commands and the last 1,000 output lines, dropping the oldest first. Both numbers are settings in settings.json, so players who run long MUD sessions can raise them.

The output: Tab moves focus from the command line to the output and speaks "output", then the newest line. It reads like the HelpReader. Up and down move by line. Control (or Command on macOS) plus up and down move by message, where one message is everything the game said in answer to one command. Home and End jump to the oldest and newest lines. Space reads everything from the current spot. Tab, or Shift Tab, goes back to the command line and speaks "command line". The output is read-only.

Only Tab goes back (decided in 0.6.1): typing a letter while reading the output does not jump back to the command line. You have to Tab back before you can type, so letter keys in the output stay free for reading shortcuts, the same way H jumps between headings in the HelpReader.

New output: when the game answers a command, the answer is spoken right away and added to the output. If the player is reading the output when new text arrives, it's still spoken, but the reading position stays put, so the player doesn't lose their place.

Fast output (decided in 0.6.1): when text arrives quickly, like in a busy MUD, the first new line is spoken right away. Anything that arrives during the next second is collected, then spoken together as one batch, and the cycle repeats for as long as text keeps coming. That keeps speech from stuttering line by line. If text arrives faster than speech can keep up and the batches fall too far behind, the Console skips ahead to the newest text and says "more output available in the output buffer". Nothing is lost, since every line is still in the output for the player to Tab over and read. How far behind counts as too far is a setting, with the default to be picked during phase seven testing.

The game writes to the Console with a print-style method that both speaks the text and adds it to the output, so game code never has to do both.

## Mixer

The mixer accepts two kinds of sound sources. The first is a WAV file path, loaded and cached. The second is a NumPy array plus a sample rate, which covers procedural synthesis.

Arrays can be mono or stereo, in float form between negative one and one, or in 16-bit integer form. The mixer converts everything to the format pygame's mixer was started with, resampling if the sample rate doesn't match.

Each playing sound returns a handle the game can use to stop it, change volume, change stereo pan, or check if it's still playing. Sounds can loop.

Glides (decided December 10, 2026): volume, pan and bus volume changes slide into place instead of jumping, because the jumps were audible in the sound demo. Setting a new pan or volume only sets where the sound is headed, and the App moves every sound a little closer each frame. A glide takes 0.1 seconds by default and always arrives on time, however far it has to go. Games can ask for their own glide time, and a glide of zero jumps. Pan and loudness glide separately and become left and right levels each frame, so a sound crossing the middle keeps equal power. pygame only takes new levels once per audio chunk, about every 12 milliseconds, so this is a very fine staircase. If anyone's ear ever catches the steps, the bigger fix is mixing in NumPy ourselves.

Buses (groups) give separate volume controls for music, sound effects, footsteps, UI sounds and ambience, so players can turn down music without losing important cues. Footsteps got their own bus on December 14, 2026, so a player can turn their own feet down and hear obstacles and other game sounds more clearly, which also helps players who are hard of hearing.

Stereo panning matters a lot for audio games, since it tells you where things are. A simple helper could take a position from hard left to hard right, plus a distance, and set pan and volume for you.

Positional audio (decided): the mixer goes beyond left and right. A sound placed in the game world gets stereo pan for left and right, volume for distance, and extra cues for front and back. For example, sounds behind the player can be slightly muffled with a low-pass filter, and front sounds stay bright. Games just give a sound source and listener position, and the mixer does the math, so game code never handles panning numbers directly.

How it's built (December 12, 2026): a Listener stands at an x and y, with x growing east and y growing north, and faces a compass bearing, 0 for north and 90 for east. Pan is how far to the side the sound is, divided by its distance, so straight out to one side is fully in that ear. Volume follows the running game's curve and fades out completely at the hearing distance (20 units unless the game says). Sounds on the effects and ambience buses get a muffled copy made when they load (a gentle low-pass at 700 hertz, from the running game). A positional sound plays both copies at once and crossfades from the bright one to the muffled one as it moves from the player's shoulder to straight behind them, where it's also a bit quieter. pygame can't filter a sound while it plays, which is why it's two copies instead of one filter. Every positional sound glides to its new place each frame as it or the listener moves.

The Accessible Running Game already has a working version of this, built with Claude Code. The plan is to lift that code into the framework instead of starting from scratch. Action item: share the runner's audio code (just the source package is fine) when we reach phase three.

Mono assist (from the running game): a framework-wide setting for players with one ear, hearing loss, or no good headphones. It folds audio to mono and adds short spoken or tonal left and right callouts for important positional sounds, so no game ever depends on stereo alone to be playable.

The full design for mono assist, including the mono mixdown, spoken direction callouts, the front sonar, the into-view chimes, priorities and timing, lives in [mono_assist.md](mono_assist.md).

Captions (new in 0.6): every sound the mixer knows can have an optional caption, a short phrase describing it. When the sound plays and sound captions are on, the caption view shows it. Looping sounds show their caption once when they start, not on every loop. Footsteps work the same way: the Footsteps class shows its caption only when walking or running starts, not on every step (see the Sound Kit).

## Sound Kit (new in 0.6)

The Sound Kit means games don't have to be sound designers. It has three parts: the synthesizer, the sound registry, and the built-in sound library. It needs NumPy and SciPy, which become dependencies of the framework.

### The synthesizer

One class, Synth, wraps all the building blocks that the earlier running and survival games each wrote for themselves, so games call methods instead of writing the math. The plan is to lift these from the running game's synth.py rather than starting over.

The building blocks: tones (sine, plus harmonics), seeded noise, filters (low-pass, high-pass and band-pass), envelopes (a quick attack then a fade, or a swell that rises and falls), pitch sweeps (a boing, a whoosh, a falling whistle), bells and chimes (a sine plus a slightly out-of-tune overtone, which is what makes it sound like metal instead of a beep), stereo spread (each ear gets its own noise, so a sound feels wide), placing sounds at a time offset and mixing them together, a seamless loop maker (crossfades a sound's end into its start so a loop never clicks), and a simple reverb (a fading tail of noise blended with the sound, small for a closet and huge for a cave).

Every recipe that uses noise takes a seed, so the same sound comes out exactly the same every time the game runs. That matters because players learn to recognize sounds.

A Synth knows the mixer's sample rate, so its output is always ready to play.

### The sound registry

Games register sounds by name, along with how to make them: a WAV file path, an array, or a recipe function that uses the Synth. Each registration can also give a caption, a short description for the sound tutorial, a bus (UI, effects, ambience or music), a volume, and a number of variants.

Variants: some sounds get boring if they're identical every time, footsteps most of all. A sound registered with variants is rendered several times with different seeds, and each play picks one at random while avoiding the last few played, so it never repeats and never forms a loop your ear can learn. This comes straight from the running game.

How it's built (December 10, 2026): a recipe is a function that takes the Synth and a seed and returns a wave, so the same seed always makes the same sound and the cache can trust it. Variants of a recipe use the seeds seed, seed plus one and so on. Each play skips the last two variants heard, or fewer when a sound has fewer variants, so with two variants they simply take turns. Files and arrays get variants by registering a list. The framework registers its own sounds as built-ins, and a built-in never replaces a sound the game registered under the same name. The Mixer holds all of a sound's variants under its one name, so the mixer's history always shows the plain name.

Loaded automatically: when the game starts, the framework renders every registered sound once and hands it to the mixer. Games never load sounds themselves, they just play them by name.

Names use dots to group related sounds, like "ui.menu.move" or "footstep.run.grass". A game can register a sound with the same name as a built-in one to replace it, so a spooky game can have its own spooky menu sounds without changing any menu code.

The sound tutorial for free: since every sound has a name, a caption and a description, the framework can build a "Learn game sounds" menu automatically. It lists every sound the game uses, speaks what it means, and Enter plays it exactly as you'll hear it in the game. Both earlier games built this by hand. Now every game gets it, and the game chooses where it appears, usually the main menu.

As built (December 12, 2026): SoundTutorial is a menu whose items are the sounds' captions, like "Walking on grass". Enter plays the sound, and the description comes as the item's hint. It lists the game's own sounds and the footsteps it uses, but leaves out the ui sounds unless the game asks, since the menus already teach those.

### The built-in sound library

Built-in sounds are designed to be soft, short and easy to tell apart, and they're all made with the Synth, so there are no audio files to ship.

Interface sounds: menu move, menu wrap, menu select, submenu open, menu back, dialog open, dialog close, button press, checkbox checked and unchecked, slider tick (with a pitch that can follow the value), combo box change, edge bonk (when you can't go any further), typing click, Backspace, Console submit, error, and a gentle "nothing happened" sound.

How the interface sounds are built (December 10, 2026): they live in ui_sounds.py, all named ui. something, like ui.menu.move, ui.dialog.open, ui.text.type and ui.edge. They share one family sound, the menu blip from the earlier running and survival games, and a few patterns so they teach themselves: rising means forward or yes, falling means back or no, clicks mean a key or a button, a low wooden bonk means a wall, and a softer mid-range bloop means a key did nothing. Typing, Space, password characters and Backspace come in variants. After the first listening pass: Space gets its own slightly lower click, like a real space bar; password fields play their own soft pitched tap for each character instead of speaking star over and over; Tab and Shift Tab between controls in a dialog or the Console play a tiny tick (ui.focus.move); and the nothing-happened sound is louder and higher so it can't be mistaken for the wall's bonk. After the second pass the whole set was lifted together by about 4.6 decibels, because a screen reader was drowning some of them out. The slider tick's pitch follows the slider's value, in 25 steps a semitone apart over two octaves (decided December 13, 2026). They're tuned by ear with examples/ui_sounds_demo.py.

Footsteps: walking and running, on several ground surfaces taken from the running game: default (gravel path), rocks, wood, metal, tile, grass and concrete. The goal was at least 15 surfaces (December 12, 2026), so eight new ones joined them: sand, snow, mud, water, carpet, leaves, dirt and ice. Every surface also has a jump landing. Names are footstep.walk.wood, footstep.run.wood and footstep.land.wood. Every game gets all 15 surfaces at startup, like the interface sounds, so switching surfaces never pauses mid-game (decided December 12, 2026). Making them all takes about 1.3 seconds the first time on a Mac and a fifth of a second once cached. Headless test games skip them, since tests don't use the cache. Each comes in variants, left and right feet sound a little different, and walking uses a heel-and-toe step while running uses a punchier one. Games can play single steps by name, like play("footstep.walk.wood"), and get positional audio and captions like any other sound. Most games will use the Footsteps class instead.

### The Footsteps class (new in 0.6.1)

A Footsteps object owns the walking and running sound, with its own timer, so the game doesn't have to schedule every step itself. The game is still in charge of the game logic, like how squares are laid out and when the player actually moves. Footsteps only controls the sound.

Calling walk with an interval, like 0.5 seconds, starts walking steps at that pace. Calling run does the same with running steps. Calling walk or run again while already moving switches the gait and the timing, and the change takes effect on the next step, so calling run while walking switches straight to running at the new pace. Calling stop ends the steps. Set surface changes the ground, like going from grass to wood, starting with the next step.

The caption shows only when walking or running starts, not on every step, so the caption view never floods.

As built (December 12, 2026): walk and run start stepping right away from standing still. Switching between them keeps the timing, but never waits longer than the new pace. Steps alternate a little left and a little right, like two feet, with a touch of random pan and loudness, which is how the running game told the feet apart. land plays a jump landing. As built (December 13, 2026): a step is captioned only when it starts something new, setting off, switching between walking and running, or stepping onto new ground, and every landing is captioned.

On step callback (optional): a game can give Footsteps a function to call each time a foot lands, if it wants movement locked to the steps. It's optional on purpose. The earlier games let steps and movement drift a little, the way a real person doesn't land a step exactly when they cross into a new square, which sounds more human.

### Sound themes (decided in 0.6.1)

Players can pick a sound theme in the Soundstage settings, like a soft set or a bright set. Themes only cover menu and interface sounds, the ones named ui. something. Footsteps and every other game sound are always chosen by the game, so a game's sound design never changes under it. A game that replaces a ui sound with its own keeps its own version whatever theme the player picks.

### Sound cache (decided in 0.6.1)

Rendering every sound at startup could take a while on a Raspberry Pi, so rendered sounds are cached in the .soundstage folder in the player's home folder, as NumPy .npz files, which hold many named arrays in one file and only read each array when it's asked for. There's one .npz file for the built-in sounds, one for each sound theme, and one for each game, named after the game's title. Splitting them up means changing one game's sounds never rewrites the built-in or theme files.

Each cached sound is stored under a key made from a hash of its recipe, its seed and the sample rate. If a recipe changes, or the mixer starts at a different sample rate, the key no longer matches and the sound renders fresh on its own, so the cache never plays a stale copy. Since every recipe is seeded, a cached sound is exactly what a fresh render would make. WAV-file sounds don't need caching, since they're loaded and resampled once anyway.

How it's built (December 10, 2026): the files live in a cache folder inside .soundstage. Built-in sounds are split by the first part of their name, so the ui sounds go in builtin-ui.npz and the footsteps get their own builtin-footstep.npz, since footsteps are the biggest group and a .npz has to be rewritten whole. Each game's file is game- plus its title. A recipe's fingerprint covers the whole Python file it's written in plus the Synth's code, so changing a helper in the same file counts. A helper in a different file of the game doesn't, and deleting the cache folder starts fresh. Saving drops waves no sound asked for, so old versions don't pile up. A broken or unsaveable cache never stops a game: it prints a note and renders instead.

## Recorder

Good for streaming to YouTube or playing in a podcast, the built-in recorder records timed events, pan information and audio metadata, as well as the game's spoken phrases, so the user's gameplay can be recorded. See the accessible survival game for an existing example. No keystrokes are ever recorded, only exact time events and the data necessary to reconstruct an audio clip with NUMPY.

A working recorder already exists in the accessible survival game (recorder.py), and it gets ported into the framework rather than rewritten. How it works: while recording, every sound and every spoken sentence is logged as a tiny time-stamped event (like sheet music instead of a tape recording). When recording stops, each distinct sentence is voiced with pyttsx3's save_to_file, a spoken watermark with the game's title and artist goes first, followed by three seconds of silence, and everything is mixed into one stereo 32-bit float WAV. Speech placement copies the live voice: sentences queue, and an interrupt or Control cuts the current one and drops the queue. It already handles macOS writing AIFF instead of WAV, by reading both formats by hand.

Changes needed when porting it into the framework:

The mixer hooks into the recorder directly. Since the framework owns the mixer and the Speaker, every game gets recording for free, with no game code needed.

Sounds get explicit names from the mixer. The current version finds names by looking through the sound bank's attributes and matching arrays by their memory id. That works for one game, but the framework's sound registry already knows each sound's name, so the recorder uses that instead.

Sound events need more than a start. Right now a sound event stores when it started, its pan and its gain. The framework mixer has handles that can stop a sound early, loop it, and move it while it plays (a monster walking past). The recorder needs stop events, loop info, and pan and volume changes over time, or the recording won't match what the player heard. Sound variants need logging too, so the recording uses the same footstep the player heard.

The game passes in its title, artist, copyright and recordings folder. The current version reads pyproject.toml and uses a hardcoded Documents folder and default artist. pyproject.toml usually isn't included when a package is installed from PyPI, so the framework takes these from the game info the game passes to the App, plus a recordings folder setting.

Render in chunks instead of all at once. The current version builds the whole track in memory first. A 15-minute game at 44.1 kHz in stereo 32-bit float is about 320 MB, and an hour is about 1.3 GB, which is a problem on the Raspberry Pi. Mixing and writing a few seconds at a time keeps memory small no matter how long the recording is.

Smooth the peak limiter. The current limiter turns each 1024-sample block down by its own amount, so the volume can jump at block edges, which can sound like crackle or pumping when speech and loud sounds overlap. A gain that glides smoothly between blocks fixes this.

Decide what pausing does. With the new pause menu, the recorder should either skip the paused time or keep it. Skipping is probably nicer for YouTube.

Speech settings: if the player changes speech rate or voice mid-recording, the export uses whatever the setting is at the end. The recorder should log rate and voice changes as events too.

Idea for later: since spoken lines and sound captions are both time-stamped events, the recorder could also write a subtitle file next to the WAV, so a YouTube upload gets accurate captions for free.

## Devices, microphone and recording output (phase ten, decided December 14, 2026)

This part is mostly for streamers, YouTubers and podcasters demoing games for blind players. Every game built on the framework gets this accessible recorder and its device settings for free.

Output devices: the player can pick which speakers or headphones the game plays through, and can pick more than one at once, up to three. For example, a streamer plays over their headphones and over a virtual audio cable like BlackHole on macOS at the same time, so their streaming or recording software gets the game's sound while they still hear it.

Microphone: the player can pick an input device for recording. "No microphone" is always one of the choices whenever recording, so nobody has to use a microphone. Microphone capture goes through the sounddevice library under the hood.

Device choices are never remembered (decided): every launch starts fresh, on purpose. If a player picks BlackHole by accident and hears nothing, they can just relaunch the game. On launch, the output is always the system default and the microphone is always "No microphone". These are the only settings in the dialog that aren't saved.

Microphone pass-through: the game can send the live microphone on to another output device, for setups that record in another app like Audacity. Turning it on first gives a safety warning about using speakers, since a microphone near speakers can feed back. If echo or very loud sound is detected anyway, the game stops capturing the microphone, so feedback can't build up.

Recording files: alongside the full mix with everything in it, the recorder saves one separate file each for game sounds, speech, and the live microphone, so they can be lined up and mixed again in an app like Audacity. Every file is the same length and lines up. The spoken watermark comes at the start, so in the separate files the game sounds and the microphone are delayed by the watermark's length, to line up with the mix.

The watermark: as well as the game's title and artist, the spoken watermark says the game's license, like MIT, GPL version 3 or later, or a proprietary license. This comes from the license the game passes to the App.

Output format: a setting picks the format every recording file is saved in. The choices are WAV 32-bit float, WAV 24-bit, WAV 16-bit, FLAC with maximum compression (compression level eight under the hood), FLAC with medium compression (level six), and FLAC with low compression (level four). Unlike the devices, this setting is saved. FLAC only stores whole-number samples (up to 24 bits), so FLAC files are saved as 24-bit, and the limiter has to keep the mix below full scale before converting.

## Keys and input

The framework defines its own key names (like up, down, enter, escape, space, letters and numbers) so games never see pygame key codes. A central keymap lets players rebind keys later.

Settings key (decided in 0.6.1): Command plus Comma on macOS, or Control plus Comma on Windows and Linux, opens the settings dialog from any screen. If a GameArea or Console is running, the game pauses first, the same as opening Settings from the pause menu, and closing the settings dialog returns to wherever the player was. As built (December 14, 2026), it opens the one settings dialog, which holds the game's settings and Soundstage's together (see Settings and saving). Pressing it again while the dialog is open does nothing but play the nothing sound.

Key repeat (decided December 11, 2026): holding a key does nothing extra for the first second. After that, it repeats every 0.25 seconds. Once it has been repeating for 5 seconds, it speeds up to every 0.125 seconds, so long lists scroll faster the longer the key is held. In menus, repeated moves still play their sounds, the move click and the wrap sound, but don't speak each item. Only when the player lets go of the key is the item they landed on spoken, so held arrows never pile up speech. Built December 11, 2026: only the last key pressed repeats, lone modifiers never repeat, and repeats stop if the window loses focus. Menus repeat only Up, Down and first letters, so holding Enter or Escape can't choose or close twice.

## Settings and saving

A framework-level settings.json file, kept in a hidden .soundstage folder in the player's home folder, stores speech rate, volume, bus volumes, verbosity, caption view and sound caption settings, text-only mode, the sound theme, and the Console's history and output limits, shared across every game built on the framework so players set them once. The same .soundstage folder also holds the sound cache (see the Sound Kit). Games can also store their own settings.json and save data through a simple helper.

Game settings (decided December 14, 2026): a game lists its settings when it makes its App, as ListSetting, SliderSetting and BoolSetting, and the framework does the rest. It loads them at startup, shows them in the settings dialog, and saves them to the game's own file in the .soundstage folder, under games and the game's title. A game reads a value with app.settings["Difficulty"]. A setting's name is both what the player hears and its key in the file. Each setting can have a hint, a group, and an on_change function that's called whenever its value changes, but not when the file is loaded at startup, since the game hasn't started yet.

The settings dialog (decided December 14, 2026): there's one settings dialog, SettingsDialog, holding the game's settings first and Soundstage's after. Games never build it. A BoolSetting becomes a checkbox, a SliderSetting a slider and a ListSetting a combo box. Settings are sorted into groups, and a game's settings without a group go in a group named after the game. Settings is in the main menu and the pause menu, just before Quit. Changes are heard right away. OK saves both files and says "Settings saved". Cancel or Escape puts every setting back the way it was when the dialog opened. A file that's missing or broken just leaves the defaults, and a file that can't be saved says "Settings couldn't be saved" instead of crashing. Files are written to a temporary file first and then swapped in, so a crash can't leave a half-written settings file.

Soundstage's settings as built (December 14, 2026): the Audio group has effects, footsteps, ambience, music and interface volume sliders, which move 10 percent a press, Mono assist (off, even and depth) and Mono assist warning (slow, medium and fast). Footsteps volume defaults to 70 percent, which is exactly how loud footsteps were before the setting: the step sounds are made louder by the same amount, so 100 percent is about 3 decibels louder and a landing still peaks just under full volume. The Menus and dialogs group has Wrap sound, Control hints and Hint delay. Hint delay is a combo box with half a second, 0.8 seconds (the default, the wait from before the setting), and 1, 1.5, 2 and 3 seconds. It replaced each object's own hint wait. The Captions group has Caption view and Sound captions.

Volume bell (decided December 14, 2026): opening settings over a running game pauses the game's sounds, so the effects, ambience and music sliders would make no sound there. Moving one of those sliders rings a short bell on that bus, so the player hears how loud it is now. Since December 15, 2026 it rings whenever the settings dialog is open, from the main menu as well as over a paused game, so it works the same everywhere. The bells are named ui.volume.effects, ui.volume.ambience and ui.volume.music, have no caption, and aren't in Learn game sounds. The footsteps slider plays ui.volume.footsteps instead, a single gravel step, since a footstep shows how loud footsteps are better than a bell. The interface volume slider doesn't need one, since its own tick plays on the interface bus. Cancel doesn't ring, since the dialog closes first and the game's own sounds come back at the old volume. The SOUNDSTAGE_CAPTIONS and SOUNDSTAGE_MONO_ASSIST environment variables still override the saved settings for one run. Headless games, like tests, don't read or write settings files unless given a folder.

Mute speech stays out of the settings dialog (decided December 14, 2026). With live changes, checking it would silence the dialog the player is in, and a saved mute could start a game in total silence. It waits for F3 and text-only mode. Speech rate, voice and volume need new Speaker code on every platform, so they're a separate job.

## Testing and working with Claude Code

Headless mode runs with a dummy video driver and a silent test speaker that records every spoken string. Tests can then simulate key presses and assert exactly what was said, for example "pressing down twice on the main menu speaks Options, 2 of 3". In headless mode the mixer also records which sounds played by name, so tests can check, for example, that wrapping in a menu played "ui.menu.wrap".

The repo should include a short guide written for Claude Code explaining the rules (never import pygame in game code, always build from accessible objects, register sounds instead of loading them), so future Claude sessions build games the right way.

Human note: whenever testing speech, make a dummy pygame window that does nothing except speak each key the user types, in a sentence like "you pressed the E key." This is good for testing PYTTSX3 without having to build the entire game at once.

## Rough roadmap

Phase one: Engine, screen stack, key events and the Speaker using pyttsx3's external loop. Learning item before starting: a deep dive on pyttsx3's events (started-utterance, started-word, finished-utterance and error) and the isBusy property, then test whether isBusy goes back to false reliably, including after a stop, on macOS, Windows and the Pi using a dummy pygame window as described above for human testing.

Phase two: the Mixer with WAV and NumPy support, buses and panning, plus the Sound Kit's Synth, sound registry, sound cache and built-in interface sounds. This moved earlier in 0.6 so that menus have their sounds from the very first day.

Phase three: AccessibleObject and the Menu, enough to build a playable main menu, with sound.

Phase four: the GameArea, positional audio, the built-in footsteps and the Footsteps class, and the automatic sound tutorial, then port a small existing game (like the accessible runner) as the real-world test.

Phase five: Dialog and all its controls. Smoke test: a small dice game.

Phase six: the HelpReader and settings persistence.

Phase seven: the Console, which reuses the TextBox from phase five and the reader from phase six. Real-world test: Audible Adventure.

Phase eight: a sample card game built only from menus and dialogs, to prove the "no pygame" promise.

Phase nine: port the Recorder from the accessible survival game, with the changes listed in the Recorder section.

Phase ten: output device and microphone selection, playing on up to three devices at once, microphone pass-through with its feedback safety, separate recording files for sounds, speech and the microphone, the license in the watermark, and the output format setting. See Devices, microphone and recording output.

Phase eleven: procedural ambiences, every one synthesized like the rest of the Sound Kit: river, snowy weather, forest, mountain, rainy weather, city (fake car sounds and no voices), rainy city, thunder with rain, windy weather, big room, medium room, small room, apartment, house, mansion and a DIY recording studio. Entering one announces its zone. Each ambience has its own footstep mix, using every built-in surface somewhere, like snow that's sometimes ice and a forest that's sometimes rocks, and games can use an ambience's footsteps or choose their own. The running game gets them too.

## Open questions summary

Every open question from 0.6 was decided in 0.6.1, along with new ones about footstep captions, fast Console output, control hint timing and the mute speech key.
