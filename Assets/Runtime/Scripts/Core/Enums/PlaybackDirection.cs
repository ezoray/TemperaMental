namespace TemperaMental.Core
{
    // the Direction button on the Play page steps through these
    public enum PlaybackDirection
    {
        Forward,
        Reverse,

        // turns round at the ends without repeating the end frame
        PingPong
    }
}
