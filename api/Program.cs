using System.Text.Json;
using Microsoft.AspNetCore.Antiforgery;
using Microsoft.AspNetCore.Http.Features;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Options;
using SteepSight.Api.Models;
using SteepSight.Api.Services;

var builder = WebApplication.CreateBuilder(args);

builder.Services.Configure<AnalyticsOptions>(builder.Configuration.GetSection("Analytics"));
builder.Services.Configure<StorageOptions>(builder.Configuration.GetSection("Storage"));
builder.Services.Configure<FormOptions>(options => {
    options.MultipartBodyLengthLimit = 50 * 1024 * 1024;
});

builder.Services.AddCors(options => {
    options.AddDefaultPolicy(policy => {
        policy
            .WithOrigins("http://localhost:5173")
            .AllowAnyHeader()
            .AllowAnyMethod();
    });
});

builder.Services.AddAntiforgery(options => {
    options.HeaderName = "X-CSRF-TOKEN";
});
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen();
builder.Services.AddDbContext<AppDbContext>((serviceProvider, options) => {
    var storageOptions = serviceProvider.GetRequiredService<IOptions<StorageOptions>>().Value;
    var environment = serviceProvider.GetRequiredService<IWebHostEnvironment>();
    var rootPath = Path.IsPathRooted(storageOptions.RootPath)
        ? storageOptions.RootPath
        : Path.GetFullPath(Path.Combine(environment.ContentRootPath, storageOptions.RootPath));
    Directory.CreateDirectory(rootPath);
    var databasePath = Path.Combine(rootPath, "steepsight.db");
    options.UseSqlite($"Data Source={databasePath}");
});
builder.Services.AddScoped<DatasetStore>();
builder.Services.AddHttpClient<AnalyticsClient>((serviceProvider, client) => {
    var analyticsOptions = serviceProvider.GetRequiredService<IOptions<AnalyticsOptions>>().Value;
    client.BaseAddress = new Uri(analyticsOptions.BaseUrl);
    client.Timeout = TimeSpan.FromSeconds(90);
})
.AddStandardResilienceHandler();

var app = builder.Build();

using (var scope = app.Services.CreateScope()) {
    var services = scope.ServiceProvider;
    var dbContext = services.GetRequiredService<AppDbContext>();
    await dbContext.Database.EnsureCreatedAsync();
    await ImportLegacyJsonRecordsAsync(services);
}

app.UseCors();
app.UseAntiforgery();

if (app.Environment.IsDevelopment()) {
    app.UseSwagger();
    app.UseSwaggerUI();
}

app.MapGet("/", () => Results.Ok(new {
    product = "SteepSight",
    message = "SteepSight API is ready.",
    version = "1.0.0"
}));

app.MapGet("/health", async (AnalyticsClient analyticsClient, CancellationToken cancellationToken) => {
    var analyticsHealth = await analyticsClient.GetHealthAsync(cancellationToken);
    return Results.Ok(new {
        api = "ok",
        analytics = analyticsHealth
    });
});

app.MapPost("/api/datasets/upload", async (
    IFormFile file,
    DatasetStore datasetStore,
    AnalyticsClient analyticsClient,
    CancellationToken cancellationToken) => {
    if (file.Length == 0) {
        return Results.BadRequest(new { message = "Upload a non-empty CSV or Excel file." });
    }

    StoredDatasetFile storedFile;
    try {
        storedFile = await datasetStore.SaveUploadAsync(file, cancellationToken);
    }
    catch (InvalidOperationException exception) {
        return Results.BadRequest(new { message = exception.Message });
    }

    try {
        var profile = await analyticsClient.ProfileAsync(storedFile.StoredFilePath, storedFile.OriginalFileName, cancellationToken);
        var record = new DatasetRecord {
            Id = storedFile.Id,
            OriginalFileName = storedFile.OriginalFileName,
            StoredFilePath = storedFile.StoredFilePath,
            UploadedAtUtc = DateTimeOffset.UtcNow,
            Profile = profile
        };

        await datasetStore.SaveRecordAsync(record, cancellationToken);
        return Results.Created($"/api/datasets/{record.Id}", record);
    }
    catch (Exception exception) {
        await datasetStore.TryDeleteUploadAsync(storedFile.StoredFilePath);
        return Results.Problem(
            title: "Unable to profile dataset",
            detail: exception.Message,
            statusCode: StatusCodes.Status502BadGateway);
    }
})
.Accepts<IFormFile>("multipart/form-data")
.WithName("UploadDataset")
.WithOpenApi();

