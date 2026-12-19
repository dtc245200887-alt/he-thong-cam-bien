using System.Collections.Concurrent;
using System.Text.Json;
using System.Threading.Channels;
using Sensor.Contracts;

namespace Sensor.Notifications;

public sealed class AlertBroadcaster
{
    private readonly ConcurrentDictionary<Guid, Channel<string>> subscribers = new();
    private static readonly JsonSerializerOptions JsonOptions =
        new(JsonSerializerDefaults.Web);

    public (Guid Id, ChannelReader<string> Reader) Subscribe()
    {
        var id = Guid.NewGuid();
        var channel = Channel.CreateBounded<string>(new BoundedChannelOptions(200)
        {
            FullMode = BoundedChannelFullMode.DropOldest,
            SingleReader = true,
            SingleWriter = false
        });
        subscribers[id] = channel;
        return (id, channel.Reader);
    }

    public void Unsubscribe(Guid id)
    {
        if (subscribers.TryRemove(id, out var channel))
        {
            channel.Writer.TryComplete();
        }
    }

    public void Publish(ThresholdAlert alert)
    {
        var json = JsonSerializer.Serialize(alert, JsonOptions);
        foreach (var channel in subscribers.Values)
        {
            channel.Writer.TryWrite(json);
        }
    }
}
