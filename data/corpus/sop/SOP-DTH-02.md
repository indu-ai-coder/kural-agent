---
doc_id: SOP-DTH-02
source_type: sop
title: "SOP-DTH-02 DTH Antenna Alignment and Connector Maintenance"
lang: en
service_tags: [dth]
cabinet_ids: []
uri: "kb://sop/SOP-DTH-02"
scenario_ids: [S03, S09]
reviewed_by: ""
---
### 1 Safety
Before beginning any outdoor maintenance, personnel must assess environmental hazards to ensure compliance with field safety guidelines. Work at height: secure the ladder and never align a dish in wind above 40 km/h. Always wear appropriate fall protection gear when working on rooftops or elevated platforms. Power safety is critical; ensure the customer's indoor receiver is disconnected from the mains to prevent low-voltage shocks while handling the coaxial feed. For technicians handling both FTTH and DTH installations, strict laser safety applies: never look into a fibre end when inspecting hybrid enclosures.

### 2 Symptoms
Subscribers typically report intermittent freezing, audio drops, or a complete lack of broadcast reception. These issues frequently manifest after severe weather events, such as heavy rainstorms or high wind conditions that impact the structural integrity of the outdoor unit.

### 3 Checks
Perform a thorough visual inspection of the outdoor antenna system. Verify that the dish bracket remains firmly anchored to the wall or mounting pole. Examine the low noise block downconverter (LNB) for signs of physical damage or cracked plastic casings. Thoroughly inspect all termination points for moisture ingress. Use a field meter to evaluate the current reception metrics before making any adjustments.

### 4 Corrective actions
Remote fixes do not apply to physical outdoor plant degradation. If the antenna has shifted, loosen the mounting bolts, re-peak the azimuth and elevation, and tighten the hardware securely. Replace corroded F-connectors and weather-seal them; target signal quality above 40%. Ensure the weather-sealing tape covers the entire fitting to prevent future water damage. If the mounting bracket is structurally compromised and cannot be fixed with standard van stock, raise an SR to the dth team. If simultaneous fibre damage is found at a hybrid site, raise an SR to the fibre team and notify the noc. Should the indoor unit fail to power on after the cable run is verified, escalate to the cpe team.

### 5 Parts
The following authorized items from the van stock list may be utilized for these repairs:
- F-CONNECTOR
- LNB-UNIV
- DISH-60
- RG6-CABLE
