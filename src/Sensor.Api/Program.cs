using Npgsql;
using Microsoft.AspNetCore.Mvc;
using Sensor.Api;
using Sensor.Contracts;

var builder = WebApplication.CreateBuilder(args);
var connectionString = builder.Configuration.GetConnectionString("Postgres")
    ?? "Host=localhost;Port=5432;Database=sensors;Username=sensor;Password=sensor";
var dataSourceBuilder = new NpgsqlDataSourceBuilder(connectionString);
var dataSource = dataSourceBuilder.Build();

builder.Services.AddSingleton(dataSource);
builder.Services.AddSingleton<PostgresStore>();
builder.Services.AddSingleton<ReadingPublisher>();
builder.Services.AddCors(options => options.AddDefaultPolicy(policy =>
    policy.WithOrigins(builder.Configuration["Dashboard:Origin"] ?? "http://localhost:8082")
        .AllowAnyHeader()
        .AllowAnyMethod()));

var app = builder.Build();
app.UseCors();

await app.Services.GetRequiredService<PostgresStore>()
    .InitializeAsync(app.Lifetime.ApplicationStopping);

app.MapGet("/health", async (NpgsqlDataSource db, CancellationToken ct) =>
{
    await using var command = db.CreateCommand("SELECT 1");
    await command.ExecuteScalarAsync(ct);
    return Results.Ok(new { status = "healthy" });
});

app.MapPost("/sensors", async (
    SensorRegistrationRequest request,
    PostgresStore store,
    CancellationToken ct) =>
{
    if (string.IsNullOrWhiteSpace(request.Name) || request.Name.Length > 100 ||
        string.IsNullOrWhiteSpace(request.SensorType) || request.SensorType.Length > 50 ||
        string.IsNullOrWhiteSpace(request.Unit) || request.Unit.Length > 20 ||
        !double.IsFinite(request.AlertThreshold))
    {
        return Results.ValidationProblem(new Dictionary<string, string[]>
        {
            ["sensor"] = ["Name, type and unit are required; lengths and threshold must be valid."]
        });
    }

    var sensor = await store.RegisterSensorAsync(request, ct);
    return Results.Created($"/sensors/{sensor.SensorId}", sensor);
});

app.MapGet("/sensors", async (PostgresStore store, CancellationToken ct) =>
    Results.Ok(await store.ListSensorsAsync(ct)));

app.MapPost("/sensors/{sensorId:guid}/readings", async (
    Guid sensorId,
    ReadingRequest request,
    PostgresStore store,
    ReadingPublisher publisher,
    CancellationToken ct) =>
{
    if (!double.IsFinite(request.Value))
    {
        return Results.ValidationProblem(new Dictionary<string, string[]>
        {
            ["value"] = ["Reading value must be finite."]
        });
    }

    var sensor = await store.GetSensorAsync(sensorId, ct);
    if (sensor is null)
    {
        return Results.NotFound(new { detail = "Sensor not found" });
    }

    var measuredAt = request.MeasuredAt?.ToUniversalTime() ?? DateTimeOffset.UtcNow;
    var message = new ReadingMessage(
        Guid.NewGuid(),
        sensor.SensorId,
        sensor.Name,
        sensor.SensorType,
        sensor.Unit,
        measuredAt,
        request.Value,
        sensor.AlertThreshold);

    try
    {
        await publisher.PublishAsync(message, ct);
    }
    catch (Exception exception) when (
        exception is RabbitMQ.Client.Exceptions.BrokerUnreachableException or
        RabbitMQ.Client.Exceptions.OperationInterruptedException or
        RabbitMQ.Client.Exceptions.PublishException or
        IOException or
        TimeoutException)
    {
        app.Logger.LogError(exception, "Could not queue reading for sensor {SensorId}", sensorId);
        return Results.Problem(
            statusCode: StatusCodes.Status503ServiceUnavailable,
            title: "Reading could not be queued; retry the request.");
    }

    return Results.Accepted(
        $"/sensors/{sensorId}/readings/{message.ReadingId}",
        new { status = "queued", readingId = message.ReadingId });
});

app.MapGet("/sensors/{sensorId:guid}/readings/latest", async (
    Guid sensorId,
    PostgresStore store,
    CancellationToken ct) =>
{
    if (await store.GetSensorAsync(sensorId, ct) is null)
    {
        return Results.NotFound(new { detail = "Sensor not found" });
    }

    var reading = await store.GetLatestReadingAsync(sensorId, ct);
    return reading is null
        ? Results.NotFound(new { detail = "Reading not found" })
        : Results.Ok(reading);
});

app.MapGet("/sensors/{sensorId:guid}/readings", async (
    Guid sensorId,
    int? limit,
    int? offset,
    [FromQuery(Name = "from")] DateTimeOffset? fromTime,
    [FromQuery(Name = "to")] DateTimeOffset? toTime,
    PostgresStore store,
    CancellationToken ct) =>
{
    if (await store.GetSensorAsync(sensorId, ct) is null)
    {
        return Results.NotFound(new { detail = "Sensor not found" });
    }

    var pageSize = limit ?? 100;
    var pageOffset = offset ?? 0;
    if (pageSize is < 1 or > 1000 || pageOffset < 0 ||
        (fromTime.HasValue && toTime.HasValue && fromTime > toTime))
    {
        return Results.ValidationProblem(new Dictionary<string, string[]>
        {
            ["query"] = ["limit must be 1..1000, offset non-negative, and from must not exceed to."]
        });
    }

    return Results.Ok(await store.ListReadingsAsync(
        sensorId, fromTime, toTime, pageSize, pageOffset, ct));
});

app.MapGet("/readings", async (
    int? limit,
    int? offset,
    [FromQuery(Name = "from")] DateTimeOffset? fromTime,
    [FromQuery(Name = "to")] DateTimeOffset? toTime,
    PostgresStore store,
    CancellationToken ct) =>
{
    var pageSize = limit ?? 100;
    var pageOffset = offset ?? 0;
    if (pageSize is < 1 or > 1000 || pageOffset < 0 ||
        (fromTime.HasValue && toTime.HasValue && fromTime > toTime))
    {
        return Results.ValidationProblem(new Dictionary<string, string[]>
        {
            ["query"] = ["limit must be 1..1000, offset non-negative, and from must not exceed to."]
        });
    }

    return Results.Ok(await store.ListReadingsAsync(
        null, fromTime, toTime, pageSize, pageOffset, ct));
});

app.Run();
