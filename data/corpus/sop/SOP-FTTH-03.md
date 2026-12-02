---
doc_id: SOP-FTTH-03
source_type: sop
title: "SOP-FTTH-03 Low Optical Power and Connector Maintenance"
lang: en
service_tags: [ftth]
cabinet_ids: []
uri: "kb://sop/SOP-FTTH-03"
scenario_ids: [S04]
reviewed_by: ""
---
**1 Safety**
Ensure stable footing and maintain three points of contact when utilizing ladders for aerial drop cable inspections or wall-box installations. Always verify that the work area is free from exposed electrical wiring to prevent power and shock hazards. Laser safety is a strict requirement for all broadband technicians: Never look into a fibre end; use a one-click cleaner on every connector before re-testing. If performing hybrid duties, remember that strict wind limits apply for dish work, and such tasks must be paused during severe weather conditions.

**2 Symptoms**
Customers experiencing optical power degradation typically report intermittent connection drops, slow browsing speeds, or unstable voice services. The ONT may fail to maintain a stable session, leading to frequent renegotiations with the upstream equipment. These symptoms often mimic Wi-Fi interference but are fundamentally caused by physical layer impairments, such as dirty SC/APC connectors on the ONT patch cord or micro-bends in the internal fibre routing.

**3 Checks**
Begin by visually inspecting the physical routing of the indoor fibre for any sharp bends or localized damage. Next, connect a calibrated optical power meter to the drop cable termination point to measure the incoming signal strength. Evaluate the reading against standard operational thresholds to determine the exact fault category. Between -27 and -30 dBm is a low-power fault: clean the ONT and wall-box connectors first, then replace the patch cord. Document all initial and post-cleaning readings in the field application.

**4 Corrective actions**
If the physical cleaning and patch cord replacement successfully restore the optical power, monitor the connection stability for five minutes. If the issue persists, attempt a remote port reset via the technician application. When the fault cannot be cleared at the customer premises and points to an upstream splitter issue, raise an SR to the fibre team for cabinet-level investigation. For hardware failures on the ONT itself, direct the SR to the cpe team. If the customer also reports television issues unrelated to the broadband fault, a separate SR must be logged for the dth team or noc depending on the specific symptom.

**5 Parts**
* PATCH-SCAPC-3M (SC/APC patch cord 3 m)
* PATCH-SCAPC-10M (SC/APC patch cord 10 m)
* FAST-CONN-SCAPC (SC/APC fast connector)
* ONT-GPON (GPON dual-band ONT)
