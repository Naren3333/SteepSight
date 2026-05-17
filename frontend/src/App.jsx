import { startTransition, useState } from 'react'
import { runAnalysis, uploadDataset } from './api'
import ControlPanel from './components/ControlPanel'
import DataPreviewTable from './components/DataPreviewTable'
import DatasetUploader from './components/DatasetUploader'
import PlotPanel from './components/PlotPanel'
import './App.css'

const emptyFilter = { column: '', operator: 'eq', value: '' }

function App() {
  const [dataset, setDataset] = useState(null)
  const [analysis, setAnalysis] = useState(null)
  const [busy, setBusy] = useState({ upload: false, analysis: false })
  const [error, setError] = useState('')
  const [request, setRequest] = useState({
    xColumn: '',
    yColumn: '',
    analysisMode: 'visual',
    chartType: 'scatter',
    aggregation: 'none',
    includeRegression: true,
    regressionType: 'linear',
    regressionDegree: 2,
    featureColumns: [],
    sizeColumn: '',
    clusterCount: 3,
    forecastPeriods: 6,
    mlTask: 'auto',
    imputationStrategy: 'drop',
    filters: [emptyFilter],
  })

  const columns = dataset?.profile?.columns ?? []
  const allColumnNames = columns.map((column) => column.name)
  const xCandidates = prioritizeSuggestedColumns(
    dataset?.profile?.suggestedXColumns ?? [],
    allColumnNames,
  )
  const yCandidates = prioritizeSuggestedColumns(
    dataset?.profile?.suggestedYColumns ?? [],
    allColumnNames,
  )
  const numericColumns = columns
    .filter((column) => column.kind === 'numeric')
    .map((column) => column.name)
  const featureSelection = prioritizeSuggestedColumns(request.featureColumns, [])

  const requiresY =
    request.analysisMode === 'forecasting' ||
    request.analysisMode === 'ml' ||
    (request.analysisMode === 'visual' &&
      !['histogram', 'bar', 'pie', 'heatmap'].includes(request.chartType))

  const canRunAnalysis = Boolean(
    dataset &&
      ((request.analysisMode === 'clustering' &&
        (featureSelection.length >= 2 || (request.xColumn && request.yColumn))) ||
        (request.analysisMode === 'ml' && request.yColumn) ||
        (request.analysisMode === 'forecasting' && request.xColumn && request.yColumn) ||
        (request.analysisMode === 'visual' &&
          request.xColumn &&
          (!requiresY || request.yColumn) &&
          (request.chartType !== 'bubble' || request.sizeColumn) &&
          (request.regressionType !== 'multiple' || featureSelection.length >= 2 || request.xColumn)))
  )

  const metrics = dataset
    ? [
        { label: 'Rows', value: dataset.profile.rowCount.toLocaleString(), tone: 'dark' },
        { label: 'Columns', value: columns.length.toString(), tone: 'light' },
        {
          label: 'Numeric',
          value: columns.filter((column) => column.kind === 'numeric').length.toString(),
          tone: 'mid',
        },
        {
          label: 'Categorical',
          value: columns.filter((column) => column.kind === 'categorical').length.toString(),
          tone: 'light',
        },
      ]
    : []

  const step = !dataset ? 1 : !canRunAnalysis ? 2 : analysis ? 3 : 2

  async function handleUpload(event) {
    const file = event.target.files?.[0]
    if (!file) return

    setError('')
    setBusy((current) => ({ ...current, upload: true }))

    try {
      const uploadedDataset = await uploadDataset(file)
      const nextX =
        uploadedDataset.profile.suggestedXColumns?.[0] ??
        uploadedDataset.profile.columns?.[0]?.name ??
        ''
      const nextY =
        uploadedDataset.profile.suggestedYColumns?.[0] ??
        uploadedDataset.profile.columns?.[1]?.name ??
        ''

      startTransition(() => {
        setDataset(uploadedDataset)
        setAnalysis(null)
        setRequest({
          xColumn: nextX,
          yColumn: nextY,
          analysisMode: 'visual',
          chartType: 'scatter',
          aggregation: 'none',
          includeRegression: true,
          regressionType: 'linear',
          regressionDegree: 2,
          featureColumns: [],
          sizeColumn: '',
          clusterCount: 3,
          forecastPeriods: 6,
          mlTask: 'auto',
          imputationStrategy: 'drop',
          filters: [emptyFilter],
        })
      })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy((current) => ({ ...current, upload: false }))
      event.target.value = ''
    }
  }

  async function handleAnalyze() {
    if (!canRunAnalysis) {
      setError('Choose the dataset columns first.')
      return
    }

    setError('')
    setBusy((current) => ({ ...current, analysis: true }))

    try {
      const payload = {
        ...request,
        yColumn:
          request.analysisMode === 'visual' && ['histogram', 'heatmap'].includes(request.chartType)
            ? null
            : request.yColumn || null,
        sizeColumn: request.sizeColumn || null,
        featureColumns: featureSelection,
        filters: request.filters.filter((filter) => filter.column && filter.operator && String(filter.value).trim()),
      }

      const result = await runAnalysis(dataset.id, payload)
      startTransition(() => setAnalysis(result))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy((current) => ({ ...current, analysis: false }))
    }
  }

  function updateRequest(key, value) {
    setRequest((current) => ({ ...current, [key]: value }))
  }

  function updateFilter(index, key, value) {
    setRequest((current) => ({
      ...current,
      filters: current.filters.map((filter, currentIndex) =>
        currentIndex === index ? { ...filter, [key]: value } : filter,
      ),
    }))
  }

  function addFilter() {
    setRequest((current) => ({ ...current, filters: [...current.filters, emptyFilter] }))
  }

  function removeFilter(index) {
    setRequest((current) => ({
      ...current,
      filters:
        current.filters.length === 1
          ? [emptyFilter]
          : current.filters.filter((_, currentIndex) => currentIndex !== index),
    }))
  }

  function toggleFeatureColumn(name) {
    setRequest((current) => ({
      ...current,
      featureColumns: current.featureColumns.includes(name)
        ? current.featureColumns.filter((value) => value !== name)
        : [...current.featureColumns, name],
    }))
  }

  function downloadReport(kind) {
    if (!analysis) return

    const report = analysis.report ?? {
      title: 'SteepSight analysis report',
      subtitle: analysis.chartTitle,
      generated_at: new Date().toISOString(),
      sections: [],
    }

    if (kind === 'json') {
      downloadBlob(
        `${slugify(dataset?.originalFileName ?? 'steepsight')}-report.json`,
        JSON.stringify({ dataset, request, analysis }, null, 2),
        'application/json',
      )
      return
    }

    downloadBlob(
      `${slugify(dataset?.originalFileName ?? 'steepsight')}-report.html`,
      buildHtmlReport(report, analysis, dataset),
      'text/html',
    )
  }

  return (
    <main className="shell">
      <header className="site-header">
        <div className="header-brand">
          <h1 className="brand-name">
            Steep<em>Sight</em>
          </h1>
          <span className="brand-tag">Data Analytics</span>
        </div>
        <p className="header-desc">
          Upload a structured file, pick your columns, and turn raw data into interactive plots,
          regression lines, and readable signals.
        </p>
      </header>

      <nav className="pipeline" aria-label="Progress">
        {[
          { n: 1, label: 'Upload dataset' },
          { n: 2, label: 'Configure analysis' },
          { n: 3, label: 'Read results' },
        ].map(({ n, label }) => (
          <div
            key={n}
            className={`pipeline-step ${step === n ? 'is-active' : step > n ? 'is-done' : ''}`}
          >
            <span className="step-num">{step > n ? 'ok' : n}</span>
            <span className="step-label">{label}</span>
          </div>
        ))}
      </nav>

      <section className="workspace-grid">
        <DatasetUploader
          busyUpload={busy.upload}
          onUpload={handleUpload}
          dataset={dataset}
          metrics={metrics}
        />

        <ControlPanel
          dataset={dataset}
          request={request}
          xCandidates={xCandidates}
          yCandidates={yCandidates}
          allColumnNames={allColumnNames}
          numericColumns={numericColumns}
          requiresY={requiresY}
          canRunAnalysis={canRunAnalysis}
          busyAnalysis={busy.analysis}
          onUpdateRequest={updateRequest}
          onToggleFeatureColumn={toggleFeatureColumn}
          onAddFilter={addFilter}
          onRemoveFilter={removeFilter}
          onUpdateFilter={updateFilter}
          onAnalyze={handleAnalyze}
        />
      </section>

      {error && <p className="error-banner">Warning: {error}</p>}

      <section className="results-grid">
        <article className="card chart-card">
          <div className="card-header">
            <p className="card-kicker">Step 03 - Results</p>
            <h2 className="card-title">Read the picture</h2>
            <p className="card-sub">
              Plotly renders the chart; the analytics service returns narrative hints and regression
              details when available.
            </p>
          </div>

          {analysis && (
            <div className="report-actions">
              <button type="button" className="ghost-button" onClick={() => downloadReport('html')}>
                Download HTML report
              </button>
              <button type="button" className="ghost-button" onClick={() => downloadReport('json')}>
                Download JSON report
              </button>
            </div>
          )}

          {analysis ? (
            <PlotPanel analysis={analysis} />
          ) : (
            <div className="empty-chart">
              <strong>Your chart will appear here</strong>
              <span>Upload a file, pick columns, and run the first analysis.</span>
            </div>
          )}

          {analysis?.insights?.length > 0 && (
            <ul className="insight-list">
              {analysis.insights.map((insight) => (
                <li key={insight}>{insight}</li>
              ))}
            </ul>
          )}
        </article>

        <article className="card side-card">
          <div className="card-header">
            <p className="card-kicker">Dataset view</p>
            <h2 className="card-title">Columns and preview</h2>
            <p className="card-sub">Field profiles and sample rows from the uploaded file.</p>
          </div>

          <div className="dataset-layout">
            {(analysis?.advanced || analysis?.regression) && (
              <div className="dataset-summary-grid">
                {analysis?.advanced && (
                  <div className="advanced-card">
                    <h3>Advanced outputs</h3>
                    {renderAdvancedSummary(analysis.advanced)}
                  </div>
                )}

                {analysis?.regression && (
                  <div className="regression-card">
                    <h3>Regression snapshot</h3>
                    <p>{analysis.regression.equation}</p>
                    <dl>
                      <div>
                        <dt>R-squared</dt>
                        <dd>{formatNumber(analysis.regression.rSquared)}</dd>
                      </div>
                      <div>
                        <dt>Correlation</dt>
                        <dd>{formatNumber(analysis.regression.correlation)}</dd>
                      </div>
                      <div>
                        <dt>P-value</dt>
                        <dd>{formatNumber(analysis.regression.pValue)}</dd>
                      </div>
                      <div>
                        <dt>Std. error</dt>
                        <dd>{formatNumber(analysis.regression.standardError)}</dd>
                      </div>
                    </dl>
                  </div>
                )}
              </div>
            )}

            <DataPreviewTable
              rows={dataset?.profile?.previewRows}
              columns={allColumnNames}
              formatCell={formatCell}
            />

            {columns.length ? (
              <section className="dataset-section">
                <div className="dataset-section-head">
                  <h3>Column profiles</h3>
                </div>
                <div className="column-list">
                  {columns.map((column) => (
                    <article key={column.name} className="column-card">
                      <div className="column-header">
                        <strong>{column.name}</strong>
                        <span className="column-kind">{column.kind}</span>
                      </div>
                      <p>
                        {column.nonNullCount} filled - {column.nullCount} empty - {column.uniqueCount} unique
                      </p>
                      {typeof column.mean === 'number' ? (
                        <small>
                          {formatNumber(column.min)} - {formatNumber(column.max)} | mean {formatNumber(column.mean)}
                        </small>
                      ) : (
                        <small>{column.sampleValues.join(' - ') || 'No sample values'}</small>
                      )}
                    </article>
                  ))}
                </div>
              </section>
            ) : (
              <div className="empty-state">
                <strong>No dataset loaded yet</strong>
                <span>Column profiles appear after the first upload.</span>
              </div>
            )}
          </div>
        </article>
      </section>
    </main>
  )
}

