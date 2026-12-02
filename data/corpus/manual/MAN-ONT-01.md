---
doc_id: MAN-ONT-01
source_type: manual
title: "MAN-ONT-01 GPON Dual-Band ONT Reference Manual"
lang: en
service_tags: [ftth]
cabinet_ids: []
uri: "kb://manual/MAN-ONT-01"
scenario_ids: [S08]
reviewed_by: ""
---
**Device Overview**
The GPON dual-band ONT provides high-speed broadband and Wi-Fi connectivity for residential subscribers. It features multiple status LEDs on the front panel to assist with quick diagnostics. Proper interpretation of these indicators is essential for effective troubleshooting and device maintenance.

**LED Indicators and Meanings**
- **Power LED:** Solid green indicates the unit is receiving power. If off, verify the connection to the power adapter.
- **PON LED:** Solid green indicates a successful optical link and registration with the network. Flashing green indicates the device is attempting to register.
- **LOS LED:** This indicator remains off during normal operation. A red light indicates a loss of optical signal.
- **Internet LED:** Solid green shows that an active data connection is established. Flashing green indicates data transmission.

**Basic Troubleshooting Procedures**
When a subscriber reports connectivity issues, always check the LED status first before dispatching a field technician or replacing the GPON dual-band ONT hardware.

*Data Session Issues:*
In some instances, the optical link remains stable but the data session becomes unresponsive. PON LED green with internet LED off means the ONT session is hung; a remote reboot is the first step to restore service. This action forces the device to re-authenticate and establish a fresh connection with the network.

*Optical Faults:*
If the subscriber reports a complete loss of service, ask them to check the LOS indicator. Do not attempt a software reset for physical line issues. A reboot does not clear a red LOS LED; that is a fibre fault. In such cases, dispatch a field technician to inspect the drop cable, patch cords, and the distribution network for physical damage or severe bends.

*Hardware Handling:*
Ensure the device is placed in a well-ventilated area. Avoid stacking other electronic equipment on top of the unit to prevent overheating.
