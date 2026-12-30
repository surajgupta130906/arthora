import { useEffect, useState } from "react";
import axios from "axios";
import { riskFailure } from "./riskError";
import { workspaceClient } from "../services/workspaceApi";

export function useReport<T>(token: string, path: string, revision: number, request: number, track = false, keepPreview = false) {
  const [result, setResult] = useState<{ path: string; revision: number; request: number; data?: T; error?: string }>();
  useEffect(() => {
    if (!request) return;
    const controller = new AbortController();
    const key = { path, revision, request };
    workspaceClient(token).request<T>({ url: path, method: track ? "post" : "get", signal: controller.signal })
      .then(({ data }) => { if (!controller.signal.aborted) setResult({ ...key, data }); })
      .catch(error => {
        if (controller.signal.aborted) return;
        const failure = axios.isAxiosError(error)
          ? riskFailure(error.response?.status, error.code, error.response?.headers["x-risk-error"])
          : "Unable to read the analysis response.";
        setResult({ ...key, error: failure });
      });
    return () => controller.abort();
  }, [token, path, revision, request, track]);
  if (result?.path !== path || result.revision !== revision) return;
  const refreshing = result.request !== request;
  if (refreshing && !(keepPreview && result.data)) return;
  return { ...result, refreshing };
}
