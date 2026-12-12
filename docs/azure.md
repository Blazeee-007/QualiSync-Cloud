# Optional Azure lab

The repository includes a Terraform configuration for a private Linux VM on an existing subnet. Use a dedicated lab resource group and a subnet with approved SSH access and outbound package/image access. The configuration provisions a NIC and VM with an OS disk. It assumes the Azure Compute and Network providers are registered. [Azure VM Terraform quickstart](https://learn.microsoft.com/en-us/azure/virtual-machines/linux/quick-create-terraform?tabs=azure-cli)

1. Confirm that your subscription allows the selected VM size and image and that your administrator approves the spend. Review compute, disk, egress and any pre-existing VPN, Bastion or NAT charges. Confirm the terms and available credit in your own student subscription.
2. Authenticate via an approved Azure CLI identity. From `infrastructure/terraform`, set `TF_VAR_subscription_id`, `TF_VAR_resource_group`, `TF_VAR_location`, `TF_VAR_subnet_id` and `TF_VAR_ssh_public_key`. Keep local state protected and use an approved remote backend for team deployments.
3. Run `terraform init`, `terraform validate` and `terraform plan -out lab.tfplan`. Review the plan and get explicit approval before running `terraform apply lab.tfplan`.
4. Use the approved private access route to install Docker Engine with Compose and PowerShell, then copy the repository to the VM and follow the local setup. Keep the console bound to VM loopback. Forward `localhost:8080` through the authorized SSH path, for example `ssh -N -L 8080:127.0.0.1:8080 qualisync@PRIVATE_IP` from a client on the private route.
5. When the lab is finished, back up any records you need and use `terraform plan -destroy` and `terraform destroy` from the same state after approval. Check the resource group for leftover disks and separately managed network resources.

## Azure Monitor Logs

Set `AZURE_LOG_WORKSPACE_ID`, `AZURE_TENANT_ID`, `AZURE_CLIENT_ID` and `AZURE_CLIENT_SECRET` on the API service. Grant only workspace query access using the intended lab identity and store its credential securely. Take care with output from Compose commands that expand environment variables. QualiSync uses an Entra client-credentials token and the read-only Azure Monitor Logs query endpoint. [Azure Monitor Logs authentication](https://learn.microsoft.com/en-us/azure/azure-monitor/logs/api/access-api?tabs=rest)

An Administrator can call `GET /api/v1/services/azure-logs/{name}` for six allowlisted reports. The adapter uses a 24-hour lookback. Configure independent telemetry ingestion before expecting data in AppRequests, AppDependencies, AppTraces and AppAvailabilityResults. A disabled adapter returns 503.

| Name | Example KQL |
| --- | --- |
| failed-requests | `AppRequests \| where Success == false \| summarize Count=count() by ResultCode` |
| authentication | `AppRequests \| where ResultCode in ('401','403') \| summarize Count=count() by ResultCode` |
| dependencies | `AppDependencies \| where Success == false \| summarize Failures=count() by Type, ResultCode` |
| latency | `AppRequests \| summarize P95=percentile(DurationMs,95) by bin(TimeGenerated,15m)` |
| integration-incidents | `AppTraces \| where Message has 'delivery_failed' \| summarize Count=count() by bin(TimeGenerated,15m)` |
| availability | `AppAvailabilityResults \| summarize Percent=100.0*countif(Success)/count() by bin(TimeGenerated,1h)` |

VM deployment and Azure Logs access were not tested with a subscription. The lab keeps RabbitMQ, Redis and PostgreSQL. Managed service replacements, telemetry export and Entra sign-in remain open.
