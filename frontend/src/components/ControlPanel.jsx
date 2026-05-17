import FilterBuilder from './FilterBuilder'

const chartOptions = [
  { value: 'area', label: 'Area plot' },
  { value: 'scatter', label: 'Scatter plot' },
  { value: 'line', label: 'Line plot' },
  { value: 'bar', label: 'Bar chart' },
  { value: 'histogram', label: 'Histogram' },
  { value: 'box', label: 'Box plot' },
  { value: 'violin', label: 'Violin plot' },
  { value: 'pie', label: 'Pie chart' },
  { value: 'bubble', label: 'Bubble chart' },
  { value: 'heatmap', label: 'Heatmap' },
]

const analysisModes = [
  { value: 'visual', label: 'Visual analytics' },
  { value: 'clustering', label: 'Clustering' },
  { value: 'forecasting', label: 'Forecasting' },
  { value: 'ml', label: 'Machine learning' },
]

const regressionTypes = [
  { value: 'linear', label: 'Linear regression' },
  { value: 'polynomial', label: 'Polynomial regression' },
  { value: 'multiple', label: 'Multiple regression' },
]

const mlTaskOptions = [
  { value: 'auto', label: 'Auto detect' },
  { value: 'regression', label: 'Regression model' },
  { value: 'classification', label: 'Classification model' },
]

const aggregationOptions = [
  { value: 'none', label: 'None' },
  { value: 'mean', label: 'Mean' },
  { value: 'sum', label: 'Sum' },
  { value: 'median', label: 'Median' },
  { value: 'min', label: 'Min' },
  { value: 'max', label: 'Max' },
  { value: 'count', label: 'Count' },
]

const imputationOptions = [
  { value: 'drop', label: 'Drop missing rows' },
  { value: 'mean', label: 'Fill with mean' },
  { value: 'zero', label: 'Fill with zero' },
]