app.MapGet("/api/security/csrf-token", (HttpContext httpContext, IAntiforgery antiforgery) => {
    var tokens = antiforgery.GetAndStoreTokens(httpContext);
    return Results.Ok(new { requestToken = tokens.RequestToken });
})
.WithName("GetCsrfToken")
.WithOpenApi();

app.MapGet("/api/datasets/{id}", async (string id, DatasetStore datasetStore, CancellationToken cancellationToken) => {
    var record = await datasetStore.GetRecordAsync(id, cancellationToken);
    return record is null ? Results.NotFound() : Results.Ok(record);
})
.WithName("GetDataset")
.WithOpenApi();

app.MapPost("/api/datasets/{id}/analysis", async (
    string id,
    AnalysisRequest request,
    DatasetStore datasetStore,
    AnalyticsClient analyticsClient,
    CancellationToken cancellationToken) => {
    var record = await datasetStore.GetRecordAsync(id, cancellationToken);
    if (record is null) {
        return Results.NotFound(new { message = $"Dataset '{id}' was not found." });
    }

    try {
        var result = await analyticsClient.AnalyzeAsync(record.StoredFilePath, request, cancellationToken);
        return Results.Ok(result);
    }
    catch (Exception exception) {
        return Results.Problem(
            title: "Analysis failed",
            detail: exception.Message,
            statusCode: StatusCodes.Status502BadGateway);
    }
})
.WithName("AnalyzeDataset")
.WithOpenApi();

app.Run();

static async Task ImportLegacyJsonRecordsAsync(IServiceProvider services) {
    var storageOptions = services.GetRequiredService<IOptions<StorageOptions>>().Value;
    var environment = services.GetRequiredService<IWebHostEnvironment>();
    var dbContext = services.GetRequiredService<AppDbContext>();

    var rootPath = Path.IsPathRooted(storageOptions.RootPath)
        ? storageOptions.RootPath
        : Path.GetFullPath(Path.Combine(environment.ContentRootPath, storageOptions.RootPath));

    var datasetsPath = Path.Combine(rootPath, "datasets");
    if (!Directory.Exists(datasetsPath)) {
        return;
    }

    var jsonOptions = new JsonSerializerOptions(JsonSerializerDefaults.Web);
    var recordPaths = Directory.EnumerateFiles(datasetsPath, "*.json");
    foreach (var recordPath in recordPaths) {
        try {
            await using var input = File.OpenRead(recordPath);
            var record = await JsonSerializer.DeserializeAsync<DatasetRecord>(input, jsonOptions);
            if (record is null || string.IsNullOrWhiteSpace(record.Id)) {
                continue;
            }

            var alreadyExists = await dbContext.DatasetRecords
                .AsNoTracking()
                .AnyAsync(entity => entity.Id == record.Id);

            if (alreadyExists) {
                continue;
            }

            dbContext.DatasetRecords.Add(new DatasetRecordEntity {
                Id = record.Id,
                OriginalFileName = record.OriginalFileName,
                StoredFilePath = record.StoredFilePath,
                UploadedAtUtc = record.UploadedAtUtc,
                ProfileJson = JsonSerializer.Serialize(record.Profile, jsonOptions)
            });
        }
        catch {
            // Ignore malformed legacy files and continue bootstrapping.
        }
    }

    await dbContext.SaveChangesAsync();
}
