"""Read-only Azure Monitor query adapter for explicitly configured workspaces."""

import os
from uuid import UUID

import httpx

QUERIES = {
    "failed-requests": "AppRequests | where Success == false | summarize Count=count() by ResultCode",
    "authentication": "AppRequests | where ResultCode in ('401','403') | summarize Count=count() by ResultCode",
    "dependencies": "AppDependencies | where Success == false | summarize Failures=count() by Type, ResultCode",
    "latency": "AppRequests | summarize P95=percentile(DurationMs,95) by bin(TimeGenerated,15m)",
    "integration-incidents": "AppTraces | where Message has 'delivery_failed' | summarize Count=count() by bin(TimeGenerated,15m)",
    "availability": "AppAvailabilityResults | summarize Percent=100.0*countif(Success)/count() by bin(TimeGenerated,1h)",
}


def query(name: str) -> dict | None:
    workspace = os.environ.get("AZURE_LOG_WORKSPACE_ID", "")
    tenant = os.environ.get("AZURE_TENANT_ID", "")
    client_id = os.environ.get("AZURE_CLIENT_ID", "")
    secret = os.environ.get("AZURE_CLIENT_SECRET", "")
    if not all((workspace, tenant, client_id, secret)):
        return None
    token_url = f"https://login.microsoftonline.com/{UUID(tenant)}/oauth2/v2.0/token"
    query_url = f"https://api.loganalytics.azure.com/v1/workspaces/{UUID(workspace)}/query"
    with httpx.Client(timeout=10, follow_redirects=False) as client:
        token_result = client.post(token_url, data={
            "grant_type": "client_credentials", "client_id": str(UUID(client_id)),
            "client_secret": secret, "scope": "https://api.loganalytics.io/.default",
        })
        token_result.raise_for_status()
        token = token_result.json()["access_token"]
        result = client.post(query_url, headers={"Authorization": f"Bearer {token}"},
                             json={"query": QUERIES[name], "timespan": "PT24H"})
        result.raise_for_status()
    return {"query": name, "tables": result.json()["tables"]}
