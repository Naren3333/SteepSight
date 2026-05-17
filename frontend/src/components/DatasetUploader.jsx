import MetricCard from './MetricCard'

function DatasetUploader({ busyUpload, onUpload, dataset, metrics }) {
  return (
    <article className="card upload-card">
      <div className="card-header">
        <p className="card-kicker">Step 01 - Import</p>
        <h2 className="card-title">Bring in a dataset</h2>
        <p className="card-sub">
          CSV, XLS, and XLSX are supported. SteepSight profiles the file and suggests
          strong X/Y candidates automatically.
        </p>
      </div>

      <label className="dropzone">
        <input type="file" accept=".csv,.xls,.xlsx" onChange={onUpload} />
        <span className="dropzone-icon">^</span>
        <strong>
          {busyUpload ? 'Profiling your dataset...' : 'Drop a file, or click to browse'}
        </strong>
        <span>.csv - .xls - .xlsx</span>
      </label>

      {dataset && (
        <div className="dataset-pill">
          <strong>{dataset.originalFileName}</strong>
          <span>{dataset.profile.rowCount.toLocaleString()} rows detected</span>
        </div>
      )}

      {metrics.length > 0 && (
        <div className="metric-grid">
          {metrics.map((metric) => (
            <MetricCard key={metric.label} {...metric} />
          ))}
        </div>
      )}

      {dataset?.profile?.insights?.length > 0 && (
        <ul className="insight-list">
          {dataset.profile.insights.map((insight) => (
            <li key={insight}>{insight}</li>
          ))}
        </ul>
      )}
    </article>
  )
}

export default DatasetUploader
