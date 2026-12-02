---
doc_id: SOP-FTTH-01
source_type: sop
title: "SOP-FTTH-01 New FTTH Installation: Drop Cable, ONT Mounting, and Handover"
lang: en
service_tags: [ftth]
cabinet_ids: []
uri: "kb://sop/SOP-FTTH-01"
scenario_ids: []
reviewed_by: ""
---
## 1 Safety
Always secure the ladder properly when working on the pole to route the drop cable. Maintain strict laser safety protocols; avoid looking directly into any active fiber port or cut fiber end to prevent eye injury. Ensure all electrical power sources are safely grounded before mounting the ONT. When outdoor work is required, strictly observe wind limits and suspend pole activities during severe weather conditions to ensure technician safety.

## 2 Symptoms
During a new FTTH installation, common issues that prevent successful commissioning include physical routing blockages, the ONT failing to power on, optical signal absence upon first connection, or inadequate Wi-Fi coverage in the customer's preferred rooms.

## 3 Checks
- Inspect the drop cable pathway from the pole to the customer premises for sharp bends, tension, or pinch points. 
- Measure the optical power at the customer end before terminating the connection. The optical power must be strictly better than the -27 dBm threshold to ensure stable service.
- Verify the ONT wall mount location is central, elevated, and free from major physical obstructions.
- Perform a Wi-Fi environment scan; ensure there are fewer than 10 networks on the chosen channel to prevent severe wireless interference.

## 4 Corrective actions
If the drop cable is damaged during routing, replace the entire run from the pole. Do not splice the drop cable mid-span. If optical power is below acceptable levels, re-terminate the SC/APC fast connector. If the issue persists at the distribution point, raise an SR to the fibre team for cabinet inspection. Mount the ONT securely using wall anchors. Connect the power adapter and verify the boot sequence. If the ONT fails to authenticate on the network during the first power-on, contact the noc team to verify MAC binding and request a remote reboot. Complete the handover checklist: demonstrate the Wi-Fi connection to the customer, verify speed test results, and confirm the LED status is normal before leaving the site.

## 5 Parts
- DROP-FIBRE-50M
- FAST-CONN-SCAPC
- ONT-GPON
- PSU-12V
- PATCH-SCAPC-3M
