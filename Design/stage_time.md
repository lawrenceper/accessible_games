# Stage Time, Parental Controls and Content Notes

Design for Soundstage Games. Status: draft for review. Build this after the first working version of the framework is finished.

## How to read this document

Everything stated plainly is a decision. Anything that starts with the word "Proposed" fills a gap that has not been decided yet, and needs a yes from the project owner before it is built. There are no other open questions. This document uses headings and short paragraphs, with no tables or bullet lists, so it reads cleanly in a screen reader. Please keep it that way when editing.

## What this is for

Parents have concerns about games. This gives them useful answers without spying on anyone.

There are three parts. Stage Time is the well-being feature: play time, friendly reminders and hearing safety. It is for any player, including an adult who wants a nudge to take a break. Parental controls add a lock on top of Stage Time. Content notes are plain-language descriptions of what is in a game, so a parent knows what they are allowing.

## Ground rules

Stage Time and parental controls are opt-in and off by default.

Nothing leaves the device. No telemetry, no accounts, no password reset by email. The game and the timekeeper, described below, talk through a local channel that exists only inside the computer: a Unix socket on Mac and Linux, and a named pipe on Windows. Never open an internet socket, not even on localhost. A test should enforce that.

The tone is kind. Stage Time never says "you are not allowed to play" and never uses the word "warning" in anything the player hears.

Everything spoken also appears in the caption view, so it still works when speech is turned off with F3.

## What the lock can and cannot do

Documentation must be honest with parents. This is a speed bump and a conversation starter, not a vault.

Soundstage is open source Python. Someone who can edit the installed package can remove the check. The timekeeper protects the rules, the password hash and the play log. It cannot protect the game's own code. A child who runs a changed copy of a game that never contacts the timekeeper will not be timed. Closing that gap is a job for the operating system's own parental controls.

The lock only means something when the child uses a standard, non-admin account on the computer. If the child's account is an admin account, they can change the rules. Proposed: when setup finds that the chosen child account is an admin, it says so in plain words and explains how to fix it, but still lets the parent continue.

## First launch

Soundstage mentions the feature once, on its first launch, in one short line that can be skipped with a key. It is never repeated.

Proposed wording: "Soundstage has optional break reminders and parental controls. You can find them in settings."

## Play time

Play time is shared across all Soundstage games, unless a limit covers only certain games. Closing one game and opening another does not reset the clock.

When parental controls are on, the timekeeper measures play time. When a player uses Stage Time on their own, the game measures it.

Either way, measure session length with `time.monotonic()`, so changing the computer's clock during play has no effect. Use the normal clock only to decide which day the time belongs to.

Proposed: save play time once a minute and at the end of a session, so a crash loses at most a minute. Write to a temporary file and then replace the old one, so a crash cannot leave a half-written log. If two games are open at once, overlapping time counts once. Time spent in the pause menu does not count.

## Named time limits

A parent can create a time limit and give it a name, such as "School nights" or "Summer break". The idea is familiar from phone app limits, but the design, wording and code here are Soundstage's own.

Each limit has a schedule, and there are four to choose from. "Every day" uses the same amount of time each day. "Weekdays and weekends" uses one amount for weekdays and another for weekend days. "Certain days" lets the parent pick the days and uses one amount for each of them. "Whole week" gives one amount for the entire week, and the player can spread it out however they like.

Proposed: a child can have more than one limit, and each can be turned on or off without deleting it. That way "Summer break" can wait until summer. Each limit covers all Soundstage games unless the parent picks certain games for it. When several limits apply at once, the one with the least time left wins. For example, with one hour a day and five hours a week, a child who has already played five hours that week is done, even if they have not played today.

Proposed: the setup dialog asks for the name, then the schedule in a combo box, then only the spin boxes that schedule needs. If the parent leaves the name blank, Soundstage suggests one, such as "Every day limit". Two limits for the same child cannot share a name. Before saving, read the whole limit back in one sentence, as in "School nights. Weekdays, 1 hour. Weekends, 2 hours. All games."

Proposed: the list of limits reads each one the same way, with its name first and whether it is on or off last, so a parent can move through them quickly with the arrow keys.

