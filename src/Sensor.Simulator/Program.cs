using System.Net.Http.Json;
using Sensor.Contracts;

var count = args.Length > 0 && int.TryParse(args[0], out var parsedCount)
    ? parsedCount
    : 3;
var intervalSeconds = args.Length > 1 && double.TryParse(args[1], out var parsedInterval)
    ? parsedInterval
    : 2;
var apiUrl = args.Length > 2 ? args[2] : "http://localhost:8000";

if (count < 1 || intervalSeconds <= 0 || !double.IsFinite(intervalSeconds))
{
    Console.Error.WriteLine(
        "Usage: dotnet run --project src/Sensor.Simulator -- [count] [interval-seconds] [api-url]");
    return 2;
}

using var cancellation = new CancellationTokenSource();
Console.CancelKeyPress += (_, eventArgs) =>
{
    eventArgs.Cancel = true;
    cancellation.Cancel();
};

using var httpClient = new HttpClient { BaseAddress = new Uri(apiUrl.TrimEnd('/') + "/") };
var sensors = new List<SensorDto>();

for (var index = 1; index <= count; index++)
{
    var request = new SensorRegistrationRequest
    {
        Name = $"simulated-temperature-{index}",
        SensorType = "temperature",
        Unit = "C",
        AlertThreshold = 30
    };
    using var response = await httpClient.PostAsJsonAsync(
        "sensors", request, cancellation.Token);
    response.EnsureSuccessStatusCode();
    var sensor = await response.Content.ReadFromJsonAsync<SensorDto>(
        cancellationToken: cancellation.Token);
    if (sensor is null)
    {
        throw new InvalidOperationException("API returned an empty sensor response.");
    }

    sensors.Add(sensor);
    Console.WriteLine($"Registered {sensor.Name} ({sensor.SensorId})");
}

Console.WriteLine("Sending readings; press Ctrl+C to stop.");
var tasks = sensors.Select(sensor => SimulateSensorAsync(
    httpClient, sensor, TimeSpan.FromSeconds(intervalSeconds), cancellation.Token));
try
{
    await Task.WhenAll(tasks);
}
catch (OperationCanceledException) when (cancellation.IsCancellationRequested)
{
}

return 0;

static async Task SimulateSensorAsync(
    HttpClient client,
    SensorDto sensor,
    TimeSpan interval,
    CancellationToken cancellationToken)
{
    while (!cancellationToken.IsCancellationRequested)
    {
        var value = Math.Round(Random.Shared.NextDouble() * 17 + 18, 2);
        try
        {
            using var response = await client.PostAsJsonAsync(
                $"sensors/{sensor.SensorId}/readings",
                new ReadingRequest
                {
                    Value = value,
                    MeasuredAt = DateTimeOffset.UtcNow
                },
                cancellationToken);
            response.EnsureSuccessStatusCode();
            Console.WriteLine($"{sensor.Name}: {value} {sensor.Unit} queued");
        }
        catch (HttpRequestException exception)
        {
            Console.Error.WriteLine(
                $"Could not send reading for {sensor.Name}: {exception.Message}");
        }

        await Task.Delay(interval, cancellationToken);
    }
}
