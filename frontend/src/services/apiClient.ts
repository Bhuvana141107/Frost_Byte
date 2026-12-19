import { awsEnv, isApiConfigured } from './awsConfig';

export class ApiError extends Error {
  status: number;
  constructor(message: string, status = 500) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

export async function apiGet<T>(
  path: string,
  params?: Record<string, string | number | undefined>,
  token?: string
): Promise<T> {
  if (!isApiConfigured()) {
    throw new ApiError(
      'Amazon API Gateway endpoint (VITE_API_BASE_URL) is not configured.',
      503
    );
  }

  const url = new URL(`${awsEnv.apiBaseUrl}${path.startsWith('/') ? path : `/${path}`}`);
  if (params) {
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== '') {
        url.searchParams.set(key, String(value));
      }
    });
  }

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 12000);

  try {
    const response = await fetch(url.toString(), {
      method: 'GET',
      headers: {
        Accept: 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      signal: controller.signal,
    });

    if (!response.ok) {
      let detail = '';
      try {
        const errBody = (await response.json()) as { error?: { message?: string } };
        if (errBody?.error?.message) {
          detail = `: ${errBody.error.message}`;
        }
      } catch {
        // Non-JSON error body
      }
      throw new ApiError(
        `Backend API (${awsEnv.apiBaseUrl}) returned status ${response.status}${detail}`,
        response.status
      );
    }

    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError(`Request to backend (${awsEnv.apiBaseUrl}) timed out.`, 504);
    }
    throw new ApiError(
      err instanceof Error ? err.message : `Network error communicating with backend (${awsEnv.apiBaseUrl}).`,
      500
    );
  } finally {
    clearTimeout(timeoutId);
  }
}

export async function apiPost<T>(
  path: string,
  payload: Record<string, unknown>,
  token?: string
): Promise<T> {
  if (!isApiConfigured()) {
    throw new ApiError('Backend API endpoint (VITE_API_BASE_URL) is not configured.', 503);
  }
  const url = `${awsEnv.apiBaseUrl}${path.startsWith('/') ? path : `/${path}`}`;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 12000);
  try {
    const response = await fetch(url, {
      method: 'POST',
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });
    if (!response.ok) {
      let detail = '';
      try {
        const errBody = (await response.json()) as { error?: { message?: string } };
        if (errBody?.error?.message) {
          detail = `: ${errBody.error.message}`;
        }
      } catch {
        // Non-JSON error body
      }
      throw new ApiError(
        `Backend API (${awsEnv.apiBaseUrl}) returned status ${response.status}${detail}`,
        response.status
      );
    }
    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError(`Request to backend (${awsEnv.apiBaseUrl}) timed out.`, 504);
    }
    throw new ApiError(
      err instanceof Error ? err.message : `Network error communicating with backend (${awsEnv.apiBaseUrl}).`,
      500
    );
  } finally {
    clearTimeout(timeoutId);
  }
}
