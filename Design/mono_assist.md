# MONO Assist

Design for the MONO assist feature in Soundstage Games. It's in its own file because the main design document never said how MONO assist should work. Link to it from design.md.

Status: written December 13, 2026, and built December 14, 2026. The mono mixdown, callouts, sonar, chimes, F2 readout, Control behavior and the warning setting are all built and were tested by ear in examples/mono_assist_demo.py and the running game.

## Who it's for

MONO assist is for players who can't rely on left-right stereo panning. That covers two groups. The first is players who can't wear headphones or are playing on poor speakers: a laptop with bad speakers, one small speaker, or any setup where left and right blur together. The second is players with hearing in only one ear, for whom a sound panned hard to one side can go quiet or disappear completely.

Both groups need the same fix. Sounds must stay audible no matter where they're panned, and position has to be conveyed some other way than stereo.

## Turning it on

MONO assist is one setting in the Soundstage (framework) settings menu, which opens with Command or Control plus Comma. Like every other Soundstage setting, it's saved in the single settings.json file, so every Soundstage game picks it up automatically. Games don't get their own MONO assist setting.

Decided December 13, 2026: it's a single setting with three values, off, even and depth, instead of a toggle plus a separate style setting. That's one control to find, it fits a combo box (Left and Right, or Up and Down, step through the values), and there are no two settings that depend on each other. Even and depth both turn on everything below; they differ only in the mixdown (see Mixdown styles). Even comes right after off, so it's where a player turning MONO assist on lands first.

```json
{
  "mono_assist": "off"
}
```

## What changes when it's on

Four things happen together.

### 1. Mono mixdown

The final output is mixed down to mono, so both channels carry the same signal. Nothing can vanish into a deaf ear or a broken speaker. Panning and pan gliding still run as normal inside the mixer, and the mixdown happens at the very end. That keeps the rest of the audio code unchanged, and lets turning MONO assist off restore normal stereo straight away.

Switching modes fades (decided December 13, 2026): changing between off, even and depth slides every playing sound into the new mix over about 0.3 seconds instead of jumping, and looping sounds that are wide stereo on their own crossfade between their stereo and mono copies instead of cutting and starting over.

### Mixdown styles: even and depth

Decided December 13, 2026, after comparing both by ear. Mono assist has two mixdown styles, and both are kept because they serve different players. They're named for what the player hears, not the math, so nobody needs to know audio engineering to choose.

Even keeps every sound at full loudness wherever it is. It's the first mode after off, because it's the safe choice for players with hearing loss or a single small speaker, who could otherwise miss sounds. Its hint: "Every sound stays at full loudness wherever it is. Best for hearing loss or a single small speaker. For audio engineers, this is an equal power mixdown."

Depth makes sounds off to the side a little quieter, which leaves some of the stereo picture behind, so the player can hear when something moves. Its hint: "Sounds off to the side get a little quieter, so you can hear when something moves away from the middle. For audio engineers, this is an averaged mixdown, about 3 decibels down at hard left or right."

The walk demo's M key steps through off, even and depth to compare them.

### 2. Spoken direction announcements

Named sound sources (see the developer section) get short spoken direction callouts through the normal Soundstage speech system. The speech is designed to be as fast as possible, so each callout is just the source name and a direction, with no filler words. Examples: "monster left", "obstacle front right", "power-up front", "monster behind".

No pauses: MONO assist speech never contains commas or periods, including F2 readouts. Several items are spoken as one run-on sentence so the speech engine doesn't add pauses, which keeps callouts as fast as possible.

The direction words are front, front left, front right, left, right and behind. Behind is deliberately one word with no left or right split, because the player is moving away from it and speed matters more than detail there.

Direction zones (decided December 13, 2026), measured from straight ahead: front is within 15 degrees either side, front left and front right reach out to 60 degrees, left and right to 105 degrees, and behind is everything past that. Each border has about 5 degrees of overlap: a source has to cross clearly into the next zone before its direction changes, so one sitting right on a border doesn't flick back and forth.

When announcements happen: a source is announced when it first comes within its announcement range (see the timing section) and again each time its direction changes, for example from front right to front. It is not repeated while it stays in the same direction.

