using System.Text.Json;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Options;
using SteepSight.Api.Models;

namespace SteepSight.Api.Services;

public sealed class DatasetStore {
    private static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web);

    private static readonly HashSet<string> AllowedExtensions = [".csv", ".xls", ".xlsx"];

    private readonly AppDbContext dbContext;
    private readonly string uploadsPath;

    public DatasetStore(
        AppDbContext dbContext,
        IOptions<StorageOptions> storageOptions,
        IWebHostEnvironment environment) {
        this.dbContext = dbContext;

        var configuredRoot = storageOptions.Value.RootPath;
        var root = Path.IsPathRooted(configuredRoot)
            ? configuredRoot
            : Path.GetFullPath(Path.Combine(environment.ContentRootPath, configuredRoot));

        uploadsPath = Path.Combine(root, "uploads");
        Directory.CreateDirectory(uploadsPath);
    }

    public async Task<StoredDatasetFile> SaveUploadAsync(IFormFile file, CancellationToken cancellationToken) {
        var extension = Path.GetExtension(file.FileName)?.ToLowerInvariant();
        if (string.IsNullOrWhiteSpace(extension) || !AllowedExtensions.Contains(extension)) {
            throw new InvalidOperationException("Only CSV, XLS, and XLSX uploads are supported.");
        }

        await EnsureFileSignatureMatchesExtensionAsync(file, extension, cancellationToken);

        var datasetId = Guid.NewGuid().ToString("N");
        var storedFilePath = Path.Combine(uploadsPath, $"{datasetId}{extension}");

        await using var fileStream = File.Create(storedFilePath);
        await file.CopyToAsync(fileStream, cancellationToken);

        return new StoredDatasetFile {
            Id = datasetId,
            OriginalFileName = SanitizeFileName(file.FileName),
            StoredFilePath = storedFilePath
        };
    }

    public async Task SaveRecordAsync(DatasetRecord record, CancellationToken cancellationToken) {
        var existingEntity = await dbContext.DatasetRecords
            .FirstOrDefaultAsync(entity => entity.Id == record.Id, cancellationToken);

        if (existingEntity is null) {
            dbContext.DatasetRecords.Add(ToEntity(record));
        }
        else {
            existingEntity.OriginalFileName = record.OriginalFileName;
            existingEntity.StoredFilePath = record.StoredFilePath;
            existingEntity.UploadedAtUtc = record.UploadedAtUtc;
            existingEntity.ProfileJson = JsonSerializer.Serialize(record.Profile, JsonOptions);
        }

        await dbContext.SaveChangesAsync(cancellationToken);
    }

    public async Task<DatasetRecord?> GetRecordAsync(string id, CancellationToken cancellationToken) {
        var entity = await dbContext.DatasetRecords
            .AsNoTracking()
            .FirstOrDefaultAsync(record => record.Id == id, cancellationToken);

        if (entity is null) {
            return null;
        }

        return ToModel(entity);
    }

    public Task TryDeleteUploadAsync(string filePath) {
        try {
            if (File.Exists(filePath)) {
                File.Delete(filePath);
            }
        }
        catch
        {
            // If cleanup fails, the dataset is simply left on disk for inspection.
        }

        return Task.CompletedTask;
    }

    private static string SanitizeFileName(string fileName) {
        foreach (var invalidCharacter in Path.GetInvalidFileNameChars()) {
            fileName = fileName.Replace(invalidCharacter, '_');
        }

        return fileName;
    }

    private static DatasetRecordEntity ToEntity(DatasetRecord record) {
        return new DatasetRecordEntity {
            Id = record.Id,
            OriginalFileName = record.OriginalFileName,
            StoredFilePath = record.StoredFilePath,
            UploadedAtUtc = record.UploadedAtUtc,
            ProfileJson = JsonSerializer.Serialize(record.Profile, JsonOptions)
        };
    }

    private static DatasetRecord ToModel(DatasetRecordEntity entity) {
        DatasetProfile profile;
        try {
            profile = JsonSerializer.Deserialize<DatasetProfile>(entity.ProfileJson, JsonOptions) ?? new DatasetProfile();
        }
        catch {
            profile = new DatasetProfile();
        }

        return new DatasetRecord {
            Id = entity.Id,
            OriginalFileName = entity.OriginalFileName,
            StoredFilePath = entity.StoredFilePath,
            UploadedAtUtc = entity.UploadedAtUtc,
            Profile = profile
        };
    }

    private static async Task EnsureFileSignatureMatchesExtensionAsync(
        IFormFile file,
        string extension,
        CancellationToken cancellationToken) {
        await using var stream = file.OpenReadStream();
        var probeLength = (int)Math.Min(file.Length, 1024);
        if (probeLength <= 0) {
            throw new InvalidOperationException("Upload a non-empty CSV or Excel file.");
        }

        var buffer = new byte[probeLength];
        var bytesRead = await stream.ReadAsync(buffer.AsMemory(0, probeLength), cancellationToken);
        if (bytesRead <= 0) {
            throw new InvalidOperationException("Upload payload could not be inspected.");
        }

        var signatureLooksValid = extension switch {
            ".xlsx" => LooksLikeZip(buffer, bytesRead),
            ".xls" => LooksLikeOleCompoundFile(buffer, bytesRead),
            ".csv" => LooksLikeDelimitedText(buffer, bytesRead),
            _ => false
        };

        if (!signatureLooksValid) {
            throw new InvalidOperationException("File content does not match the selected extension.");
        }
    }

    private static bool LooksLikeZip(byte[] signature, int count) {
        return count >= 4
            && signature[0] == 0x50
            && signature[1] == 0x4B
            && (signature[2] == 0x03 || signature[2] == 0x05 || signature[2] == 0x07)
            && (signature[3] == 0x04 || signature[3] == 0x06 || signature[3] == 0x08);
    }

    private static bool LooksLikeOleCompoundFile(byte[] signature, int count) {
        return count >= 8
            && signature[0] == 0xD0
            && signature[1] == 0xCF
            && signature[2] == 0x11
            && signature[3] == 0xE0
            && signature[4] == 0xA1
            && signature[5] == 0xB1
            && signature[6] == 0x1A
            && signature[7] == 0xE1;
    }

    private static bool LooksLikeDelimitedText(byte[] signature, int count) {
        var preview = System.Text.Encoding.UTF8.GetString(signature, 0, count);
        if (preview.Contains('\0')) {
            return false;
        }
        var hasDelimiter = preview.Contains(',') || preview.Contains('\t') || preview.Contains(';');
        return hasDelimiter;
    }
}
