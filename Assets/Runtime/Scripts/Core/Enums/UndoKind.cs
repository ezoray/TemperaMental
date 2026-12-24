namespace TemperaMental.Core
{
    // what an undo step takes back
    public enum UndoKind
    {
        // the frames
        Frames = 0,
        // the frames and everything else a loaded file replaces
        Load = 1,
        // the Sound page's values for the whole sequence, and no frame
        Sound = 2
    }
}
