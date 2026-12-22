<h1 align="center">TemperaMental</h1>
<p align="center">
  <img align="center" width="382" height="538" alt="TemperaMental" src="https://github.com/user-attachments/assets/9b616d81-b09b-4d57-bb34-2c90920f2f57" />
</p>

## Overview

TemperaMental is a Windows and macOS application for composing and playing back animated emitter patterns on the [Beetlecrab Tempera](https://beetlecrab.audio) granular synthesiser via MIDI CC. Draw emitters onto a virtual grid and watch them appear on the hardware in real time. Build up sequences of frames and play them back through the built-in sequencer, or generate evolving patterns live using the transform tools and capture them as you go.

---

## Features

- **Real-time control** — place and remove emitters on the Tempera instantly via MIDI CC
- **A page for each job** — Compose, Play, Transform, Record, Sound and Setup, in a resizable window with the grid on the left
- **Transform tools** — shift, rotate, flip, swap and randomise emitter patterns on the grid; latch a direction to animate continuously in sync with the current BPM; emitters that meet pass under or over each other instead of being lost
- **Sequencer** — play back sequences of frames with loop ranges, reverse and ping-pong; mute colours, tap the tempo, turn on a click
- **Recording** — record what you play on the Tempera (emitters and notes, with count-in, quantise and takes), or capture transform output frame by frame
- **MIDI clock** — send clock to other gear, or follow another device's clock
- **Sound** — set the Tempera's parameters over MIDI, for the whole sequence or frame by frame
- **Undo and redo**, and every key can be changed
- **MIDI file support** — save and load sequences as standard `.mid` files

---

## Getting Started

1. Download and extract the Windows or macOS release [here](https://github.com/ezoray/temperamental/releases/latest)
2. Connect the Tempera via USB
3. Run the executable, the Tempera should be detected automatically
4. Draw on the grid with the mouse; emitters will appear on the hardware in real time

The app isn't signed by Apple or Microsoft, so the first time you open it macOS or Windows may ask you to confirm: the user guide's Getting Started says how.

For everything else, the user guide included with the release covers the app in full detail.

---

## Dependencies

- [Unity 6](https://unity.com)
- [DryWetMidi](https://github.com/melanchall/drywetmidi)
- [StandaloneFileBrowser](https://github.com/gkngkc/UnityStandaloneFileBrowser)
