---
doc_id: SOP-WIFI-03
source_type: sop
title: "SOP-WIFI-03 Wi-Fi Congestion and Channel Optimization"
lang: en
service_tags: [ftth, wifi]
cabinet_ids: []
uri: "kb://sop/SOP-WIFI-03"
scenario_ids: [S02]
reviewed_by: ""
---
### 1 Safety
Always follow standard ladder and work at height protocols when installing equipment in elevated locations. Disconnect power supplies before replacing any hardware to prevent electrical shocks. Adhere to strict laser safety guidelines: avoid direct eye contact with active optical ports when handling the drop cable. Ensure wind limits for dish work are respected if you are assisting the DTH team outdoors.

### 2 Symptoms
Customers frequently report slow browsing speeds, video buffering, and intermittent wireless disconnects, especially during evening peak hours. These symptoms typically occur even when the incoming optical signal is stable and broadband speeds measured via a direct ethernet connection are normal. This issue is highly prevalent in dense residential zones and multi-story apartment blocks where multiple overlapping wireless networks broadcast simultaneously.

### 3 Checks
Use a Wi-Fi analyzer application on your mobile device or laptop to scan the wireless environment near the router. Evaluate the 2.4 GHz spectrum specifically, noting the number of neighboring SSIDs broadcasting on the current operating channel. More than 10 networks on the same channel means congestion; move dual-band ONTs to 5 GHz to ensure a stable connection. Verify that the customer's primary devices (smartphones, smart TVs, laptops) support the 5 GHz band before proceeding.

### 4 Corrective actions
Access the router's configuration interface to adjust the wireless settings locally or via remote management. Disable automatic channel selection if it is repeatedly landing on crowded frequencies. For the 5 GHz band, manually assign a non-overlapping channel to maximize throughput. Preferred 5 GHz channels: 36, 40, 44, 48; avoid DFS channels in apartments because radar detection mechanisms can force the router to drop connections and switch channels unexpectedly. If the customer's legacy devices only support 2.4 GHz, manually select the least crowded channel among 1, 6, or 11. If the 5 GHz signal does not reach all rooms due to wall attenuation, propose a mesh network setup. Raise an SR to the CPE team if the router hardware is faulty and requires a swap.

### 5 Parts
- ONT-GPON (GPON dual-band ONT)
- MESH-NODE (Dual-band mesh node)
- PSU-12V (Power adapter 12 V)
