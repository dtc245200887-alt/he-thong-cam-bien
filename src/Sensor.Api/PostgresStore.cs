using Npgsql;
using Sensor.Contracts;

namespace Sensor.Api;

public sealed class PostgresStore(NpgsqlDataSource dataSource)
{
    public async Task InitializeAsync(CancellationToken cancellationToken)
    {
        await using var command = dataSource.CreateCommand(
            """
            CREATE TABLE IF NOT EXISTS sensors (
                sensor_id UUID PRIMARY KEY,
                name TEXT NOT NULL,
                sensor_type TEXT NOT NULL,
                unit TEXT NOT NULL,
                alert_threshold DOUBLE PRECISION NOT NULL,
                created_at TIMESTAMPTZ NOT NULL
            );
            CREATE TABLE IF NOT EXISTS readings (
                reading_id UUID PRIMARY KEY,
                sensor_id UUID NOT NULL REFERENCES sensors(sensor_id),
                sensor_name TEXT NOT NULL,
                sensor_type TEXT NOT NULL,
                unit TEXT NOT NULL,
                measured_at TIMESTAMPTZ NOT NULL,
                value DOUBLE PRECISION NOT NULL,
                alert_threshold DOUBLE PRECISION NOT NULL,
                is_alert BOOLEAN NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ix_readings_sensor_measured
                ON readings (sensor_id, measured_at DESC);
            CREATE INDEX IF NOT EXISTS ix_readings_measured
                ON readings (measured_at DESC);
            """
        );
        await command.ExecuteNonQueryAsync(cancellationToken);
    }

    public async Task<SensorDto> RegisterSensorAsync(
        SensorRegistrationRequest request,
        CancellationToken cancellationToken)
    {
        var sensor = new SensorDto(
            Guid.NewGuid(),
            request.Name.Trim(),
            request.SensorType.Trim(),
            request.Unit.Trim(),
            request.AlertThreshold,
            DateTimeOffset.UtcNow);

        await using var command = dataSource.CreateCommand(
            """
            INSERT INTO sensors
                (sensor_id, name, sensor_type, unit, alert_threshold, created_at)
            VALUES
                (@id, @name, @type, @unit, @threshold, @created_at)
            """
        );
        command.Parameters.AddWithValue("id", sensor.SensorId);
        command.Parameters.AddWithValue("name", sensor.Name);
        command.Parameters.AddWithValue("type", sensor.SensorType);
        command.Parameters.AddWithValue("unit", sensor.Unit);
        command.Parameters.AddWithValue("threshold", sensor.AlertThreshold);
        command.Parameters.AddWithValue("created_at", sensor.CreatedAt.UtcDateTime);
        await command.ExecuteNonQueryAsync(cancellationToken);
        return sensor;
    }

    public async Task<SensorDto?> GetSensorAsync(
        Guid sensorId,
        CancellationToken cancellationToken)
    {
        await using var command = dataSource.CreateCommand(
            """
            SELECT sensor_id, name, sensor_type, unit, alert_threshold, created_at
            FROM sensors
            WHERE sensor_id = @id
            """
        );
        command.Parameters.AddWithValue("id", sensorId);
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        return await reader.ReadAsync(cancellationToken)
            ? ReadSensor(reader)
            : null;
    }

    public async Task<IReadOnlyList<SensorDto>> ListSensorsAsync(
        CancellationToken cancellationToken)
    {
        var sensors = new List<SensorDto>();
        await using var command = dataSource.CreateCommand(
            """
            SELECT sensor_id, name, sensor_type, unit, alert_threshold, created_at
            FROM sensors
            ORDER BY created_at
            """
        );
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        while (await reader.ReadAsync(cancellationToken))
        {
            sensors.Add(ReadSensor(reader));
        }

        return sensors;
    }

    public async Task<ReadingDto?> GetLatestReadingAsync(
        Guid sensorId,
        CancellationToken cancellationToken)
    {
        await using var command = dataSource.CreateCommand(
            """
            SELECT reading_id, sensor_id, sensor_name, sensor_type, unit,
                   measured_at, value, alert_threshold, is_alert
            FROM readings
            WHERE sensor_id = @sensor_id
            ORDER BY measured_at DESC, reading_id DESC
            LIMIT 1
            """
        );
        command.Parameters.AddWithValue("sensor_id", sensorId);
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        return await reader.ReadAsync(cancellationToken)
            ? ReadReading(reader)
            : null;
    }

    public async Task<IReadOnlyList<ReadingDto>> ListReadingsAsync(
        Guid? sensorId,
        DateTimeOffset? from,
        DateTimeOffset? to,
        int limit,
        int offset,
        CancellationToken cancellationToken)
    {
        var readings = new List<ReadingDto>();
        var filters = new List<string>();
        if (sensorId.HasValue)
        {
            filters.Add("sensor_id = @sensor_id");
        }
        if (from.HasValue)
        {
            filters.Add("measured_at >= @from");
        }
        if (to.HasValue)
        {
            filters.Add("measured_at <= @to");
        }
        var whereClause = filters.Count > 0
            ? $"WHERE {string.Join(" AND ", filters)}"
            : "";

        await using var command = dataSource.CreateCommand(
            $"""
            SELECT reading_id, sensor_id, sensor_name, sensor_type, unit,
                   measured_at, value, alert_threshold, is_alert
            FROM readings
            {whereClause}
            ORDER BY measured_at DESC, reading_id DESC
            LIMIT @limit OFFSET @offset
            """
        );
        if (sensorId.HasValue)
        {
            command.Parameters.AddWithValue("sensor_id", sensorId.Value);
        }
        if (from.HasValue)
        {
            command.Parameters.AddWithValue("from", from.Value.UtcDateTime);
        }
        if (to.HasValue)
        {
            command.Parameters.AddWithValue("to", to.Value.UtcDateTime);
        }
        command.Parameters.AddWithValue("limit", limit);
        command.Parameters.AddWithValue("offset", offset);
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        while (await reader.ReadAsync(cancellationToken))
        {
            readings.Add(ReadReading(reader));
        }

        return readings;
    }

    private static SensorDto ReadSensor(NpgsqlDataReader reader) =>
        new(
            reader.GetGuid(0),
            reader.GetString(1),
            reader.GetString(2),
            reader.GetString(3),
            reader.GetDouble(4),
            new DateTimeOffset(reader.GetDateTime(5), TimeSpan.Zero));

    private static ReadingDto ReadReading(NpgsqlDataReader reader) =>
        new(
            reader.GetGuid(0),
            reader.GetGuid(1),
            reader.GetString(2),
            reader.GetString(3),
            reader.GetString(4),
            new DateTimeOffset(reader.GetDateTime(5), TimeSpan.Zero),
            reader.GetDouble(6),
            reader.GetDouble(7),
            reader.GetBoolean(8));
}
