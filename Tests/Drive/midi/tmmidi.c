// tmmidi: virtual MIDI ports for driving TemperaMental in tests (Tests/Drive/drive.py runs it).
//
// It makes CoreMIDI virtual endpoints other apps see as ports: a destination ("dst", which the app sees as an output, such
// as TM Monitor) prints every message it receives; a source ("src", which the app sees as an input, such as TM Sender)
// sends what it's told, now, at a moment, or repeatedly (MIDI clock). One command per line on stdin, one answer per line
// on stdout ("ok …" or "err …"); received messages come as lines of their own, at any time:
//
//   R <port> <ns> <hex bytes>      a message the app sent to a destination
//
// Commands:
//   dst <name> | src <name> | del <name>       make or remove a virtual port
//   gear dst <name> | gear src <name>           make one that looks like real gear's, which a MIDI driver owns
//   send <name>|<hex…>                          send now from a source
//   at <name>|<ns> <hex…>                       send at a moment (ns of CLOCK_UPTIME_RAW, as "now" gives)
//   every <name>|<start ns> <step ns> <count> <hex…>   send count times, step apart (clock pulses)
//   cancel [<name>]                             drop what is waiting to be sent (from one source, or all)
//   now                                         "ok <ns>"
//   ports                                       every source and destination on the system: "P src|dst <name>" lines, "G …"
//                                               for real gear's (or one made to look like it)
//   quit
//
// Times are CLOCK_UPTIME_RAW in nanoseconds, which Python reads as time.clock_gettime_ns(time.CLOCK_UPTIME_RAW).
// Build: Tests/Drive/midi/make.sh.

#include <CoreMIDI/CoreMIDI.h>
#include <CoreFoundation/CoreFoundation.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#pragma clang diagnostic ignored "-Wdeprecated-declarations"

#define MAX_PORTS 32
#define MAX_JOBS 4096
#define MAX_BYTES 256

typedef struct { char name[128]; MIDIEndpointRef ref; int isSource; } Port;
typedef struct { int port; uint64_t next; uint64_t step; long left; int length; Byte bytes[MAX_BYTES]; } Job;

static MIDIClientRef client;
static Port ports[MAX_PORTS];
static int portCount;
static Job jobs[MAX_JOBS];
static int jobCount;
static pthread_mutex_t jobLock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t jobChanged = PTHREAD_COND_INITIALIZER;
static pthread_mutex_t outLock = PTHREAD_MUTEX_INITIALIZER;

static uint64_t Now(void) { return clock_gettime_nsec_np(CLOCK_UPTIME_RAW); }

static void Say(const char *format, ...)
{
    pthread_mutex_lock(&outLock);
    va_list args;
    va_start(args, format);
    vfprintf(stdout, format, args);
    va_end(args);
    fputc('\n', stdout);
    fflush(stdout);
    pthread_mutex_unlock(&outLock);
}

static int FindPort(const char *name)
{
    for (int i = 0; i < portCount; i++)
        if (ports[i].ref != 0 && strcmp(ports[i].name, name) == 0) return i;
    return -1;
}

static void Received(const MIDIPacketList *list, void *portIndex, void *unused)
{
    uint64_t at = Now();
    int index = (int)(intptr_t)portIndex;
    const MIDIPacket *packet = &list->packet[0];
    for (UInt32 p = 0; p < list->numPackets; p++)
    {
        char hex[3 * 1024 + 1];
        int n = 0;
        for (UInt16 i = 0; i < packet->length && i < 1024; i++) n += sprintf(hex + n, i ? " %02X" : "%02X", packet->data[i]);
        hex[n] = 0;
        Say("R %s %llu %s", ports[index].name, (unsigned long long)at, hex);
        packet = MIDIPacketNext(packet);
    }
}

static void SendNow(int port, const Byte *bytes, int length)
{
    Byte buffer[MAX_BYTES + 64];
    MIDIPacketList *list = (MIDIPacketList *)buffer;
    MIDIPacket *packet = MIDIPacketListInit(list);
    packet = MIDIPacketListAdd(list, sizeof buffer, packet, 0, length, bytes);
    if (packet != NULL) MIDIReceived(ports[port].ref, list);
}

