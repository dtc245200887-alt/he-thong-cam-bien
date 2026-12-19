namespace Sensor.Contracts;

public sealed record SensorRegistrationRequest
{
    public required string Name { get; init; }
    public required string SensorType { get; init; }
    public required string Unit { get; init; }
    public required double AlertThreshold { get; init; }
}

public sealed record SensorDto(
    Guid SensorId,
    string Name,
    string SensorType,
    string Unit,
    double AlertThreshold,
    DateTimeOffset CreatedAt);

public sealed record ReadingRequest
{
    public required double Value { get; init; }
    public DateTimeOffset? MeasuredAt { get; init; }
}

public sealed record ReadingMessage(
    Guid ReadingId,
    Guid SensorId,
    string SensorName,
    string SensorType,
    string Unit,
    DateTimeOffset MeasuredAt,
    double Value,
    double AlertThreshold);

public sealed record ReadingDto(
    Guid ReadingId,
    Guid SensorId,
    string SensorName,
    string SensorType,
    string Unit,
    DateTimeOffset MeasuredAt,
    double Value,
    double AlertThreshold,
    bool IsAlert);

public sealed record ThresholdAlert(
    Guid EventId,
    string EventType,
    Guid ReadingId,
    Guid SensorId,
    string SensorName,
    string SensorType,
    string Unit,
    DateTimeOffset MeasuredAt,
    double Value,
    double AlertThreshold);

public static class ThresholdPolicy
{
    public static bool IsExceeded(double value, double threshold) => value > threshold;
}
