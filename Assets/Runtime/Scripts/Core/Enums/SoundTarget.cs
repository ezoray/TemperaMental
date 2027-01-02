namespace TemperaMental.Core
{
    // where a slider moved on the Sound page puts its value (the switch's order)
    public enum SoundTarget
    {
        // the whole sequence's own value
        Sequence = 0,
        // the current frame, at its start; heard but kept nowhere while playing
        Frame = 1,
        // as Frame while stopped; while playing, the frames as they pass, with the move's timing
        Moves = 2
    }
}