function ControlPanel({
  dataset,
  request,
  xCandidates,
  yCandidates,
  allColumnNames,
  numericColumns,
  requiresY,
  canRunAnalysis,
  busyAnalysis,
  onUpdateRequest,
  onToggleFeatureColumn,
  onAddFilter,
  onRemoveFilter,
  onUpdateFilter,
  onAnalyze,
}) {
  const showFeaturePicker =
    request.analysisMode === 'clustering' ||
    request.analysisMode === 'ml' ||
    request.chartType === 'heatmap' ||
    request.regressionType === 'multiple'

  return (
    <article className={`card control-card ${!dataset ? 'is-locked' : ''}`}>
      <div className="card-header">
        <p className="card-kicker">Step 02 - Configure</p>
        <h2 className="card-title">Shape the comparison</h2>
        <p className="card-sub">
          {!dataset
            ? 'Upload a dataset first to unlock these controls.'
            : 'Select columns, choose a chart type, and add optional filters.'}
        </p>
      </div>

      <div className="control-grid">
        <label>
          Analysis mode
          <select
            value={request.analysisMode}
            onChange={(event) => onUpdateRequest('analysisMode', event.target.value)}
            disabled={!dataset}
          >
            {analysisModes.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <label>
          Chart type
          <select
            value={request.chartType}
            onChange={(event) => onUpdateRequest('chartType', event.target.value)}
            disabled={!dataset || request.analysisMode !== 'visual'}
          >
            {chartOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <label>
          Aggregation
          <select
            value={request.aggregation}
            onChange={(event) => onUpdateRequest('aggregation', event.target.value)}
            disabled={!dataset || request.analysisMode !== 'visual'}
          >
            {aggregationOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <label>
          Missing-value handling
          <select
            value={request.imputationStrategy}
            onChange={(event) => onUpdateRequest('imputationStrategy', event.target.value)}
            disabled={!dataset}
          >
            {imputationOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <label>
          X-axis column
          <select
            value={request.xColumn}
            onChange={(event) => onUpdateRequest('xColumn', event.target.value)}
            disabled={!dataset}
          >
            <option value="">- select -</option>
            {xCandidates.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>

        <label>
          Y-axis column {!requiresY && <span style={{ opacity: 0.45 }}>(optional)</span>}
          <select
            value={request.yColumn}
            onChange={(event) => onUpdateRequest('yColumn', event.target.value)}
            disabled={
              !dataset ||
              (request.analysisMode === 'visual' && ['histogram', 'heatmap'].includes(request.chartType))
            }
          >
            <option value="">- select -</option>
            {yCandidates.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>
      </div>

      {request.analysisMode === 'visual' && (
        <div className="control-grid control-grid--secondary">
          <label>
            Regression type
            <select
              value={request.regressionType}
              onChange={(event) => onUpdateRequest('regressionType', event.target.value)}
              disabled={!dataset}
            >
              {regressionTypes.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>

          <label>
            Polynomial degree
            <input
              type="text"
              value={request.regressionDegree}
              onChange={(event) => onUpdateRequest('regressionDegree', Number(event.target.value) || 2)}
              disabled={!dataset || request.regressionType !== 'polynomial'}
            />
          </label>

          <label>
            Bubble size column
            <select
              value={request.sizeColumn}
              onChange={(event) => onUpdateRequest('sizeColumn', event.target.value)}
              disabled={!dataset || request.chartType !== 'bubble'}
            >
              <option value="">- select -</option>
              {numericColumns.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}

      {request.analysisMode === 'forecasting' && (
        <div className="control-grid control-grid--secondary">
          <label>
            Forecast periods
            <input
              type="text"
              value={request.forecastPeriods}
              onChange={(event) => onUpdateRequest('forecastPeriods', Number(event.target.value) || 1)}
              disabled={!dataset}
            />
          </label>
        </div>
      )}

      {request.analysisMode === 'clustering' && (
        <div className="control-grid control-grid--secondary">
          <label>
            Cluster count
            <input
              type="text"
              value={request.clusterCount}
              onChange={(event) => onUpdateRequest('clusterCount', Number(event.target.value) || 2)}
              disabled={!dataset}
            />
          </label>
        </div>
      )}

      {request.analysisMode === 'ml' && (
        <div className="control-grid control-grid--secondary">
          <label>
            ML task
            <select
              value={request.mlTask}
              onChange={(event) => onUpdateRequest('mlTask', event.target.value)}
              disabled={!dataset}
            >
              {mlTaskOptions.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}

      {showFeaturePicker && (
        <div className="feature-pool">
          <div className="filter-header">
            <h3>Feature columns</h3>
          </div>
          <div className="feature-grid">
            {allColumnNames.map((name) => (
              <button
                type="button"
                key={name}
                className={`feature-chip ${request.featureColumns.includes(name) ? 'is-selected' : ''}`}
                onClick={() => onToggleFeatureColumn(name)}
                disabled={!dataset}
              >
                {name}
              </button>
            ))}
          </div>
        </div>
      )}

      <label className="toggle">
        <input
          type="checkbox"
          checked={request.includeRegression}
          disabled={
            !dataset ||
            request.analysisMode !== 'visual' ||
            ['histogram', 'heatmap'].includes(request.chartType)
          }
          onChange={(event) => onUpdateRequest('includeRegression', event.target.checked)}
        />
        Overlay linear regression line when columns support it
      </label>

      <FilterBuilder
        datasetLoaded={Boolean(dataset)}
        filters={request.filters}
        allColumnNames={allColumnNames}
        onAddFilter={onAddFilter}
        onRemoveFilter={onRemoveFilter}
        onUpdateFilter={onUpdateFilter}
      />

      <button
        type="button"
        className="primary-button"
        disabled={!canRunAnalysis || busyAnalysis}
        onClick={onAnalyze}
      >
        {busyAnalysis ? 'Running analysis...' : 'Run analysis ->'}
      </button>
    </article>
  )
}

export default ControlPanel
