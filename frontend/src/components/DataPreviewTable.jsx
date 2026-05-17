function DataPreviewTable({ rows, columns, formatCell }) {
  if (!rows?.length || !columns?.length) {
    return null
  }

  return (
    <section className="dataset-section">
      <div className="dataset-section-head">
        <h3>Preview rows</h3>
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {columns.map((name) => (
                <th key={name}>{name}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, rowIndex) => (
              <tr key={rowIndex}>
                {columns.map((name) => (
                  <td key={`${rowIndex}-${name}`}>{formatCell(row[name])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

export default DataPreviewTable
