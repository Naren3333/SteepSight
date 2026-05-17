const filterOperators = [
  { value: 'eq', label: 'Equals' },
  { value: 'neq', label: 'Not equal' },
  { value: 'contains', label: 'Contains' },
  { value: 'gt', label: '> Greater' },
  { value: 'gte', label: '>= Greater or eq' },
  { value: 'lt', label: '< Less' },
  { value: 'lte', label: '<= Less or eq' },
]

function FilterBuilder({
  datasetLoaded,
  filters,
  allColumnNames,
  onAddFilter,
  onRemoveFilter,
  onUpdateFilter,
}) {
  return (
    <div className="filter-block">
      <div className="filter-header">
        <h3>Filters</h3>
        <button type="button" className="ghost-button" onClick={onAddFilter} disabled={!datasetLoaded}>
          + Add filter
        </button>
      </div>

      {filters.map((filter, index) => (
        <div className="filter-row" key={`${filter.column}-${index}`}>
          <select
            value={filter.column}
            onChange={(event) => onUpdateFilter(index, 'column', event.target.value)}
            disabled={!datasetLoaded}
          >
            <option value="">Column</option>
            {allColumnNames.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>

          <select
            value={filter.operator}
            onChange={(event) => onUpdateFilter(index, 'operator', event.target.value)}
            disabled={!datasetLoaded}
          >
            {filterOperators.map((operator) => (
              <option key={operator.value} value={operator.value}>
                {operator.label}
              </option>
            ))}
          </select>

          <input
            type="text"
            value={filter.value}
            onChange={(event) => onUpdateFilter(index, 'value', event.target.value)}
            placeholder="Value"
            disabled={!datasetLoaded}
          />

          <button
            type="button"
            className="ghost-button"
            onClick={() => onRemoveFilter(index)}
            disabled={!datasetLoaded}
          >
            x
          </button>
        </div>
      ))}
    </div>
  )
}

export default FilterBuilder
