using System.Text.Json;
using RabbitMQ.Client;
using RabbitMQ.Client.Events;
using Sensor.Contracts;

namespace Sensor.Notifications;

public sealed class AlertQueueService(
    ILogger<AlertQueueService> logger,
    IConfiguration configuration,
    AlertBroadcaster broadcaster) : BackgroundService
{
    private static readonly JsonSerializerOptions JsonOptions =
        new(JsonSerializerDefaults.Web);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                await ConsumeAsync(stoppingToken);
            }
            catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
            {
                break;
            }
            catch (Exception exception)
            {
                logger.LogError(exception, "Alert service disconnected; retrying shortly");
                await Task.Delay(TimeSpan.FromSeconds(3), stoppingToken);
            }
        }
    }

    private async Task ConsumeAsync(CancellationToken stoppingToken)
    {
        var factory = new ConnectionFactory
        {
            Uri = new Uri(configuration["RabbitMq:Url"] ??
                "amqp://guest:guest@localhost:5672/%2F"),
            ConsumerDispatchConcurrency = 1
        };
        var connection = await factory.CreateConnectionAsync(stoppingToken);
        await using (connection)
        {
            var channel = await connection.CreateChannelAsync(cancellationToken: stoppingToken);
            await using (channel)
            {
                var queue = configuration["RabbitMq:AlertQueue"] ?? "sensor.alerts";
                await channel.QueueDeclareAsync(
                    queue, true, false, false, cancellationToken: stoppingToken);
                await channel.BasicQosAsync(0, 10, false, stoppingToken);
                var consumer = new AsyncEventingBasicConsumer(channel);
                consumer.ReceivedAsync += async (_, delivery) =>
                {
                    try
                    {
                        var alert = JsonSerializer.Deserialize<ThresholdAlert>(
                            delivery.Body.Span, JsonOptions);
                        if (alert is null || alert.EventId == Guid.Empty)
                        {
                            await channel.BasicNackAsync(
                                delivery.DeliveryTag, false, false, stoppingToken);
                            return;
                        }

                        broadcaster.Publish(alert);
                        await channel.BasicAckAsync(
                            delivery.DeliveryTag, false, stoppingToken);
                    }
                    catch (JsonException exception)
                    {
                        logger.LogWarning(exception, "Rejecting malformed alert event");
                        await channel.BasicNackAsync(
                            delivery.DeliveryTag, false, false, stoppingToken);
                    }
                };
                await channel.BasicConsumeAsync(
                    queue, autoAck: false, consumer, stoppingToken);
                logger.LogInformation("Notification service consuming queue {Queue}", queue);

                while (!stoppingToken.IsCancellationRequested &&
                       connection.IsOpen && channel.IsOpen)
                {
                    await Task.Delay(TimeSpan.FromSeconds(1), stoppingToken);
                }
            }
        }
    }
}
