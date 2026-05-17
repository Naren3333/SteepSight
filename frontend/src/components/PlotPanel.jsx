import { useDeferredValue, useEffect, useRef } from 'react'

function PlotPanel({ analysis }) {
  const hostRef = useRef(null)
  const deferredAnalysis = useDeferredValue(analysis)
  const pieTrace = deferredAnalysis?.traces?.find((trace) => trace?.type === 'pie')

  if (pieTrace) {
    return <PiePanel analysis={deferredAnalysis} trace={sanitizeTrace(pieTrace)} />
  }

  useEffect(() => {
    if (!hostRef.current || !deferredAnalysis) {
      return undefined
    }

    let isCancelled = false

    async function renderPlot() {
      const Plotly = (await import('plotly.js-dist-min')).default
      if (isCancelled || !hostRef.current) {
        return
      }

      const traces = deferredAnalysis.traces.map((trace, index) => applyThemeToTrace(sanitizeTrace(trace), index))

      const layout = {
        title: {
          text: deferredAnalysis.chartTitle,
          x: 0.5,
          xanchor: 'center',
          font: {
            family: '"Cormorant Garamond", "Palatino Linotype", serif',
            color: '#FFFFE3',
            size: 30,
          },
        },
        autosize: true,
        height: 720,
        paper_bgcolor: 'rgba(255, 255, 255, 0)',
        plot_bgcolor: 'rgba(54, 57, 62, 0.42)',
        font: {
          family: '"DM Sans", "Trebuchet MS", sans-serif',
          color: '#FFFFE3',
        },
        margin: { t: 110, r: 32, b: 72, l: 72 },
        legend: {
          orientation: 'h',
          x: 1,
          xanchor: 'right',
          y: 1.08,
          yanchor: 'bottom',
          font: {
            color: '#D5D5CA',
          },
        },
        xaxis: {
          title: {
            text: deferredAnalysis.layout.xTitle,
            font: { color: 'rgba(255, 255, 227, 0.86)' },
          },
          gridcolor: 'rgba(203, 203, 203, 0.12)',
          zerolinecolor: 'rgba(203, 203, 203, 0.12)',
          tickfont: { color: 'rgba(213, 213, 202, 0.78)' },
        },
        yaxis: {
          title: {
            text: deferredAnalysis.layout.yTitle,
            font: { color: 'rgba(255, 255, 227, 0.86)' },
          },
          gridcolor: 'rgba(203, 203, 203, 0.12)',
          zerolinecolor: 'rgba(203, 203, 203, 0.12)',
          tickfont: { color: 'rgba(213, 213, 202, 0.78)' },
        },
        hoverlabel: {
          bgcolor: '#2E3135',
          bordercolor: 'rgba(203, 203, 203, 0.14)',
          font: {
            color: '#FFFFE3',
            family: '"DM Sans", sans-serif',
          },
        },
        colorway: ['#6D8196', '#CBCBCB', '#8EA1B4', '#7B8B9B', '#A6AFBA', '#5F6570'],
      }

      const config = {
        responsive: true,
        displaylogo: false,
        modeBarButtonsToRemove: ['lasso2d', 'select2d'],
      }

      Plotly.react(hostRef.current, traces, layout, config)
      requestAnimationFrame(() => {
        if (hostRef.current) {
          Plotly.Plots.resize(hostRef.current)
        }
      })
    }

    renderPlot()

    return () => {
      isCancelled = true
      if (hostRef.current) {
        import('plotly.js-dist-min').then(({ default: Plotly }) => {
          if (hostRef.current) {
            Plotly.purge(hostRef.current)
          }
        })
      }
    }
  }, [deferredAnalysis])

  return <div className="plot-surface" ref={hostRef} />
}