Proposed: weekend days are Saturday and Sunday by default, and a parent can change them, because weekends differ between countries. Weeks start on Monday by default, so a weekend is not split across two weeks. Days and weeks both start at the hour the parent picked.

When a player asks how much time is left, say the amount and the name of the limit that will run out first, as in "25 minutes left, School nights".

A player using Stage Time without parental controls can create named limits for themselves in the same way.

## Off-Stage Hours

Off-Stage Hours are times when the stage is closed, such as bedtime or homework time. A time limit controls how long someone plays. Off-Stage Hours control when they can play.

They work the same way as named limits. A parent can create as many as they need, give each one a name, such as "Bedtime" or "Homework", and turn each one on or off without deleting it. Each has a start time, an end time and a schedule: every day, weekdays and weekends, or certain days. Weekdays and weekends can have different start and end times.

The same reminders come at 10, 5 and 1 minute before Off-Stage Hours begin. When they begin, the parent's finish-the-round choice applies, just as it does when a time limit runs out.

Proposed message: "The stage is closed for now. It opens again at 7 AM." Always say when it opens. The same message plays if the player starts a game during Off-Stage Hours. If the parent wrote or recorded a custom message, play that first and then say the opening time.

Proposed: hours can run past midnight, as in 8 PM to 7 AM. They belong to the calendar day they start on, so a Friday bedtime runs into Saturday morning. If two sets overlap or touch, treat them as one long closed time, and announce when the whole stretch ends. The start and end cannot be the same time.

Proposed: Off-Stage Hours and time limits are both checked, and whichever comes first ends play. When a player asks how much time is left, the answer names it, as in "15 minutes left, Bedtime".

Proposed: a parent can type the parental password to open the stage for a set number of minutes. That time still goes in the play log. It is also how a parent allows play when a time limit has already run out, so one password entry covers both.

With parental controls on, the timekeeper decides using the computer's own clock and time zone, never a time sent by the game. A child's standard account should not be able to change that clock, and setup should check this and tell the parent if it can.

Proposed: start and end times each use an hour spin box and a minute spin box. The hour speaks morning or evening along with the number, as in "8 PM", or uses the 24-hour clock if the computer does. Before saving, read everything back, as in "Bedtime. Every day, 8 PM to 7 AM the next morning."

A player using Stage Time without parental controls can set Off-Stage Hours for themselves. They get the reminders and the message, and can carry on if they want to.

## When a new day starts

The daily total starts over at midnight by default. A parent can pick a different hour. For example, choosing 4 AM means that a child who is still up at midnight does not suddenly get a fresh batch of time.

With parental controls on, only a parent can change this. A player using Stage Time on their own can pick the hour in the Stage Time settings.

Proposed: choose the hour with a spin box that speaks the time in full, as in "4 AM", and says "midnight" and "noon" instead of 12 AM and 12 PM. Use the computer's local time, including daylight saving changes. If a session is running when the new day starts, the time before that moment counts toward the old day and the time after it counts toward the new one. Changing the hour takes effect after the current day ends, so a change never hands out extra time by accident.

## Reminders

Reminders come at 10 minutes, 5 minutes and 1 minute left. Each is a soft chime plus speech, so a player with speech off still hears something. The wording follows this pattern: "Five minutes left on stage."

Reminders must not talk over something the player needs to survive. Proposed: the chime plays right away, and the speech waits for any current gameplay callout, including MONO assist, to finish.

Proposed: if a session starts with less than 10 minutes left, say the time left at the start and skip the reminders that have already passed.

## When time runs out

Soundstage owns the time-up message. A game cannot replace it, so it is always kind.

The default message is: "That's a wrap for today! Great show. The stage will be ready for you next time."

A parent can replace it with their own message, either typed or recorded in their own voice, such as "Dinner time, buddy!" Proposed: limit recordings to 15 seconds, and store them in the admin-only folder beside the rules file so they cannot be swapped.

The parent chooses what happens at zero. Either the game stops there, or the player gets to finish the round. Finishing a round has a maximum extra time, so a round cannot go on forever. Proposed default for that maximum: 5 minutes.

Soundstage cannot guess when a round ends, so the game has to report it. If a game never reports rounds, treat it as stopping at zero.

