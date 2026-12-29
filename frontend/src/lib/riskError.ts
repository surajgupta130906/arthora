// Only surface known status codes. Raw server responses may contain sensitive details.
export function riskFailure(status?: number, code?: string, reason?: string) {
  if (code === "ECONNABORTED" || code === "ETIMEDOUT" || status === 504)
    return "Analysis timed out. Check the backend terminal before retrying.";
  if (status === 401) return "Your session expired. Sign in again.";
  if (status === 403) return "You don’t have permission to run this analysis. Reopen the workspace.";
  if (status === 404 || status === 405)
    return "Risk analysis is unavailable for this workspace. Check that both servers are running the same version.";
  if (status === 503 && reason === "dependencies")
    return "The backend couldn’t load the prediction libraries. Check the backend virtual environment and requirements.";
  if (status === 503 && reason === "permissions")
    return "The database account lacks permission to read or save risk results. Check the risk table permissions.";
  if (!status || status === 502)
    return "Cannot reach the analysis server. Check that the backend is running and retry.";
  return "Risk analysis failed (HTTP " + status + "). Check the backend terminal for the risk-intelligence error.";
}
