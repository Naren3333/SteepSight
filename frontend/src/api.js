const API_BASE = import.meta.env.VITE_API_BASE_URL ?? '/api'
let csrfTokenCache = null

async function readJson(response) {
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) {
    const message =
      payload?.message ??
      payload?.detail ??
      payload?.title ??
      'The request could not be completed.'
    throw new Error(message)
  }

  return payload
}

export async function uploadDataset(file) {
  const csrfToken = await getCsrfToken()
  const formData = new FormData()
  formData.append('file', file)

  const response = await fetch(`${API_BASE}/datasets/upload`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'X-CSRF-TOKEN': csrfToken,
    },
    body: formData,
  })

  return readJson(response)
}

export async function runAnalysis(datasetId, request) {
  const response = await fetch(`${API_BASE}/datasets/${datasetId}/analysis`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(request),
  })

  return readJson(response)
}

async function getCsrfToken() {
  if (csrfTokenCache) {
    return csrfTokenCache
  }

  const response = await fetch(`${API_BASE}/security/csrf-token`, {
    method: 'GET',
    credentials: 'include',
  })
  const payload = await readJson(response)
  csrfTokenCache = payload?.requestToken
  if (!csrfTokenCache) {
    throw new Error('Unable to initialize upload security token.')
  }
  return csrfTokenCache
}