function formatNumber(value) {
  if (typeof value !== 'number' || Number.isNaN(value)) return 'n/a'
  return new Intl.NumberFormat('en-US', { maximumFractionDigits: 3 }).format(value)
}

function formatCell(value) {
  if (value === null || value === undefined) return '-'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function prioritizeSuggestedColumns(suggested, allColumns) {
  const seen = new Set()
  const ordered = []

  for (const name of [...suggested, ...allColumns]) {
    if (!name || seen.has(name)) continue
    seen.add(name)
    ordered.push(name)
  }

  return ordered
}

function renderAdvancedSummary(advanced) {
  const clustering = advanced?.clustering
  const forecasting = advanced?.forecasting
  const ml = advanced?.ml

  return (
    <div className="advanced-summary">
      {clustering && (
        <div className="advanced-block">
          <strong>Clustering</strong>
          <p>
            {clustering.cluster_count} clusters across {(clustering.features ?? []).join(', ')}
          </p>
        </div>
      )}
      {forecasting && (
        <div className="advanced-block">
          <strong>Forecasting</strong>
          <p>{forecasting.periods} projected points generated.</p>
        </div>
      )}
      {ml && (
        <div className="advanced-block">
          <strong>Machine learning</strong>
          <p>
            {ml.task} score: {formatNumber(ml.accuracy ?? ml.r_squared)}
          </p>
        </div>
      )}
      {!clustering && !forecasting && !ml && (
        <div className="advanced-block">
          <strong>Regression</strong>
          <p>{advanced?.regression_type ?? 'Advanced metrics are available in the report.'}</p>
        </div>
      )}
    </div>
  )
}

function downloadBlob(filename, contents, mimeType) {
  const blob = new Blob([contents], { type: mimeType })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  anchor.click()
  URL.revokeObjectURL(url)
}

function slugify(value) {
  return String(value)
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
}

function buildHtmlReport(report, analysis, dataset) {
  const sections = (report.sections ?? [])
    .map(
      (section) => `
        <section style="margin:24px 0;">
          <h2>${escapeHtml(section.heading ?? '')}</h2>
          <p>${escapeHtml(section.summary ?? '')}</p>
          <ul>${(section.bullets ?? []).map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>
        </section>
      `,
    )
    .join('')

  return `<!doctype html>
  <html>
    <head>
      <meta charset="utf-8" />
      <title>${escapeHtml(report.title ?? 'SteepSight report')}</title>
      <style>
        body { font-family: Georgia, serif; padding: 40px; color: #222326; background: #ffffe3; }
        h1, h2 { color: #4a4a4a; }
        .meta { color: #6d8196; margin-bottom: 24px; }
      </style>
    </head>
    <body>
      <h1>${escapeHtml(report.title ?? 'SteepSight analysis report')}</h1>
      <p class="meta">${escapeHtml(report.subtitle ?? analysis.chartTitle ?? '')}</p>
      <p class="meta">Dataset: ${escapeHtml(dataset?.originalFileName ?? 'unknown')}</p>
      ${sections}
    </body>
  </html>`
}

function escapeHtml(value) {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
}

export default App