static void *Scheduler(void *unused)
{
    pthread_mutex_lock(&jobLock);
    for (;;)
    {
        int first = -1;
        for (int i = 0; i < jobCount; i++)
            if (first < 0 || jobs[i].next < jobs[first].next) first = i;
        if (first < 0)
        {
            pthread_cond_wait(&jobChanged, &jobLock);
            continue;
        }
        uint64_t due = jobs[first].next, now = Now();
        if (due > now + 2000000)
        {
            // sleep until 1.5 ms before it, then spin: a condition's wait is only good to about a millisecond
            struct timespec wake;
            clock_gettime(CLOCK_REALTIME, &wake);
            uint64_t wait = due - now - 1500000;
            wake.tv_sec += wait / 1000000000ULL;
            wake.tv_nsec += wait % 1000000000ULL;
            if (wake.tv_nsec >= 1000000000L) { wake.tv_sec++; wake.tv_nsec -= 1000000000L; }
            pthread_cond_timedwait(&jobChanged, &jobLock, &wake);
            continue;
        }
        pthread_mutex_unlock(&jobLock);
        while (Now() < due) { }
        pthread_mutex_lock(&jobLock);
        // the list may have changed while spinning: find the job again
        int index = -1;
        for (int i = 0; i < jobCount; i++)
            if (jobs[i].next == due) { index = i; break; }
        if (index < 0) continue;
        Job *job = &jobs[index];
        if (ports[job->port].ref != 0) SendNow(job->port, job->bytes, job->length);
        if (--job->left <= 0) jobs[index] = jobs[--jobCount];
        else job->next += job->step;
    }
    return NULL;
}

static int ParseHex(char *text, Byte *bytes)
{
    int n = 0;
    for (char *word = strtok(text, " \t"); word != NULL && n < MAX_BYTES; word = strtok(NULL, " \t"))
        bytes[n++] = (Byte)strtoul(word, NULL, 16);
    return n;
}

static CFStringRef CF(const char *text) { return CFStringCreateWithCString(NULL, text, kCFStringEncodingUTF8); }

// every port of a real device has the name of the driver that owns it; a virtual one has none
static int IsGear(MIDIEndpointRef e)
{
    CFStringRef driver = NULL;
    if (MIDIObjectGetStringProperty(e, kMIDIPropertyDriverOwner, &driver) != noErr || driver == NULL) return 0;
    CFRelease(driver);
    return 1;
}

static void ListPorts(void)
{
    for (int kind = 0; kind < 2; kind++)
    {
        ItemCount count = kind == 0 ? MIDIGetNumberOfSources() : MIDIGetNumberOfDestinations();
        for (ItemCount i = 0; i < count; i++)
        {
            MIDIEndpointRef e = kind == 0 ? MIDIGetSource(i) : MIDIGetDestination(i);
            CFStringRef name = NULL;
            MIDIObjectGetStringProperty(e, kMIDIPropertyDisplayName, &name);
            char text[256] = "?";
            if (name) { CFStringGetCString(name, text, sizeof text, kCFStringEncodingUTF8); CFRelease(name); }
            Say("%s %s %s", IsGear(e) ? "G" : "P", kind == 0 ? "src" : "dst", text);
        }
    }
}

