# SteepSight Performance and Architectural Improvements

This plan applies the previously identified improvements to the C# API, Python Analytics, and React Frontend in order to increase stability, performance, and maintainability.

## User Review Required

> [!IMPORTANT]
> The database implementation will migrate the backend from unstructured JSON files to **SQLite**. Existing `.json` files inside `data/datasets/` will not be automatically migrated. If there's essential existing data, a migration script would be needed, otherwise, the app will just start with a fresh database for mapped records. Is it okay to wipe or ignore legacy uploads?
> 
> Also, frontend component splitting will fundamentally refactor `App.jsx`.

## Proposed Changes

---

### Python Analytics Component

Improve caching, ML robustness, and JSON payload sizes.

#### [MODIFY] `analytics/requirements.txt`
- Add `fastparquet` or `pyarrow` for saving dataframes in an optimized format.
- Ensure all required packages are present.

#### [MODIFY] `analytics/steepsight_analytics/main.py`
- Modify `load_dataframe`. Instead of parsing `read_csv` every time, check for an equivalent `filename.parquet`. If it doesn't exist, load the CSV/Excel, then immediately use `.to_parquet()` into the same path so subsequent analysis on that file avoids CSV parsing.
- Implement Downsampling: In `build_chart` and clustering functions, if `len(frame) > 10000`, sample down to exactly 10,000 using `df.sample(n=10000)` to ensure we do not crash browser Plotly renders with 100+ MB payload sizes.
- ML Imputation: Update `build_multiple_regression` or general ML blocks to apply `sklearn.impute.SimpleImputer` on missing values (e.g., using mean or median) instead of aggressively calling `.dropna()`. Add an `imputation_strategy` field to `AnalysisRequest`.

---

### C# API Component

Improve resilience and abstract database storage.

#### [MODIFY] `api/SteepSight.Api.csproj`
- Add Nuget dependencies:
  - `Microsoft.EntityFrameworkCore.Sqlite`
  - `Microsoft.EntityFrameworkCore.Design`
  - `Microsoft.Extensions.Http.Resilience` (for Polly standard resilience)

#### [NEW] `api/Services/AppDbContext.cs`
- Create an Entity Framework `AppDbContext`.
- Add a `DbSet<DatasetRecord> DatasetRecords`. Map `Profile` to a JSON column using `.ToJson()` if EF core 8 supports it, or serialize it.

#### [MODIFY] `api/Services/DatasetStore.cs`
- Refactor the class to replace `File.Create(jsonPath)` with inserting into `AppDbContext` and saving changes, ensuring concurrency safety and standardized SQL queries.

#### [MODIFY] `api/Program.cs`
- Hook up standard Polly resilience strategy: `builder.Services.AddHttpClient<AnalyticsClient>(...).AddStandardResilienceHandler();`
- Update Antiforgery / Upload security: Remove `.DisableAntiforgery()` or secure the endpoint properly. Add magic byte checks (e.g., checking if the first bytes match XLS/XLSX/CSV forms) to reject invalid binary uploads early.

#### [MODIFY] `api/Models/Contracts.cs`
- Add `ImputationStrategy` to `AnalysisRequest`.

---

### React Frontend Component

Refactor the massive `App.jsx` into small, modular components.

#### [MODIFY] `frontend/src/App.jsx`
- Replace the monolithic application structure. Abstract the logic mapping strictly to top-level layout management. 

#### [NEW] `frontend/src/components/DatasetUploader.jsx`
- Encapsulate the Dropzone, file upload tracking, profile insight summary, and `DatasetStore` calls.

#### [NEW] `frontend/src/components/ControlPanel.jsx`
- Encapsulate Chart typings, axes choices, filtering rules, and ML properties.
- Add an imputation toggle (e.g., "Drop Missing", "Fill Mean", "Fill Zero").

#### [NEW] `frontend/src/components/FilterBuilder.jsx`
- Specific component for defining analysis subset filters (`Column > Value`).

#### [NEW] `frontend/src/components/DataPreviewTable.jsx`
- Encapsulate the large HTML table mapping rows.

## Open Questions

- Should we use `pyarrow` or `fastparquet` in the Python analytics layer? Both work great, but `pyarrow` requires C-extensions which are usually prebuilt but occasionally tricky on some OS.
- Are you okay with ignoring any previously uploaded datasets currently in the local `data/datasets` file directory when migrating to SQLite?

## Verification Plan

### Automated Tests
- Build C# project, run Python analysis.

### Manual Verification
- Upload a relatively large CSV (or regular CSV), ensuring it writes to SQLite successfully and creates a `.parquet` file in the python layer.
- Try changing columns repeatedly and notice that subsequent requests are faster because parsing is skipped.
- Test missing value configurations and see that rows are maintained (imputed) rather than dropped.
