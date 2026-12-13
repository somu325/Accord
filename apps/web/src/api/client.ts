import createClient from "openapi-fetch";
import { getAuthToken, setAuthToken } from "../auth/token";
import type { components, paths } from "./schema";

export type ApiErrorShape = components["schemas"]["ApiError"];

export class EnvelopeError extends Error {
  readonly status: string;
  readonly httpStatus: number;
  readonly code: string;
  readonly nextAction: string;
  readonly correlationId: string;

  constructor(params: {
    status: string;
    httpStatus: number;
    code: string;
    message: string;
    nextAction: string;
    correlationId: string;
  }) {
    super(params.message);
    this.name = "EnvelopeError";
    this.status = params.status;
    this.httpStatus = params.httpStatus;
    this.code = params.code;
    this.nextAction = params.nextAction;
    this.correlationId = params.correlationId;
  }
}

let unauthorizedListener: (() => void) | null = null;

export function setUnauthorizedListener(listener: (() => void) | null): void {
  unauthorizedListener = listener;
}

export function createApiClient(getToken: () => string | null = getAuthToken) {
  const baseUrl =
    (import.meta.env as Record<string, string | undefined>).VITE_API_BASE_URL ??
    "";
  const api = createClient<paths>({ baseUrl });
  api.use({
    onRequest({ request }) {
      const token = getToken();
      if (token && !request.headers.has("Authorization")) {
        request.headers.set("Authorization", `Bearer ${token}`);
      }
      if (!request.headers.has("X-Correlation-Id")) {
        const bytes = crypto.getRandomValues(new Uint8Array(16));
        const correlationId = Array.from(bytes, (byte) =>
          byte.toString(16).padStart(2, "0"),
        ).join("");
        request.headers.set("X-Correlation-Id", correlationId);
      }
      return request;
    },
    onResponse({ response }) {
      if (response.status === 401) {
        setAuthToken(null);
        unauthorizedListener?.();
      }
      return response;
    },
  });
  return api;
}

export const client = createApiClient();

interface RawEnvelope<T> {
  status?: string;
  data?: T | null;
  error?: {
    code?: string;
    message?: string;
    next_action?: string;
  } | null;
  correlation_id?: string;
}

export function unwrapEnvelope<T>(result: {
  data?: RawEnvelope<T>;
  error?: unknown;
  response: Response;
}): T {
  const body = (result.data ?? result.error) as RawEnvelope<T> | undefined;
  if (
    result.response.ok &&
    body &&
    body.data !== undefined &&
    body.data !== null
  ) {
    return body.data;
  }
  const errObj = body?.error;
  throw new EnvelopeError({
    status: body?.status ?? "unavailable",
    httpStatus: result.response.status,
    code: errObj?.code ?? `HTTP_${result.response.status}`,
    message: errObj?.message ?? "Request failed.",
    nextAction: errObj?.next_action ?? "Please try again.",
    correlationId:
      body?.correlation_id ??
      result.response.headers.get("X-Correlation-Id") ??
      "",
  });
}