static void Command(char *line)
{
    char *rest = strchr(line, ' ');
    if (rest) *rest++ = 0; else rest = line + strlen(line);
    if (strcmp(line, "now") == 0) { Say("ok %llu", (unsigned long long)Now()); return; }
    if (strcmp(line, "ports") == 0) { ListPorts(); Say("ok"); return; }
    if (strcmp(line, "quit") == 0) { Say("ok"); exit(0); }
    int isGear = strcmp(line, "gear") == 0;
    if (isGear)
    {
        line = rest;
        rest = strchr(line, ' ');
        if (rest) *rest++ = 0; else rest = line + strlen(line);
    }
    if (strcmp(line, "dst") == 0 || strcmp(line, "src") == 0)
    {
        if (FindPort(rest) >= 0) { Say("err %s exists", rest); return; }
        if (portCount >= MAX_PORTS) { Say("err too many ports"); return; }
        int index = portCount++;
        Port *port = &ports[index];
        snprintf(port->name, sizeof port->name, "%s", rest);
        port->isSource = line[0] == 's';
        CFStringRef name = CF(rest);
        OSStatus status = port->isSource ? MIDISourceCreate(client, name, &port->ref)
                                         : MIDIDestinationCreate(client, name, Received, (void *)(intptr_t)index, &port->ref);
        CFRelease(name);
        if (status == noErr && isGear)
            status = MIDIObjectSetStringProperty(port->ref, kMIDIPropertyDriverOwner, CFSTR("com.example.driver"));
        if (status != noErr) { port->ref = 0; Say("err create %d", (int)status); return; }
        Say("ok");
        return;
    }
    if (strcmp(line, "del") == 0)
    {
        int index = FindPort(rest);
        if (index < 0) { Say("err no port %s", rest); return; }
        pthread_mutex_lock(&jobLock);
        for (int i = jobCount - 1; i >= 0; i--)
            if (jobs[i].port == index) jobs[i] = jobs[--jobCount];
        MIDIEndpointDispose(ports[index].ref);
        ports[index].ref = 0;
        pthread_mutex_unlock(&jobLock);
        Say("ok");
        return;
    }
    if (strcmp(line, "cancel") == 0)
    {
        int index = *rest ? FindPort(rest) : -1;
        pthread_mutex_lock(&jobLock);
        for (int i = jobCount - 1; i >= 0; i--)
            if (index < 0 || jobs[i].port == index) jobs[i] = jobs[--jobCount];
        pthread_cond_signal(&jobChanged);
        pthread_mutex_unlock(&jobLock);
        Say("ok");
        return;
    }
    if (strcmp(line, "send") == 0 || strcmp(line, "at") == 0 || strcmp(line, "every") == 0)
    {
        char *name = rest;
        // a port's name may hold spaces: it ends at '|' ("send TM Sender|90 3C 64")
        char *after = strchr(name, '|');
        if (!after) { Say("err no bytes"); return; }
        *after++ = 0;
        int index = FindPort(name);
        if (index < 0 || !ports[index].isSource) { Say("err no source %s", name); return; }
        Job job = { .port = index, .left = 1, .step = 0 };
        if (line[0] == 'a' || line[0] == 'e')
        {
            job.next = strtoull(after, &after, 10);
            if (line[0] == 'e')
            {
                job.step = strtoull(after, &after, 10);
                job.left = strtol(after, &after, 10);
            }
        }
        job.length = ParseHex(after, job.bytes);
        if (job.length == 0) { Say("err no bytes"); return; }
        if (line[0] == 's') { SendNow(index, job.bytes, job.length); Say("ok"); return; }
        pthread_mutex_lock(&jobLock);
        if (jobCount >= MAX_JOBS) { pthread_mutex_unlock(&jobLock); Say("err too many waiting"); return; }
        // two jobs due at the same moment would be found as one: nudge it by a nanosecond
        for (int i = 0; i < jobCount; i++)
            if (jobs[i].next == job.next) { job.next++; i = -1; }
        jobs[jobCount++] = job;
        pthread_cond_signal(&jobChanged);
        pthread_mutex_unlock(&jobLock);
        Say("ok");
        return;
    }
    Say("err no command %s", line);
}

int main(void)
{
    setvbuf(stdout, NULL, _IOLBF, 0);
    if (MIDIClientCreate(CFSTR("tmmidi"), NULL, NULL, &client) != noErr) { Say("err client"); return 1; }
    pthread_t thread;
    pthread_create(&thread, NULL, Scheduler, NULL);
    struct sched_param param = { .sched_priority = sched_get_priority_max(SCHED_RR) };
    pthread_setschedparam(thread, SCHED_RR, &param);
    Say("ok ready");
    char line[8192];
    while (fgets(line, sizeof line, stdin) != NULL)
    {
        line[strcspn(line, "\r\n")] = 0;
        if (*line) Command(line);
    }
    return 0;
}