Leaving and coming back (decided December 13, 2026): a source that drops out of announcement range and later comes back in counts as new, so it plays its priority chime and is announced again.

Cooldown: one second is the minimum gap between announcements, and it counts across the whole game, not per source. If directions change during the cooldown, nothing is spoken right away. When the second runs out, Soundstage gathers every source whose direction changed and speaks them together in one short sentence, in priority order from 5 down to 1, for example "obstacle front left power-up behind". The sentence has no commas or periods, so the speech engine doesn't pause between items. Each source is said once, in its newest direction. Changes that happened in between are dropped, so the player never hears a backlog of stale directions.

### 3. Front sonar

When a named source is in front of the player, a sonar ping plays alongside the speech. Speech says roughly where something is ("power-up front right"). The sonar is a lining-up tool that works like a parking sensor: the closer the object gets to dead center in front, the faster the pings. That lets the player line up with a power-up they want to catch, or steer away from an obstacle.

The sonar also gets louder as the target gets closer, so two things are packed into one sound without overlapping: ping speed means how centered the target is, and loudness means how close it is. Pitch stays the same. Volume changes use the existing volume gliding, so the sonar swells smoothly instead of jumping.

The sonar tracks only one target at a time, and the choice comes from priority. Things to the sides and behind get speech only, with no sonar.

Ping rate (decided December 13, 2026): about 2 pings a second at the outer edge of front left or front right (60 degrees), rising smoothly to about 10 a second dead centre, like a parking sensor. So the sonar covers the front, front left and front right zones. These are starting points to tune by ear in a demo.

### 4. Into-view chime

A short chime plays whenever a named source comes into view, meaning it enters announcement range. It's a heads-up just before the spoken callout. Each priority gets its own chime, with a different pitch and loudness, so the player can tell how serious something is before any speech.

Priority 1 and 2 chimes are low in pitch and quiet. You can just about hear them, but they stay in the background, so a field full of power-ups doesn't turn into wind chimes. Priority 3, 4 and 5 chimes are clearly louder, and each step up is higher in pitch, so priority 5 stands out the most.

Even the loudest chime should have a soft attack, a short fade-in of a few milliseconds instead of an instant click, so priority 5 grabs attention without being startling.

As built: each chime is a short bell with an 8 millisecond fade in, ringing for a quarter of a second (half a second rang on too long, December 14, 2026). Priorities 1 and 2 are low C and E, quiet. Priorities 3, 4 and 5 climb a C major chord an octave up, louder each step. The sonar is a soft sine ping at 1,100 hertz, under a tenth of a second long, which tested well by ear. Its volume is set as each ping starts rather than glided, since pings are so short. Mono assist's sounds show up last in Learn game sounds while mono assist is on.

The chime is a sound, not speech, so it plays straight away even when the spoken callout has to wait for the cooldown or for higher-priority speech.

### Sonar and chime sounds

Soundstage ships default sonar and chime sounds, so every game works out of the box and players can learn one set. A game can include its own replacements if it wants a different feel, like a creepier sonar in a horror game. A game that replaces the chimes has to provide all five priority levels, keeping the same rule: low and quiet for 1 and 2, louder and higher for 3, 4 and 5. These are gameplay sounds, separate from the player's interface sound themes.

### Captions and speech off

MONO assist callouts always appear in the caption view, whether speech is on or off. When speech is turned off with F3, the callouts appear as captions only, and the sonar and chimes keep playing as normal, since they're sounds rather than speech.

## Control key: stop speech, like a screen reader

Control works like stopping a screen reader. Pressing it stops whatever is speaking right now, whether that's a game announcement or a MONO assist callout. Then MONO assist moves on to the next callout waiting in line, highest priority first. Nothing else changes: Control doesn't mute MONO assist, doesn't clear the line, and doesn't stop new callouts from coming in. Waiting game speech, like a speed announcement, is dropped, the way a screen reader drops it (decided December 14, 2026).

If nothing is speaking, Control does nothing.

## F2: where am I?

F2 is the Soundstage "where am I?" key. When MONO assist is off, it just says the name of the current area, like "main game area".

