var builder = WebApplication.CreateBuilder(args);
builder.Services.AddSingleton<Sensor.Notifications.AlertBroadcaster>();
builder.Services.AddHostedService<Sensor.Notifications.AlertQueueService>();

var app = builder.Build();
app.UseDefaultFiles();
app.UseStaticFiles();

app.MapGet("/health", () => Results.Ok(new { status = "healthy" }));

app.MapGet("/alerts/stream", async (
    HttpContext context,
    Sensor.Notifications.AlertBroadcaster broadcaster) =>
{
    context.Response.Headers.ContentType = "text/event-stream";
    context.Response.Headers.CacheControl = "no-cache";
    context.Response.Headers.Append("X-Accel-Buffering", "no");

    var subscription = broadcaster.Subscribe();
    try
    {
        await foreach (var alert in subscription.Reader.ReadAllAsync(
            context.RequestAborted))
        {
            await context.Response.WriteAsync($"data: {alert}\n\n", context.RequestAborted);
            await context.Response.Body.FlushAsync(context.RequestAborted);
        }
    }
    catch (OperationCanceledException) when (context.RequestAborted.IsCancellationRequested)
    {
    }
    finally
    {
        broadcaster.Unsubscribe(subscription.Id);
    }
});

app.Run();