Stopping means pausing. The game stays open behind the message and nothing is lost while it remains open. A save system is a separate feature that has to be built first before progress can survive closing the game. Quitting must always work, and the player must never be trapped on the time-up screen.

For a player using Stage Time without parental controls, the same message plays as a reminder, and they can carry on if they want to.

Proposed: a parent can add more time from the time-up screen by typing the parental password. The timekeeper checks the password and records the extra time. It applies to every limit that has run out, lasts for the current day, needs no admin prompt, and gives the password an everyday job.

## Play log

When parental controls are on, the child must not be able to change or delete the log. The timekeeper keeps it, outside the child's folder, and is the only program that writes to it.

Both the parent and the child can listen to it. Seeing the same numbers makes it feel less like spying. A child hears only their own log, not a brother's or sister's.

When a player uses Stage Time on their own, there is no timekeeper. The log stays in their own `.soundstage` folder, and they can erase it whenever they like.

Keep only what is needed: the date, the game title, how long it was played, and any sudden loud sounds that were caught. Proposed: delete entries older than 30 days automatically.

## The timekeeper

The decision is that the child cannot tamper with the log. The way to do it, described in this section, is proposed.

A game runs as the child, so anything the game can write, the child can write too. Signing or encrypting the log does not help, because the game would need the key and the child could read it. The log has to be written by a program that does not run as the child.

That program is the timekeeper, a very small background service. Parental setup installs it, and turning parental controls off removes it. Players who never turn on parental controls never have it.

It works like a referee with a stopwatch. When a game starts, it connects to the timekeeper, and the stopwatch starts. When the connection closes, the stopwatch stops. This covers quitting, crashing and force quitting the same way, because the operating system closes the connection in every case.

The game can ask for only a few things: start, pause, resume, time left, read my log, ask whether the recorder is allowed, get the volume cap, report a sudden loud sound, and check a parental password to add time or approve a game. There is no request to erase time, lower the total or edit the log.

The timekeeper never believes a game about who is playing. It asks the operating system which account is on the other end of the connection. On Linux that is `SO_PEERCRED`. On Mac it is `LOCAL_PEERCRED`. On Windows it is the account behind the named pipe client.

Run it under its own limited account, not as root. On Linux use a systemd service, on Mac a launchd daemon, and on Windows a task that starts with the computer. Set each to restart if it stops. A standard account cannot stop it.

Treat every message as untrusted. Use short JSON messages with a size limit, reject anything unexpected, limit the number of connections per account, and never use `pickle`. Python's `multiprocessing` connections unpickle data in `recv` on every platform, so use only `recv_bytes`. Use only the standard library.

The timekeeper's code, and the Python that runs it, must be somewhere the child cannot change. Setup copies the code into an admin-only folder and checks the Python installation before continuing.

If parental controls are on and the timekeeper does not answer, try again for a few seconds. If it still does not answer, the game says: "Stage Time needs a grown-up's help before the show can start." The parent repairs it from setup. Starting the game without a timer would turn a fault into a loophole.

## Knowing who is playing

Families sharing a computer use separate operating system accounts. Each account already has its own `.soundstage` folder. Soundstage does not add its own profiles.

The timekeeper identifies accounts as described above. Everywhere else, on Mac and Linux, use `os.getuid()` and look up the name with the `pwd` module. Do not use `getpass.getuser()`, because it trusts environment variables that a player can change.

On Windows, `os.getuid()` and `pwd` do not exist. Proposed: call the Windows `GetUserNameW` function through `ctypes`. This needs testing on a real Windows machine.

## Where parental rules are stored

Rules live outside the player's folder. A standard account can neither read nor change them. The timekeeper reads them and tells the game only what it needs, such as the time left and the time-up message.

On Mac: `/Library/Application Support/Soundstage`.

On Linux: `/etc/soundstage`.

On Windows: a `Soundstage` folder inside ProgramData. Standard users can create files in ProgramData by default, so setup must lock the folder's permissions.

