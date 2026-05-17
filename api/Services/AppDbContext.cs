using Microsoft.EntityFrameworkCore;

namespace SteepSight.Api.Services;

public sealed class AppDbContext(DbContextOptions<AppDbContext> options) : DbContext(options) {
    public DbSet<DatasetRecordEntity> DatasetRecords => Set<DatasetRecordEntity>();

    protected override void OnModelCreating(ModelBuilder modelBuilder) {
        modelBuilder.Entity<DatasetRecordEntity>(entity => {
            entity.ToTable("dataset_records");
            entity.HasKey(record => record.Id);

            entity.Property(record => record.Id)
                .HasMaxLength(32);

            entity.Property(record => record.OriginalFileName)
                .HasMaxLength(255)
                .IsRequired();

            entity.Property(record => record.StoredFilePath)
                .HasMaxLength(2048)
                .IsRequired();

            entity.Property(record => record.UploadedAtUtc)
                .IsRequired();

            entity.Property(record => record.ProfileJson)
                .HasColumnType("TEXT")
                .IsRequired();
        });
    }
}

public sealed class DatasetRecordEntity {
    public string Id { get; set; } = string.Empty;
    public string OriginalFileName { get; set; } = string.Empty;
    public string StoredFilePath { get; set; } = string.Empty;
    public DateTimeOffset UploadedAtUtc { get; set; }
    public string ProfileJson { get; set; } = "{}";
}