function applyThemeToTrace(trace, index) {
  if (!trace || typeof trace !== 'object' || Array.isArray(trace)) {
    return trace
  }

  const palette = ['#6D8196', '#CBCBCB', '#8EA1B4', '#A6AFBA', '#7B8B9B']
  const color = palette[index % palette.length]
  const themedTrace = { ...trace }
  const traceName = String(themedTrace.name ?? '').toLowerCase()

  if (themedTrace.type === 'pie') {
    return themedTrace
  }

  const themedColor = traceName.includes('forecast')
    ? '#E1B36F'
    : traceName.includes('observed')
      ? '#8CA3BC'
      : color

  if (themedTrace.marker && typeof themedTrace.marker === 'object') {
    themedTrace.marker = {
      ...themedTrace.marker,
      color: themedTrace.marker.color ?? themedColor,
      opacity: themedTrace.marker.opacity ?? (traceName.includes('observed') ? 0.88 : 0.96),
      line: {
        color: traceName.includes('forecast') ? '#FFF6DA' : '#1F2125',
        width: traceName.includes('forecast') ? 1.4 : 1.2,
        ...(themedTrace.marker.line ?? {}),
      },
    }
  }

  if (themedTrace.line && typeof themedTrace.line === 'object') {
    themedTrace.line = {
      ...themedTrace.line,
      color: themedTrace.line.color ?? themedColor,
      width: themedTrace.line.width ?? (traceName.includes('forecast') ? 4 : 3),
      dash: themedTrace.line.dash ?? (traceName.includes('forecast') ? 'dash' : undefined),
    }
  }

  if (!themedTrace.marker && ['bar', 'histogram', 'box', 'violin'].includes(themedTrace.type)) {
    themedTrace.marker = { color: themedColor }
  }

  return themedTrace
}

function sanitizeTrace(trace) {
  if (Array.isArray(trace)) {
    return trace.map(sanitizeTrace)
  }

  if (!trace || typeof trace !== 'object') {
    return trace
  }

  return Object.fromEntries(
    Object.entries(trace)
      .filter(([, value]) => value !== null && value !== undefined)
      .map(([key, value]) => [key, sanitizeTrace(value)]),
  )
}

function PiePanel({ analysis, trace }) {
  const fallbackColors = ['#D37A1E', '#8C9DB1', '#C7CFC8', '#B78A58', '#6E7886', '#E4C998']
  const labels = Array.isArray(trace?.labels) ? trace.labels : []
  const values = Array.isArray(trace?.values) ? trace.values.map((value) => Number(value) || 0) : []
  const colors = trace?.marker?.colors?.length ? trace.marker.colors : fallbackColors
  const total = values.reduce((sum, value) => sum + value, 0)

  let running = 0
  const segments = values.map((value, index) => {
    const portion = total > 0 ? value / total : 0
    const start = running * 360
    running += portion
    const end = running * 360
    return {
      label: String(labels[index] ?? `Slice ${index + 1}`),
      value,
      color: colors[index % colors.length],
      start,
      end,
      percent: portion * 100,
    }
  })

  const donutBackground = segments.length
    ? `conic-gradient(${segments.map((segment) => `${segment.color} ${segment.start}deg ${segment.end}deg`).join(', ')})`
    : 'conic-gradient(#4B515A 0deg 360deg)'

  return (
    <div className="plot-surface pie-surface">
      <div className="pie-header">
        <h3>{analysis.chartTitle}</h3>
      </div>

      <div className="pie-layout">
        <div className="pie-chart-wrap">
          <div className="pie-donut" style={{ background: donutBackground }}>
            <div className="pie-donut-core">
              <strong>{formatCompact(total)}</strong>
              <span>Total</span>
            </div>
          </div>
        </div>

        <div className="pie-legend">
          {segments.map((segment) => (
            <div className="pie-legend-item" key={segment.label}>
              <span className="pie-legend-swatch" style={{ backgroundColor: segment.color }} />
              <div className="pie-legend-copy">
                <strong>{segment.label}</strong>
                <span>{segment.percent.toFixed(1)}%</span>
              </div>
              <div className="pie-legend-value">{formatCompact(segment.value)}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

function formatCompact(value) {
  return new Intl.NumberFormat('en', {
    notation: 'compact',
    maximumFractionDigits: 1,
  }).format(value)
}

export default PlotPanel
