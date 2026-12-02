---
doc_id: SOP-FTTH-02
source_type: sop
title: "SOP-FTTH-02 Shifting FTTH Connection within the Same Building"
lang: en
service_tags: [ftth]
cabinet_ids: []
uri: "kb://sop/SOP-FTTH-02"
scenario_ids: []
reviewed_by: ""
---
### 1. Safety
* Ensure ladder stability and practice strict work at height protocols when operating in building telecom shafts.
* Always disconnect electrical power before handling or relocating active devices.
* Laser safety is critical: do not look directly into a fibre end under any circumstances.
* Observe standard wind limits for dish work and exterior cabling; suspend outdoor operations during high winds.

### 2. Symptoms
* The subscriber has requested a shift of their existing FTTH service to a newly occupied flat within the same residential block.
* The connection is offline because the customer has already moved the equipment to a unit lacking an active optical drop.

### 3. Checks
* Verify the distance from the floor distribution box to the new flat's utility entrance.
* Measure the optical power at the distribution port; ensure it reads between -14 dBm and -22 dBm to guarantee stable service.
* Examine the existing drop fibre for tension, micro-bends, or physical damage before deciding to re-use it.

### 4. Corrective actions
* **Re-use:** Re-route the existing drop cable if it easily reaches the new flat without exceeding bend radius limits. Re-use the customer's current GPON dual-band ONT and existing patch cord to minimize material waste.
* **Re-terminate:** If the existing cable falls short, install a new drop fibre. Terminate the ends at the new wall box using a fresh SC/APC fast connector. Never stretch a short cable to make it fit.
* **NOC Update:** Contact the noc team to update the flat number in the customer database. If a different distribution port was utilized for the new flat, the noc team must update the port binding. Note that remote fixes do not apply to physical relocation tasks.
* **Escalations:** If the floor box is completely full, raise an SR to the fibre team to add capacity. If the customer's equipment was crushed or damaged during their move, raise an SR to the cpe team for an authorized replacement.

### 5. Parts
* DROP-FIBRE-50M (Drop fibre 50 m)
* FAST-CONN-SCAPC (SC/APC fast connector)
* PATCH-SCAPC-3M (SC/APC patch cord 3 m)
* ONT-GPON (GPON dual-band ONT)
* PSU-12V (Power adapter 12 V)