When MONO assist is on, F2 first reads every named source currently in range with its direction, from priority 5 down to priority 1, and then says the area name. Example: "obstacle behind main game area". If nothing is in range, it says "nothing in view main game area". F2 ignores the cooldown, since the player asked for it.

## MONO assist speech comes first

MONO assist speech always gets high priority over other game speech, because it tells the player about things that can make them lose.

A new callout interrupts whatever is being spoken only when that speech is lower priority. If the current speech is the same priority or higher, the new callout waits for it to finish and then goes next. So a priority 5 "obstacle front" cuts off a priority 2 "power-up left", but a priority 2 callout never cuts off a priority 5 one.

Arrow keys do not interrupt MONO assist callouts. Players hold arrows down to move during gameplay, and if arrows stopped speech, every callout would get cut off. This is an exception to the general Soundstage rule where Control and the arrow keys stop speech, and it applies only to MONO assist callouts in the game area. Menus and dialogs keep the normal rule.

## Priority

Each named sound source has a priority from 1 to 5, and 5 is the highest. The game developer sets priorities, not the player. A typical runner game sets obstacles above power-ups, because hitting an obstacle can lose you the game while missing a power-up just costs a bonus.

Priority decides two things. It decides which front object the sonar locks onto when several are in front at once. It also decides which announcement is spoken first when several are waiting at the end of a cooldown.

Ties: when two sources share the same priority, the one the player will reach sooner wins. It gets the sonar and is spoken first.

## Timing: announce by time to contact, not distance

A source enters announcement range based on how soon the player will reach it, not on raw distance. The rule is to announce when contact is about two seconds away. This value is a starting point to tune by playtesting.

Time to contact is the distance divided by how fast the gap is shrinking. Soundstage works out that speed by itself from how the player and the source move each frame, so games don't pass speeds in.

Things that aren't getting closer (decided December 13, 2026): a source the player isn't closing in on has no time to contact, like a monster standing still while the player stands still. So there's also a fallback distance: anything within it is announced whether or not it's moving. It's 3 units unless the game sets its own.

Because the rule works in time, it adapts to movement speed automatically. A running player reaches things sooner, so they hear about them from farther away. A walking player hears about them later, when they're closer. This fits the existing Footsteps walk and run states without needing separate distance settings.

### Warning time setting

Players choose a warning time of slow, medium or fast, to match how they play. It's a Soundstage setting in settings.json, so it carries across games. Slow gives the most warning, meaning callouts come earliest, and fast gives the least.

```json
{
  "mono_assist_warning": "medium"
}
```

Each game decides what slow, medium and fast actually mean in time to contact, because a fast runner and a slow survival game need different numbers. If a game doesn't set its own values, Soundstage falls back to defaults: slow 4 seconds, medium 2.5 seconds, fast 1.25 seconds. Decided December 14, 2026, after playtesting: the first defaults of 3, 2 and 1 seconds worked, but the three settings sounded alike, so they were spread further apart.

As built, a source already in range only leaves once it's a quarter further out than the way in, by time or distance, so one sitting right at the edge doesn't chime over and over. Closing speed is smoothed over about half a second, so games that move things a square at a time still get a steady time to contact. A source passing well off to the side may never get close enough in time to be announced, which is on purpose, since the player won't hit it.

## Developer side

When a game creates a sound source, it can give the source two extra values. The first is a short spoken name, like "monster", "obstacle" or "power-up". The second is a priority from 1 to 5.

As built (decided December 14, 2026), there are two ways. area.track(name, x, y, priority) makes a named source the game moves and removes itself, which suits games that play short repeating pings, like the running game. play_at(..., callout=name, priority=...) names a sound with one long sound, and the source moves and stops with it.

A source with a name takes part in MONO assist announcements and sonar. A source without a name, like ambience, music or footsteps, is simply mixed down to mono and never announced. Games don't need any special code paths for MONO assist. They describe their sources once, and Soundstage handles the rest whenever the player has MONO assist set to even or depth.

## Open questions

1. Mixdown level: summing left and right can clip, so we need to choose between averaging the channels and a constant-power mixdown. Decided December 13, 2026: keep both, as two styles players choose between (see Mixdown styles above). Sounds that are wide stereo on their own are folded to one channel and scaled back to their original peak, so neither style can clip.
