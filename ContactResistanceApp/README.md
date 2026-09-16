# Contact Resistance Analyzer v34

## What changed

- Corrected live-voltage units: all live readings are displayed in mV exactly once.
- Added a pre-test confirmation that makes the externally controlled current-source workflow explicit.
- Paused live FETCH? polling while a sweep uses READ?, preventing competing VISA requests.
- Added a clear diagnostic-only workflow for Forward-only and Reverse-only modes.
- Preserved the completed experiment ID for graph and manual PDF exports.
- Added automatic timestamped backups under xports/backups/ before Excel workbook updates.
- Refused to overwrite a results workbook that cannot be opened; the failure is surfaced to the operator.
- Surfaced Result/Graph worksheet save failures in the application log.
- Final Average Voltage is displayed with exactly four decimal places in the log, result dialog, Excel results, and PDF report.

## Run in development

`powershell
cd ContactResistanceApp
python -m pip install -r requirements.txt
python main.py
`

Start in Simulation Mode before using a real instrument. For a real test, verify the external current source, probe wiring, and current setting before confirming the test prompt.

## Important scope

The DMM6500 is used as a voltage meter only. This release does not control or reverse the external current source; the operator must perform that change safely.
