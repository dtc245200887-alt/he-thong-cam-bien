FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY src/Sensor.Contracts/Sensor.Contracts.csproj src/Sensor.Contracts/
COPY src/Sensor.Worker/Sensor.Worker.csproj src/Sensor.Worker/
RUN dotnet restore src/Sensor.Worker/Sensor.Worker.csproj
COPY src/Sensor.Contracts/ src/Sensor.Contracts/
COPY src/Sensor.Worker/ src/Sensor.Worker/
WORKDIR /src/src/Sensor.Worker
RUN dotnet publish Sensor.Worker.csproj -c Release -o /app/publish --no-restore

FROM mcr.microsoft.com/dotnet/runtime:10.0 AS runtime
WORKDIR /app
COPY --from=build /app/publish .
ENTRYPOINT ["dotnet", "Sensor.Worker.dll"]
