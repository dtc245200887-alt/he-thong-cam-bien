FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY src/Sensor.Contracts/Sensor.Contracts.csproj src/Sensor.Contracts/
COPY src/Sensor.Api/Sensor.Api.csproj src/Sensor.Api/
RUN dotnet restore src/Sensor.Api/Sensor.Api.csproj
COPY src/Sensor.Contracts/ src/Sensor.Contracts/
COPY src/Sensor.Api/ src/Sensor.Api/
WORKDIR /src/src/Sensor.Api
RUN dotnet publish Sensor.Api.csproj -c Release -o /app/publish --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS runtime
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=build /app/publish .
ENV ASPNETCORE_URLS=http://+:8080
EXPOSE 8080
ENTRYPOINT ["dotnet", "Sensor.Api.dll"]
