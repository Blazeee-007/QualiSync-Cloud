# Import an inspection from a real source

Start with one approved, de-identified inspection exported by a measurement machine, quality management system, or manufacturing system. A CMM report or quality-lab CSV is sufficient. If you are looking for your own test data, take and record an actual measurement using a caliper and an approved tolerance. Keep the source export so you can compare the original measurement with the delivered record.

Pause the factory generator in **Simulation Lab** if you want the imported record to stand out. Confirm that the ERP is healthy and that **Integrations** shows intake as enabled. The local destination is the bundled ERP simulator. Its records stay in the local database.

## Map the source fields

| Source evidence | QualiSync field |
| --- | --- |
| Stable source inspection identifier | `inspection_id`, a UUID |
| Stable transfer identifier for this inspection | `correlation_id`, a different UUID |
| Approved mapping from source plant and device | `factory`, `machine` |
| Lot number and part identifier | `batch_id`, `product_id` |
| Original measurement time including timezone | `measured_at` |
| Approved specification target and limits | `nominal`, `lower`, `upper`, `unit` |
| Observed result and temperature | `actual`, `temperature` |
| Operational equipment state and pseudonymous operator reference | `equipment_status`, `operator_reference` |

The current lab accepts plant aliases `Alpha`, `Beta`, `Gamma` and matching machine aliases such as `Alpha-CMM`. Record the alias mapping alongside your export. Use `mm` or `µm` consistently across all four dimension values and use `online` for the current equipment status schema. Reuse both UUIDs if you resend the same record. If the source IDs are not UUIDs, keep a durable source-ID-to-UUID mapping. QualiSync calculates PASS or FAIL from the observed value and the two limits.

## Import and verify

Put the mapped record in a JSON file, or use a UTF-8 CSV file with the schema field names as headers and exactly one row. Run this from the project folder. The script reads the local factory key without printing it.

```powershell
.\scripts\Import-Inspection.ps1 -Path .\inspection.json
```

The returned correlation ID means the gateway accepted the work. Open **Transaction Explorer**, use the correlation ID, and check the delivery timeline for **Verified**. Then run **Data Reconciliation** to compare stored source and destination records. Use the original export to confirm the identifiers, measured value, unit and limits still match.

If you get HTTP 401, check that the running API uses the current local factory key. HTTP 409 means the identifier already belongs to a different payload or correlation record. HTTP 422 means the format or schema failed validation. Check **Message Queues → Quarantined imports** for the rejection metadata. An HTTP 503 with “Inspection integration is paused” means an authorized integration operator needs to resume intake.

To connect a real destination, first identify an authorized test environment and its receipt or read-back API. A production adapter must authenticate with scoped credentials, preserve source IDs, make repeated submissions safe, and verify what the destination actually stored. The current lab does not ship a live ERP destination adapter.
