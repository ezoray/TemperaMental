# Tempera hardware test: record, save and replay

A short session with the real Tempera to check the parts that have only been tested with simulated notes. Test
numbers in brackets refer to the list in [MidiClockRedesign.md](MidiClockRedesign.md), section 1. About 20 minutes.

**Watch the MIDI monitor while you go.** Incoming messages flash on the display's message line in words, e.g. "In: Tempera
placed an emitter, track 1 row 1", and everything is logged with timings to `midi-monitor.log` (the previous run is kept as
`midi-monitor.prev.log`). **Setup › Log › Show MIDI log file** opens the folder they're in: on a Mac
`~/Library/Application Support/com.ezoray.TemperaMental/` for a build, or
`~/Library/Application Support/com_ezoray/TemperaMental/` when the app runs in the Unity Editor. In the log Tempera notes
are labelled, e.g. `Tempera: place track 1 row 1 (cell 0)`, `Tempera: select Green`, `Tempera: remove …`. Track 1 is the
left column and row 1 the top row.

## Setup

1. **Tempera**
   - Main MIDI channel: the app's MIDI channel (app: **Setup › Settings**, Tempera, MIDI channel, default 1). This is
     how the app plays to the Tempera.
   - Control MIDI channel: **Out**, on a different channel. Use 16, or whatever the app's **Setup › Settings** shows as
     the Control channel.
   - Clock source: Internal (this test uses the app's own clock).
   - Load a canvas you know, and note its name: playback needs the same canvas loaded.
2. **App**
   - Header: **In** and **Out** both set to the Tempera. **Record** › Status then reads `Listening to <the Tempera's port>
     on Control channel 16`.
   - **Compose** page, Drawing: Follow Tempera **On**.
   - **Record** page, Recording: Mode **Replace**, Trigger **Touch**, Start from **Clear**, Length **Off**. Timing:
     Count-in **Off**, Touch starts **At the press**, Quantise **Off**. Voice: Hold **Off**.
   - **Play** page, Clock: Mode **Internal**.

## Steps

Stopped and not recording for steps 1–5: Follow Tempera mirrors each change onto the app's grid.

| # | Do this on the Tempera | Expect | If not, it means |
|---|---|---|---|
| 1 | Place an emitter in the top-left cell, then the bottom-right, then column 3 row 5 | The app's grid shows the same cells. The monitor shows `place track 1 row 1 (cell 0)`, `place track 8 row 8 (cell 63)`, `place track 3 row 5 (cell 20)` | The cell mapping is off: note whether it's mirrored up/down or left/right |
| 2 | Pick Green **without placing**, wait, then place one *(2)* | `select Green` appears as soon as you pick it; the placed emitter is green in the app | The colour is only sent with a placement, or not at all |
| 3 | Pick Red and place straight away, several times quickly *(11)* | Each burst is `select Red` then `place …`, and the app shows red | A place arrived before its select: placements could get the wrong colour |
| 4 | Remove an emitter the usual way, then drag a finger across a row *(4)* | `remove …` for the removal; the drag shows a run of places and removes, and the app's grid ends up matching | Note anything that doesn't appear, or appears twice |
| 5 | Use Clear All (Round + button on the Emitters page) on a few emitters; then try Latch if you use it *(3)* | A `remove …` for every emitter, and the app's grid clears | If nothing arrives, recordings can't capture Clear All or Latch, and replay would keep those emitters |
| 6 | In the app, draw an emitter with the mouse *(1)* | The monitor shows the OUT CCs. Note whether an IN `place …` note follows straight after (an echo) | Both are handled; just report which |

**The loop (steps 7–10)**

| # | Do this | Expect |
|---|---|---|
| 7 | Place emitters of **all four colours** on the Tempera, then press **● Record** (bottom right) on the app's Record page | Record flashes red, Status reads `Armed: waiting for a touch` (the status line `Armed: Touch`), and the Tempera clears **every colour**. The monitor shows a single OUT `clear all` (the app now sends it once, not once per colour; if some colours stay, tell me) |
| 8 | Play a phrase on the Tempera for about 8 beats: a few placements, a colour change, a drag and a removal | The first placement starts recording (Record stays red, Status `Recording beat N`, the status line `Rec Replace`). Frames appear as the playhead moves |
| 9 | Press **Record** to stop, then **Stop**. **Save…** the frames to a file (in Takes, or on the Compose page, in Frames) | The frame count matches the beats you played |
| 10 | Clear the Tempera, then **Delete all frames** in the app (Compose page, over the Sequence strip), **Load…** the file, turn **Hold** on and press **Play** | The Tempera replays the phrase: same cells, colours and timing. Listen as well as watch (Hold gives it a note to sound) |

**Optional**, if those pass:
- Overdub with Loop on: play over a looping recording. Your additions should come back on the next pass, and the app's
  own playback shouldn't be recorded twice.
- Overdub on a few empty frames, Trigger **Touch**, Loop off, 40 BPM, Click on: press **● Record**, then place one emitter
  between two clicks. It should stay on the Tempera while the first beat plays and go as the second begins, and the app's
  grid should show the same.
- Trigger **Start** with a DAW sending clock and Start to the app (Clock **Receive**). Recording should begin on the
  DAW's first beat *(9, 12)*.
- Control channel on the **same** channel as the main channel: does anything clash? *(8)*

## Notes, canvas and Hold (if those pass)

Tempera: Overlay Keyboard on, **Send MIDI notes** on, keyboard channel not the Control channel.

| # | Do this | Expect |
|---|---|---|
| 11 | Play a few notes on the Overlay Keyboard | The monitor shows `NoteOn`/`NoteOff` on the keyboard's channel, with velocity |
| 12 | Use the keyboard's **Hold**, then **Clear** | One Note On per held note, and a Note Off for each on Clear (note what arrives) |
| 13 | Record (Replace) while holding a note and placing emitters, stop, save, reload, play | The replay sounds: the held note starts with frame 1 and the emitters move as played |
| 14 | On the **Compose** or **Play** page, step **Canvas** (− +, on the right, in the same place on both) to a number and wait | After a moment the Tempera loads that canvas (the nth in its current folder) |
| 15 | Save with a canvas set, load another canvas on the Tempera, then load the file | The file's canvas loads on the Tempera |
| 16 | Turn **Hold** on (bottom right, with Play, Stop and Record) with emitters placed | The Tempera sounds without touching it; Hold off silences it |

## Version 2.0 additions (if those pass)

| # | Do this | Expect |
|---|---|---|
| 17 | Play a pattern with Hold on, then on the Play page mute a colour (Alt+1 to Alt+4, on a Mac Option+1 to Option+4), then unmute it | That colour's emitters leave the Tempera and come back; the others carry on |
| 18 | On the Sound page move Blue Volume, Filter cutoff and Reverb mix | The Tempera's sound follows each slider (the monitor shows CC 40, 24 and 19 on the MIDI channel) |
| 19 | Save with some Sound values set, change them on the Tempera, load the file | The file's values come back on the Tempera |
| 20 | Record with Trigger Now, Count-in 1 bar, and on the Play page Clock Mode **Send**, Clock to **Same as Out** (the Tempera) | Four clicks, then recording starts; the Tempera's own tempo display stays steady through the count-in |
| 21 | Click **On** (Tempo), play at 120 BPM alongside the Tempera's own metronome or a DAW | The clicks line up with the beats |

## More 2.0 additions (if those pass)

| # | Do this | Expect |
|---|---|---|
| 22 | Sound page, Frame chosen (top right): frame 1 Filter cutoff 20, frame 3 cutoff 110; Hold on, Loop on, Play | The filter opens on frame 3 and closes again on frame 1 (the monitor shows CC 24 = 110, then 20, once each) |
| 23 | Effects: move Chorus mix, Delay feedback, Reverb colour and the Mod wheel; switch the Damper On, then Off | The Tempera follows each (CC 29, 20, 18, 1); with the Damper On, notes keep sounding after Hold goes off |
| 24 | Emitters: move Red Octave and Green Tone centre; Tracks: move track 1 volume and modulator 1 size | The Tempera follows (CC 65, 108, 30, 110). Red and Green use the manual's CC numbers with gaps: check one of each |
| 25 | On the Tempera, set the Control MIDI channel to receive as well as send (note what the setting is called). Press Arm on track 1 in the app (Sound page, Tracks) | Track 1 arms on the Tempera. Note whether the Tempera sends the note back (the monitor's IN lines) |
| 26 | Arm track 2 on the Tempera, then disarm it there | The app's track 2 Arm lights, then goes out. Note which notes arrive for arm and disarm (Note On only, or On and Off) |
| 27 | Hold on, then change Hold's Note to C3 and Velocity to 60 (Sound page, Tracks, Hold at the bottom) | The held voice drops an octave and gets quieter |
| 28 | Record three takes (Replace), then step through them with − and = while playing | Each take plays as it was recorded; "Before recording" is what was there before |
| 29 | Setup page, Log: press Show MIDI log file | Finder (or Explorer) opens with `midi-monitor.log` selected |

## Voice while recording (if those pass)

Record page. The Tempera only sounds while a note is held, so these check the voice the app gives a recording.

| # | Do this | Expect |
|---|---|---|
| 30 | Voice: Hold **On**, Keep in take **On**. Trigger **Touch**. Press **● Record**, place a few emitters on the Tempera over about 4 beats, press **● Record** to stop, then **Stop**, Hold **Off** and **Play** | While armed, Status's last line reads `Notes: Hold C4` and the Tempera sounds. The replay sounds with Hold off: the take holds C4 from the start of the recording to its end, and the voice stops when playback stops |
| 31 | Hold **Off**, Keep in take **Off**. Trigger **Touch**, Touch starts **On the beat**, Click **On** (Tempo). Press **● Record**, let it click a few times, then play one note on the Overlay Keyboard without placing anything | The clicks tick while armed. The note starts the recording, on the nearest click (the monitor's note and the first frame line up with a beat). Status's last line names the note (`Notes: Tempera …`) while it's held, and `No note is playing: the Tempera will be silent` after it's released |
| 32 | Optional, with a USB or MIDI keyboard: Voice › **Keys from** the keyboard, then play it with Record armed (Trigger **Touch**) | The Tempera sounds each key (the app sends it on its MIDI channel; the monitor shows it OUT). The first key starts the recording, and the notes are in the take when it plays back |

## Recording slider moves (Rec moves)

| # | Do this | Expect |
|---|---|---|
| 33 | Sound page, **Rec moves** chosen, four frames, Hold on, Loop on, Play. Turn Filter cutoff slowly up over two frames and let go, then listen to the next passes | The filter opens as you move, and opens the same way on each pass, smoothly and without clicks or jumps. The Tempera keeps up (no late or stuck values) |

## Report back

- Pass or fail for each step, and what you saw where it differed.
- The `midi-monitor.log` from the session (or the lines around anything odd).
- For step 10, whether it sounded the same as when you played it.
- For steps 25 and 26, what the Tempera's Control channel setting is called and which arm notes it sends.
- For step 31, whether the recording started on the beat or at the note.