All parental control settings live in one file inside the Soundstage folder, called the rules file in this document. It holds the password hash, the recovery phrase hash, the named time limits, the Off-Stage Hours, the hour a new day starts, the volume cap, the finish-the-round choice, whether the recorder is allowed and the typed custom message, for every account that has limits. Ordinary Stage Time settings stay in the normal Soundstage `settings.json`.

Proposed: name it `parental_controls.json`. Avoid a name ending in `.lock`, because programmers and cleanup tools treat those as temporary files that are safe to delete. A recorded message is audio, so it sits beside the rules file as a WAV, and the rules file says which one to play.

The helper replaces the whole file in one step, by writing a temporary file in the same folder and then renaming it. An interrupted save then leaves the old rules in place.

If the rules file exists but cannot be read or is damaged, do not crash and do not silently turn controls off. Say that the parental settings need attention.

## Where play logs and approved games are stored

Each child has their own play log file, named after their account on the computer, followed by `_playlog.json`. For an account called `sam`, the file is `sam_playlog.json`. Only the timekeeper writes to these files.

Proposed: use the account name and never ask for the child's real name. Store the account's ID number inside the file and trust that over the file name, so renaming an account does not lose its log or mix it up with another. Replace any character in the account name that is not safe in a file name.

Proposed: keep the logs in a data folder that only the timekeeper can write, apart from the rules file. On Linux that is `/var/lib/soundstage`. On Mac and Windows it is a `data` folder inside the Soundstage folder. The approved games list goes there too, as `approved_games.json`, so a parent can approve a game with the parental password and no admin prompt.

## Setting up, and the admin prompt

Soundstage never asks for, sees or stores the computer's admin password. A small helper writes the rules and installs or removes the timekeeper, and nothing else. The operating system shows its own prompt. On Mac use `osascript` with administrator privileges, on Linux use `pkexec`, and on Windows use the `runas` verb, which brings up User Account Control.

Getting through that prompt is also what shows the person is an adult in charge of the computer.

The helper runs with full power, so it needs strict rules. It uses only the standard library. It writes only to fixed places and never accepts a path from outside. It checks that everything it receives is valid before writing. It never receives the plain password or recovery phrase, only their hashes.

There is one serious risk. If Soundstage is installed somewhere the child can edit, the child could change the helper, and then a parent's admin password would run the child's version. Proposed: parents run setup from their own account, using their own installation, and pick which account the limits apply to. Setup should refuse to run the helper when a different standard user could have edited it.

On Linux, `pkexec` needs a desktop password agent, which a minimal or headless system may not have. Proposed: when it is missing, explain that and give the parent a `sudo` command to run instead.

The system prompts must be tested by ear with VoiceOver, Orca and NVDA. Do not assume they read well.

## Spin boxes for setting time

Soundstage dialogs need a new control, the spin box, for choosing a number. Parental setup uses it to set times. It is a general framework control that any game can use, so it also belongs in the main design document.

A spin box has a name, a value, a unit, a lowest value, a highest value and a step. Tab moves to it like any other control.

Proposed keys: Up and Down change the value by one step. Page Up and Page Down change it by a larger step. Home and End jump to the lowest and highest values. Typing digits sets the value directly, and Backspace fixes a mistake.

Proposed speech: landing on it says the name, the value with its unit, and then "spin box", as in "Minutes, 30 minutes, spin box". After that, each change says only the new value with its unit. A new key press interrupts the old speech, so holding an arrow key does not build up a queue. At either end, play a soft sound and repeat the value. Do not wrap around, because going from the highest value to the lowest by accident is easy to miss by ear.

A typed number is checked when the player leaves the spin box or presses Enter. If it is too high or too low, move it to the nearest allowed value and say so.

Proposed for a daily amount: one spin box for hours, from 0 to 23, and one for minutes, from 0 to 59. Up and Down move the minutes by 5, and typing can set any minute. For a whole week amount, hours go up to 167. Turning a limit on or off is a separate control, so zero never has to mean "no limit". Do not accept zero hours and zero minutes.

The maximum extra time for finishing a round, and the extra time a parent adds, use a minutes spin box too.

## Password

The password is never stored. Soundstage stores a salted hash made with `hashlib.scrypt`, which is in the Python standard library. To check a password, hash what was typed with the same salt and compare using `hmac.compare_digest`.

