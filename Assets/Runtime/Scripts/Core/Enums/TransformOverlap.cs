namespace TemperaMental.Core
{
    // what becomes of an emitter that a transform moves onto another colour's
    public enum TransformOverlap
    {
        // it's deleted
        Delete = 0,
        // it goes under the other one, and shows again when the way is clear
        Under = 1,
        // it goes over the other one, which shows again when the way is clear
        Over = 2
    }
}
