using System.Net.Http.Json;
using System.Text.Json;
using SteepSight.Api.Models;

namespace SteepSight.Api.Services;

public sealed class AnalyticsClient(HttpClient httpClient) {
    private static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web) {
        PropertyNameCaseInsensitive = true,
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower
    };

    public async Task<string> GetHealthAsync(CancellationToken cancellationToken) {
        using var response = await httpClient.GetAsync("/health", cancellationToken);
        await EnsureSuccessAsync(response, cancellationToken);

        var payload = await response.Content.ReadFromJsonAsync<Dictionary<string, string>>(JsonOptions, cancellationToken);
        return payload?.GetValueOrDefault("status") ?? "unknown";
    }

    public async Task<DatasetProfile> ProfileAsync(string filePath, string originalFileName, CancellationToken cancellationToken) {
        using var response = await httpClient.PostAsJsonAsync("/datasets/profile", new {
            file_path = filePath,
            original_file_name = originalFileName
        }, cancellationToken);

        await EnsureSuccessAsync(response, cancellationToken);

        return await response.Content.ReadFromJsonAsync<DatasetProfile>(JsonOptions, cancellationToken)
            ?? throw new InvalidOperationException("Analytics service returned an empty profile.");
    }

    public async Task<AnalysisResult> AnalyzeAsync(string filePath, AnalysisRequest request, CancellationToken cancellationToken) {
        using var response = await httpClient.PostAsJsonAsync("/datasets/analyze", new {
            file_path = filePath,
            x_column = request.XColumn,
            y_column = request.YColumn,
            chart_type = request.ChartType,
            aggregation = request.Aggregation,
            include_regression = request.IncludeRegression,
            analysis_mode = request.AnalysisMode,
            regression_type = request.RegressionType,
            regression_degree = request.RegressionDegree,
            feature_columns = request.FeatureColumns,
            size_column = request.SizeColumn,
            cluster_count = request.ClusterCount,
            forecast_periods = request.ForecastPeriods,
            ml_task = request.MlTask,
            imputation_strategy = request.ImputationStrategy,
            filters = request.Filters.Select(filter => new {
                column = filter.Column,
                @operator = filter.Operator,
                value = filter.Value
            })
        }, cancellationToken);

        await EnsureSuccessAsync(response, cancellationToken);

        return await response.Content.ReadFromJsonAsync<AnalysisResult>(JsonOptions, cancellationToken)
            ?? throw new InvalidOperationException("Analytics service returned an empty analysis result.");
    }

    private static async Task EnsureSuccessAsync(HttpResponseMessage response, CancellationToken cancellationToken) {
        if (response.IsSuccessStatusCode) {
            return;
        }

        var detail = await response.Content.ReadAsStringAsync(cancellationToken);
        throw new InvalidOperationException(detail);
    }
}