Only the timekeeper and an admin can read the hash, so a child cannot copy it and guess offline. Keep the hash slow anyway, in case the file ever leaks. Proposed: require at least 8 characters.

Starting settings are n = 2 to the power of 17, r = 8, p = 1, with a fresh 16-byte random salt each time. Python's default memory allowance is too small for these, so `maxmem` must be raised or the call will fail. Store the settings beside the hash so they can be increased later.

```python
import hashlib
import hmac
import secrets

N, R, P = 2**17, 8, 1
MAXMEM = 256 * 1024 * 1024


def hash_secret(secret: str) -> dict:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        secret.encode("utf-8"), salt=salt, n=N, r=R, p=P, maxmem=MAXMEM
    )
    return {"n": N, "r": R, "p": P, "salt": salt.hex(), "hash": digest.hex()}


def check_secret(secret: str, record: dict) -> bool:
    digest = hashlib.scrypt(
        secret.encode("utf-8"),
        salt=bytes.fromhex(record["salt"]),
        n=record["n"],
        r=record["r"],
        p=record["p"],
        maxmem=MAXMEM,
    )
    return hmac.compare_digest(digest, bytes.fromhex(record["hash"]))
```

Hashing is slow on purpose, and slower on a Raspberry Pi. The game must wait for the answer on a worker thread, so the frame loop keeps going and speech does not freeze.

Use the existing password field, with its typing beeps and character count. After several wrong tries, make the player wait. Proposed: five tries, then a one-minute wait. The timekeeper does the counting, so restarting the game does not reset it.

## Recovery phrase

There is no server, so there is no reset email. At setup, Soundstage gives the parent four random words, such as "piano river candle moon". It is hashed the same way as the password and is never stored in plain form.

Pick words with the `secrets` module, never `random`. The strength comes from the size of the list, so use a large one. Proposed: the EFF long word list, which has 7,776 words. Check its license and add the required credit.

When checking a phrase, ignore capital letters and extra spaces.

The phrase is spoken aloud, so first tell the parent that it is about to be read out, and wait for a key press. Let them repeat it, move through it word by word, and hear each word spelled. Then ask them to type it back, to be sure they have it.

Using the phrase lets the parent choose a new password and gives them a new phrase. Saving the new password still goes through the admin prompt, because the rules folder is admin-only.

Deleting or resetting the player's `.soundstage` folder does not remove parental controls, because the rules are not kept there.

## Content notes

Every game must declare its content notes. If it does not, Soundstage raises an exception and the game does not start. This applies whether or not parental controls are on. A game with nothing to declare must say so on purpose.

Content notes are part of the game info a game passes to its App, next to its title, artist, copyright and license. The license is one of Soundstage's own License values, described in [recorder.md](recorder.md).

Proposed shape:

```python
app = App(
    "Night Runner",
    artist="Example Studio",
    copyright="2026 Example Studio",
    license=License.MIT,
    content_notes=[ContentNote.SCARY_SOUNDS, ContentNote.BEING_CHASED],
)

app = App(..., content_notes=ContentNote.NONE)

# Leaving content_notes out raises MissingContentNotesError.
```

The error should tell the developer exactly how to fix it.

Proposed first set of notes: scary sounds, sudden loud sounds, being chased, cartoon violence, realistic violence, strong language, gambling themes, and sad or upsetting themes. Use a fixed set, so notes mean the same thing in every game, plus one optional sentence of detail.

Do not use letters, names or symbols that look like ESRB or PEGI ratings. Those are trademarked and come from a formal review. These are the developer's own description, and the parent should be told that.

A parent can hear a game's notes before allowing it. Proposed: when parental controls are on, a game the parent has not allowed for that child says that a parent needs to approve it first, and if its notes change later, the parent is asked again.

An exception catches a missing declaration. It cannot catch a dishonest one.

## Recorder permission

Parents can allow or disallow the Soundstage recorder for each child. The recorder has its own design document, [recorder.md](recorder.md). This section covers only the permission.

The recorder asks the timekeeper for permission before it starts. When it is not allowed, it does not open any audio input or create any file. It says so kindly and returns the player to the game.

