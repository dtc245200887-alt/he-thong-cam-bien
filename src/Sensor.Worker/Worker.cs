using System.Text.Json;
using Npgsql;
using RabbitMQ.Client;
using RabbitMQ.Client.Events;
using Sensor.Contracts;

namespace Sensor.Worker;

public sealed class Worker(
    ILogger<Worker> logger,
    IConfiguration configuration,
    NpgsqlDataSource dataSource) : BackgroundService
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
                logger.LogError(exception, "Reading worker disconnected; retrying shortly");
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
                var readingQueue = configuration["RabbitMq:ReadingQueue"] ?? "sensor.readings";
                var alertQueue = configuration["RabbitMq:AlertQueue"] ?? "sensor.alerts";
                await channel.QueueDeclareAsync(
                    readingQueue, true, false, false, cancellationToken: stoppingToken);
                await channel.QueueDeclareAsync(
                    alertQueue, true, false, false, cancellationToken: stoppingToken);
                await channel.BasicQosAsync(0, 1, false, stoppingToken);

                var consumer = new AsyncEventingBasicConsumer(channel);
                consumer.ReceivedAsync += async (_, delivery) =>
                    await HandleDeliveryAsync(
                        channel, delivery, alertQueue, stoppingToken);
                await channel.BasicConsumeAsync(
                    readingQueue, autoAck: false, consumer, stoppingToken);

                logger.LogInformation("Worker consuming queue {Queue}", readingQueue);
                while (!stoppingToken.IsCancellationRequested &&
                       connection.IsOpen && channel.IsOpen)
                {
                    await Task.Delay(TimeSpan.FromSeconds(1), stoppingToken);
                }
            }
        }
    }

    private async Task HandleDeliveryAsync(
        IChannel channel,
        BasicDeliverEventArgs delivery,
        string alertQueue,
        CancellationToken stoppingToken)
    {
        ReadingMessage? message;
        try
        {
            message = JsonSerializer.Deserialize<ReadingMessage>(
                delivery.Body.Span, JsonOptions);
        }
        catch (JsonException exception)
        {
            logger.LogWarning(exception, "Rejecting malformed reading message");
            await channel.BasicNackAsync(delivery.DeliveryTag, false, false, stoppingToken);
            return;
        }

        if (message is null ||
            message.ReadingId == Guid.Empty ||
            message.SensorId == Guid.Empty ||
            string.IsNullOrWhiteSpace(message.SensorName) ||
            string.IsNullOrWhiteSpace(message.SensorType) ||
            string.IsNullOrWhiteSpace(message.Unit) ||
            !double.IsFinite(message.Value) ||
            !double.IsFinite(message.AlertThreshold))
        {
            logger.LogWarning("Rejecting invalid reading message");
            await channel.BasicNackAsync(delivery.DeliveryTag, false, false, stoppingToken);
            return;
        }

        var isAlert = ThresholdPolicy.IsExceeded(
            message.Value, message.AlertThreshold);
        try
        {
            await SaveReadingAsync(message, isAlert, stoppingToken);
            if (isAlert)
            {
                await PublishAlertAsync(channel, message, alertQueue, stoppingToken);
            }

            await channel.BasicAckAsync(delivery.DeliveryTag, false, stoppingToken);
        }
        catch (Exception exception) when (
            exception is NpgsqlException or IOException or
                RabbitMQ.Client.Exceptions.BrokerUnreachableException or
                RabbitMQ.Client.Exceptions.OperationInterruptedException or
                RabbitMQ.Client.Exceptions.PublishException or
                TimeoutException)
        {
            logger.LogError(
                exception,
                "Could not process reading {ReadingId}; requeueing",
                message.ReadingId);
            await channel.BasicNackAsync(delivery.DeliveryTag, false, true, stoppingToken);
        }
    }

    private async Task SaveReadingAsync(
        ReadingMessage message,
        bool isAlert,
        CancellationToken cancellationToken)
    {
        await using var command = dataSource.CreateCommand(
            """
            INSERT INTO readings (
                reading_id, sensor_id, sensor_name, sensor_type, unit,
                measured_at, value, alert_threshold, is_alert
            ) VALUES (
                @reading_id, @sensor_id, @sensor_name, @sensor_type, @unit,
                @measured_at, @value, @threshold, @is_alert
            )
            ON CONFLICT (reading_id) DO NOTHING
            """
        );
        command.Parameters.AddWithValue("reading_id", message.ReadingId);
        command.Parameters.AddWithValue("sensor_id", message.SensorId);
        command.Parameters.AddWithValue("sensor_name", message.SensorName);
        command.Parameters.AddWithValue("sensor_type", message.SensorType);
        command.Parameters.AddWithValue("unit", message.Unit);
        command.Parameters.AddWithValue("measured_at", message.MeasuredAt.UtcDateTime);
        command.Parameters.AddWithValue("value", message.Value);
        command.Parameters.AddWithValue("threshold", message.AlertThreshold);
        command.Parameters.AddWithValue("is_alert", isAlert);
        await command.ExecuteNonQueryAsync(cancellationToken);
    }

    private static async Task PublishAlertAsync(
        IChannel channel,
        ReadingMessage message,
        string alertQueue,
        CancellationToken cancellationToken)
    {
        var alert = new ThresholdAlert(
            message.ReadingId,
            "sensor.threshold_exceeded",
            message.ReadingId,
            message.SensorId,
            message.SensorName,
            message.SensorType,
            message.Unit,
            message.MeasuredAt,
            message.Value,
            message.AlertThreshold);
        var body = JsonSerializer.SerializeToUtf8Bytes(alert, JsonOptions);
        var properties = new BasicProperties
        {
            ContentType = "application/json",
            DeliveryMode = DeliveryModes.Persistent,
            MessageId = alert.EventId.ToString(),
            Type = alert.EventType
        };

        await channel.BasicPublishAsync(
            exchange: "",
            routingKey: alertQueue,
            mandatory: true,
            basicProperties: properties,
            body: body,
            cancellationToken: cancellationToken);
    }
}
