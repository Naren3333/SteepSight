using System.Text.Json;

namespace SteepSight.Api.Models;

public sealed class DatasetRecord {
    public string Id { get; init; } = string.Empty;
    public string OriginalFileName { get; init; } = string.Empty;
    public string StoredFilePath { get; init; } = string.Empty;
    public DateTimeOffset UploadedAtUtc { get; init; }
    public DatasetProfile Profile { get; init; } = new();
}

public sealed class DatasetProfile {
    public string DatasetName { get; init; } = string.Empty;
    public int RowCount { get; init; }
    public List<DatasetColumnProfile> Columns { get; init; } = [];
    public List<Dictionary<string, JsonElement>> PreviewRows { get; init; } = [];
    public List<string> SuggestedXColumns { get; init; } = [];
    public List<string> SuggestedYColumns { get; init; } = [];
    public List<string> Insights { get; init; } = [];
}

public sealed class DatasetColumnProfile {
    public string Name { get; init; } = string.Empty;
    public string Kind { get; init; } = string.Empty;
    public int NullCount { get; init; }
    public int NonNullCount { get; init; }
    public int UniqueCount { get; init; }
    public List<string> SampleValues { get; init; } = [];
    public double? Min { get; init; }
    public double? Max { get; init; }
    public double? Mean { get; init; }
}

public sealed class AnalysisRequest {
    public string XColumn { get; init; } = string.Empty;
    public string? YColumn { get; init; }
    public string ChartType { get; init; } = "scatter";
    public string Aggregation { get; init; } = "none";
    public bool IncludeRegression { get; init; }
    public string AnalysisMode { get; init; } = "visual";
    public string RegressionType { get; init; } = "linear";
    public int RegressionDegree { get; init; } = 2;
    public List<string> FeatureColumns { get; init; } = [];
    public string? SizeColumn { get; init; }
    public int ClusterCount { get; init; } = 3;
    public int ForecastPeriods { get; init; } = 6;
    public string MlTask { get; init; } = "auto";
    public string ImputationStrategy { get; init; } = "drop";
    public List<AnalysisFilter> Filters { get; init; } = [];
}

public sealed class AnalysisFilter {
    public string Column { get; init; } = string.Empty;
    public string Operator { get; init; } = "eq";
    public string? Value { get; init; }
}

public sealed class AnalysisResult {
    public int FilteredRowCount { get; init; }
    public int RenderedRowCount { get; init; }
    public int DroppedRowCount { get; init; }
    public string ChartTitle { get; init; } = string.Empty;
    public List<JsonElement> Traces { get; init; } = [];
    public PlotLayout Layout { get; init; } = new();
    public double? Correlation { get; init; }
    public NumericSummary? XSummary { get; init; }
    public NumericSummary? YSummary { get; init; }
    public RegressionResult? Regression { get; init; }
    public JsonElement? Advanced { get; init; }
    public JsonElement? Report { get; init; }
    public List<string> Insights { get; init; } = [];
}

public sealed class PlotLayout {
    public string XTitle { get; init; } = string.Empty;
    public string YTitle { get; init; } = string.Empty;
    public PlotTheme Theme { get; init; } = new();
}

public sealed class PlotTheme {
    public string PaperColor { get; init; } = "#F7F1EA";
    public string PlotColor { get; init; } = "#FFF9F3";
}

public sealed class NumericSummary {
    public string Column { get; init; } = string.Empty;
    public double Min { get; init; }
    public double Max { get; init; }
    public double Mean { get; init; }
    public double Median { get; init; }
    public double StdDev { get; init; }
}

public sealed class RegressionResult {
    public double Slope { get; init; }
    public double Intercept { get; init; }
    public double RSquared { get; init; }
    public double Correlation { get; init; }
    public double PValue { get; init; }
    public double StandardError { get; init; }
    public string Equation { get; init; } = string.Empty;
}

public sealed class StoredDatasetFile {
    public string Id { get; init; } = string.Empty;
    public string OriginalFileName { get; init; } = string.Empty;
    public string StoredFilePath { get; init; } = string.Empty;
}

public sealed class AnalyticsOptions {
    public string BaseUrl { get; init; } = "http://localhost:8000";
}

public sealed class StorageOptions {
    public string RootPath { get; init; } = "..\\data";
}
