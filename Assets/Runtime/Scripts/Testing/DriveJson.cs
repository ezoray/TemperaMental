#if TM_DRIVE
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace TemperaMental.Testing
{
    public enum DriveJsonKind { Null, Bool, Number, String, Array, Object }

    // A small JSON value for the test driver's commands and answers (only in drive builds: TM_DRIVE).
    public sealed class DriveJson
    {
        public DriveJsonKind Kind { get; private set; }
        bool boolValue;
        double number;
        string text;
        readonly List<DriveJson> items;
        readonly List<KeyValuePair<string, DriveJson>> members;

        DriveJson(DriveJsonKind kind)
        {
            Kind = kind;
            if (kind == DriveJsonKind.Array) items = new List<DriveJson>();
            if (kind == DriveJsonKind.Object) members = new List<KeyValuePair<string, DriveJson>>();
        }

        public static DriveJson Null => new DriveJson(DriveJsonKind.Null);
        public static DriveJson NewArray() => new DriveJson(DriveJsonKind.Array);
        public static DriveJson NewObject() => new DriveJson(DriveJsonKind.Object);
        public static DriveJson From(bool value) => new DriveJson(DriveJsonKind.Bool) { boolValue = value };
        public static DriveJson From(double value) => new DriveJson(DriveJsonKind.Number) { number = value };
        public static DriveJson From(long value) => new DriveJson(DriveJsonKind.Number) { number = value };
        public static DriveJson From(string value) => value == null ? Null : new DriveJson(DriveJsonKind.String) { text = value };

        public static DriveJson From(IEnumerable<string> values)
        {
            DriveJson array = NewArray();
            foreach (string value in values) array.Add(From(value));
            return array;
        }

        public static DriveJson From(IEnumerable<double> values)
        {
            DriveJson array = NewArray();
            foreach (double value in values) array.Add(From(value));
            return array;
        }

        public bool IsNull => Kind == DriveJsonKind.Null;
        public IList<DriveJson> Items => items ?? (IList<DriveJson>)Array.Empty<DriveJson>();
        public IEnumerable<KeyValuePair<string, DriveJson>> Members => members ?? new List<KeyValuePair<string, DriveJson>>();

        public DriveJson this[string name]
        {
            get
            {
                if (members == null) return null;
                foreach (KeyValuePair<string, DriveJson> member in members)
                    if (member.Key == name) return member.Value;
                return null;
            }
        }

        public void Add(DriveJson value) => items.Add(value ?? Null);
        public void Add(string name, DriveJson value) => members.Add(new KeyValuePair<string, DriveJson>(name, value ?? Null));

        public string AsString() => Kind == DriveJsonKind.String ? text : Kind == DriveJsonKind.Number ? number.ToString(CultureInfo.InvariantCulture) :
            Kind == DriveJsonKind.Bool ? (boolValue ? "true" : "false") : null;
        public double AsDouble() => Kind == DriveJsonKind.Number ? number : double.Parse(text, CultureInfo.InvariantCulture);
        public int AsInt() => (int)Math.Round(AsDouble());
        public long AsLong() => (long)Math.Round(AsDouble());
        public bool AsBool() => Kind == DriveJsonKind.Bool ? boolValue : Kind == DriveJsonKind.Number ? number != 0 : text == "true";

        // ---- writing ----

        public string ToJson()
        {
            var builder = new StringBuilder();
            Write(builder);
            return builder.ToString();
        }

        void Write(StringBuilder b)
        {
            switch (Kind)
            {
                case DriveJsonKind.Null: b.Append("null"); break;
                case DriveJsonKind.Bool: b.Append(boolValue ? "true" : "false"); break;
                case DriveJsonKind.Number:
                    if (double.IsNaN(number) || double.IsInfinity(number)) b.Append("null");
                    else b.Append(number.ToString("R", CultureInfo.InvariantCulture));
                    break;
                case DriveJsonKind.String: Quote(b, text); break;
                case DriveJsonKind.Array:
                    b.Append('[');
                    for (int i = 0; i < items.Count; i++)
                    {
                        if (i > 0) b.Append(',');
                        items[i].Write(b);
                    }
                    b.Append(']');
                    break;
                case DriveJsonKind.Object:
                    b.Append('{');
                    for (int i = 0; i < members.Count; i++)
                    {
                        if (i > 0) b.Append(',');
                        Quote(b, members[i].Key);
                        b.Append(':');
                        members[i].Value.Write(b);
                    }
                    b.Append('}');
                    break;
            }
        }

        static void Quote(StringBuilder b, string s)
        {
            b.Append('"');
            foreach (char c in s)
            {
                switch (c)
                {
                    case '"': b.Append("\\\""); break;
                    case '\\': b.Append("\\\\"); break;
                    case '\n': b.Append("\\n"); break;
                    case '\r': b.Append("\\r"); break;
                    case '\t': b.Append("\\t"); break;
                    default:
                        if (c < 0x20) b.Append("\\u").Append(((int)c).ToString("x4"));
                        else b.Append(c);
                        break;
                }
            }
            b.Append('"');
        }

        // ---- reading ----

        public static DriveJson Parse(string json)
        {
            int at = 0;
            DriveJson value = ParseValue(json, ref at);
            SkipSpace(json, ref at);
            if (at != json.Length) throw new FormatException("JSON: text after the value at " + at);
            return value;
        }

        static void SkipSpace(string s, ref int at)
        {
            while (at < s.Length && char.IsWhiteSpace(s[at])) at++;
        }

        static DriveJson ParseValue(string s, ref int at)
        {
            SkipSpace(s, ref at);
            if (at >= s.Length) throw new FormatException("JSON: unexpected end");
            char c = s[at];
            if (c == '{')
            {
                DriveJson obj = NewObject();
                at++;
                SkipSpace(s, ref at);
                if (s[at] == '}') { at++; return obj; }
                while (true)
                {
                    SkipSpace(s, ref at);
                    string name = ParseString(s, ref at);
                    SkipSpace(s, ref at);
                    if (s[at] != ':') throw new FormatException("JSON: ':' expected at " + at);
                    at++;
                    obj.Add(name, ParseValue(s, ref at));
                    SkipSpace(s, ref at);
                    if (s[at] == ',') { at++; continue; }
                    if (s[at] == '}') { at++; return obj; }
                    throw new FormatException("JSON: ',' or '}' expected at " + at);
                }
            }
            if (c == '[')
            {
                DriveJson array = NewArray();
                at++;
                SkipSpace(s, ref at);
                if (s[at] == ']') { at++; return array; }
                while (true)
                {
                    array.Add(ParseValue(s, ref at));
                    SkipSpace(s, ref at);
                    if (s[at] == ',') { at++; continue; }
                    if (s[at] == ']') { at++; return array; }
                    throw new FormatException("JSON: ',' or ']' expected at " + at);
                }
            }
            if (c == '"') return From(ParseString(s, ref at));
            if (string.CompareOrdinal(s, at, "true", 0, 4) == 0) { at += 4; return From(true); }
            if (string.CompareOrdinal(s, at, "false", 0, 5) == 0) { at += 5; return From(false); }
            if (string.CompareOrdinal(s, at, "null", 0, 4) == 0) { at += 4; return Null; }
            int start = at;
            while (at < s.Length && "+-0123456789.eE".IndexOf(s[at]) >= 0) at++;
            if (start == at) throw new FormatException("JSON: unexpected '" + c + "' at " + at);
            return From(double.Parse(s.Substring(start, at - start), NumberStyles.Float, CultureInfo.InvariantCulture));
        }

        static string ParseString(string s, ref int at)
        {
            if (s[at] != '"') throw new FormatException("JSON: string expected at " + at);
            at++;
            var b = new StringBuilder();
            while (s[at] != '"')
            {
                char c = s[at++];
                if (c != '\\') { b.Append(c); continue; }
                char e = s[at++];
                switch (e)
                {
                    case 'n': b.Append('\n'); break;
                    case 'r': b.Append('\r'); break;
                    case 't': b.Append('\t'); break;
                    case 'b': b.Append('\b'); break;
                    case 'f': b.Append('\f'); break;
                    case 'u': b.Append((char)Convert.ToInt32(s.Substring(at, 4), 16)); at += 4; break;
                    default: b.Append(e); break;
                }
            }
            at++;
            return b.ToString();
        }
    }
}
#endif