Proposed wording: "The recorder is off for now. A grown-up can turn it on."

Proposed: when a parent first turns on parental controls, the recorder starts as not allowed, and setup asks about it. When parental controls are off, this permission does nothing and the recorder works as normal.

## Hearing safety

Players may wear headphones for hours. Hearing safety is part of Stage Time. It measures the real audio instead of trusting what the developer declared.

Every game sound passes through the Soundstage mixer, so the mixer tracks two running loudness levels: a slow one for the overall mix and a fast one for right now. When the fast level jumps far above the slow one, that is a sudden loud sound.

When one is caught, Soundstage does both things. It softens the sound as it plays, like a limiter, and it records it in the play log so the parent knows. If a game did not declare sudden loud sounds but keeps producing them, tell the parent that too.

Proposed starting values, to be tuned by ear: a fast window of 50 milliseconds, a slow window of 3 seconds, and a jump of 12 decibels. Give the slow level a minimum floor. Without it, the first sound after silence would always count as a jump. Work on whole audio blocks before they are sent out, so the sound is turned down before it is heard and not after. Smooth the gain changes to avoid clicks.

Two limits belong in the documentation. Soundstage knows how loud the digital audio is, but not how loud it is in someone's ears, because that depends on their headphones and system volume. Never claim a safe decibel level. Also, system speech does not pass through the mixer, so it is not measured or softened.

## Volume cap

The volume cap is a hard limit on how loud Soundstage's own sound can get. It is off by default. With parental controls on, only a parent can change it. A player using Stage Time on their own can set a cap and change it whenever they like.

A hard limit was chosen over a spoken reminder because a reminder is easy to ignore, and talking over a loud game adds more noise.

Proposed: set the cap with a spin box from 10 to 100 percent, in steps of 5. Play a short sample sound at the new level after each change, so the parent can judge it by ear.

Proposed: apply the cap as the very last step in the mixer, after sudden loud sounds have been softened, so no game, setting or sound theme can go past it. Limit the finished audio itself and not only the volume slider, because many quiet sounds can add up to a loud one. If a player tries to raise the volume past the cap, play the same soft sound used at the end of a spin box and say "That's as loud as it goes."

The documentation must be clear about what the cap does not do. It controls only sound that passes through the Soundstage mixer. It does not control the computer's volume, the headphones or speakers, or other programs. System speech has its own volume setting and is not capped. A percentage is not a promise that a level is safe for someone's hearing.

## Suggested build order

Start with content notes, because they are small and every game needs them. Build the spin box early too, because it is a framework control with no dependency on the rest. Next build play time, the log and reminders for Stage Time alone. Then add hearing safety and the volume cap in the mixer. After that, build hashing, the recovery phrase and the rules file with its tests. Then build the timekeeper, and after it the admin helper and parental setup. Do Linux first, then Mac, then Windows. Windows needs a real machine and a tester, so leave parental controls out of the Windows version until that has happened. Have a person with security experience review the timekeeper and the helper before release.

## Tests that matter most

Missing content notes raise the right error, and an explicit "none" does not. Play time carries over between two games. Each of the four schedules counts correctly, and when several limits apply, the one with the least time left wins. A limit that is turned off has no effect. Off-Stage Hours work across midnight, across daylight saving changes and when two sets overlap, and the message gives the right opening time. A session that crosses the start of a new day is split between the two days, and changing the start hour does not give extra time. Reminders fire once each, at the right moments. The correct password passes, a wrong one fails, and two hashes of the same password differ. Neither the password nor the recovery phrase ever appears in a file, a log or an error message. A standard account cannot read or change the rules file. A standard account cannot read, change or delete the play log file directly, and cannot stop the timekeeper. A game that claims to be another account is still counted under its real one. Force quitting a game still saves its time. Broken or oversized messages do not crash the timekeeper. A damaged rules file does not turn controls off. A sudden loud sound is softened and logged, and a normal first sound after silence is not. When the recorder is not allowed, it opens no audio input and creates no file. With a volume cap set, the final audio never goes past it, even when many sounds play at once. Spin boxes stop at both ends, correct typed values that are out of range, and speak the unit with every change. No internet sockets are ever opened.
