using System.Text.Json;
using RabbitMQ.Client;
using Sensor.Contracts;

namespace Sensor.Api;

public sealed class ReadingPublisher(IConfiguration configuration)
{
    private static readonly JsonSerializerOptions JsonOptions =
        new(JsonSerializerDefaults.Web);

    public async Task PublishAsync(
        ReadingMessage message,
        CancellationToken cancellationToken)
    {
        var connectionFactory = new ConnectionFactory
        {
            Uri = new Uri(configuration["RabbitMq:Url"] ??
                "amqp://guest:guest@localhost:5672/%2F")
        };
        await using var connection =
            await connectionFactory.CreateConnectionAsync(cancellationToken);
        await using var channel = await connection.CreateChannelAsync(
            new CreateChannelOptions(
                publisherConfirmationsEnabled: true,
                publisherConfirmationTrackingEnabled: true),
            cancellationToken);

        var queue = configuration["RabbitMq:ReadingQueue"] ?? "sensor.readings";
        await channel.QueueDeclareAsync(
            queue,
            durable: true,
            exclusive: false,
            autoDelete: false,
            arguments: null,
            cancellationToken: cancellationToken);
        var properties = new BasicProperties
        {
            ContentType = "application/json",
            DeliveryMode = DeliveryModes.Persistent,
            MessageId = message.ReadingId.ToString()
        };
        var body = JsonSerializer.SerializeToUtf8Bytes(message, JsonOptions);
        await channel.BasicPublishAsync(
            exchange: "",
            routingKey: queue,
            mandatory: true,
            basicProperties: properties,
            body: body,
            cancellationToken: cancellationToken);
    }
}
