using Sensor.Contracts;

namespace Sensor.Tests;

public sealed class ThresholdPolicyTests
{
    [Theory]
    [InlineData(29.9, 30, false)]
    [InlineData(30, 30, false)]
    [InlineData(30.1, 30, true)]
    public void Alert_is_triggered_only_above_threshold(
        double value,
        double threshold,
        bool expected)
    {
        Assert.Equal(expected, ThresholdPolicy.IsExceeded(value, threshold));
    }
}
