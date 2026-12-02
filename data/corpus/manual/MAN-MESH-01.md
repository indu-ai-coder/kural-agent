---
doc_id: MAN-MESH-01
source_type: manual
title: "MAN-MESH-01 Dual-Band Mesh Node Reference Guide"
lang: en
service_tags: [ftth, wifi]
cabinet_ids: []
uri: "kb://manual/MAN-MESH-01"
scenario_ids: [S07]
reviewed_by: ""
---
This section covers the basic setup, LED indicators, and troubleshooting steps for the Dual-band mesh node used to extend Wi-Fi coverage from the primary GPON dual-band ONT.

### 1. Device Overview
The Dual-band mesh node extends the 2.4 GHz and 5 GHz wireless networks to eliminate dead zones. It connects wirelessly to the main GPON dual-band ONT to form a single continuous wireless network for seamless roaming.

### 2. LED Indicators
The front panel features a single multi-color LED that indicates the current operational status of the node:

*   **Solid Green:** The node is powered on, successfully connected to the GPON dual-band ONT, and the backhaul signal strength is excellent.
*   **Solid Amber:** Amber LED means weak backhaul to the main unit; place the node within two walls of the ONT to ensure stable speeds and prevent unexpected dropouts.
*   **Flashing Red:** The node has lost its wireless connection to the main unit.
*   **Pulsing Blue:** The device is currently in WPS pairing mode.

### 3. Placement Guidelines
Proper placement is critical for optimal performance and network stability.
*   Do not place the node in enclosed metal cabinets or directly behind large household appliances.
*   Keep the node elevated, ideally on a desk, table, or open shelf.
*   If the LED indicator turns amber during the initial setup, physically move the node closer to the main unit until the LED changes to solid green. 

### 4. Basic Troubleshooting
*   **No Power:** Verify that the 12 V power adapter is securely plugged into both the wall outlet and the power port on the back of the node.
*   **Cannot Connect:** If the LED is flashing red, restart both the GPON dual-band ONT and the mesh node. Wait for three minutes to allow the wireless backhaul link to re-establish.
*   **Factory Reset:** If the node becomes completely unresponsive, use a paperclip to press and hold the reset button on the back panel for 10 seconds. The LED will blink rapidly before rebooting to factory default settings.
