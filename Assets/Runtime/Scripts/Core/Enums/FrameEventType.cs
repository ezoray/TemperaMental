namespace TemperaMental.Core
{
    // a change made during a frame's beat
    public enum FrameEventType
    {
        Select,     // selects an emitter colour on the device; changes nothing on the grid
        Place,      // places an emitter at a cell
        Remove,     // removes whatever emitter is at a cell
        ClearAll,   // removes every emitter

        // notes played on the Tempera (its voices), on their MIDI channel; they change nothing on the grid
        NoteOn,
        NoteOff,

        // one of the Tempera's own parameters (a Sound page CC) set during the frame, on the app's MIDI channel; changes
        // nothing on the grid
        Control
    }
}
