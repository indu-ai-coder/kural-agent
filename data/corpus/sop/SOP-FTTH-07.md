---
doc_id: SOP-FTTH-07
source_type: sop
title: "SOP-FTTH-07 FTTH Optical Signal and LOS Troubleshooting"
lang: en
service_tags: [ftth]
cabinet_ids: []
uri: "kb://sop/SOP-FTTH-07"
scenario_ids: [S01]
reviewed_by: ""
---
1 Safety
When performing field-service tasks on Thendral Connect broadband infrastructure, safety is the primary concern. Ladder and height safety first; never look into a fibre end or connector. Ensure your ladder is properly secured before ascending to inspect drop cables or wall boxes. Always verify that power adapters are disconnected before handling bare wires. Although this procedure focuses on FTTH, if you are also handling DTH equipment, ensure you observe standard wind limits for dish work to prevent accidents.

2 Symptoms
Customers typically report a complete loss of internet connectivity. Upon inspecting the GPON dual-band ONT, pay attention to the indicator lights. Red LOS LED means no optical signal at the ONT; measure power at the drop to determine the severity of the degradation. The PON LED will usually be off or flashing, confirming that the device cannot establish a connection with the network.

3 Checks
Disconnect the patch cord from the ONT and connect your optical power meter. You must evaluate the incoming light levels accurately to diagnose the issue. Normal operation requires optical power to be well above the warning thresholds. Below -27 dBm is a low-power fault; below -30 dBm treat as LOS and check the cabinet splitter before re-terminating. Always inspect the visible run of the drop wire for physical bends, kinks, or tension before assuming the connector is faulty.

4 Corrective actions
If the reading indicates low power or complete LOS, do not immediately replace the drop cable. Verify the power level at the street cabinet. For instance, if working in Velachery, inspect the assigned cabinet (e.g., CAB-C14) to see if multiple services are affected by a faulty 1x8 PLC splitter. If the splitter is defective, replace it or raise an SR to the fibre team for extensive splicing work. For individual customer faults, re-terminate the SC/APC fast connector only after confirming the cabinet output is within normal ranges. If the ONT is damaged, replace it and inform the NOC team to provision the new serial number.

5 Parts
The following items from the van stock list may be required for resolving FTTH LOS faults:
- ONT-GPON (GPON dual-band ONT)
- PATCH-SCAPC-3M (SC/APC patch cord 3 m)
- PATCH-SCAPC-10M (SC/APC patch cord 10 m)
- DROP-FIBRE-50M (Drop fibre 50 m)
- FAST-CONN-SCAPC (SC/APC fast connector)
- SPLITTER-1X8 (1x8 PLC splitter)
