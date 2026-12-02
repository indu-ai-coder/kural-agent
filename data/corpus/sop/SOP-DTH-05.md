---
doc_id: SOP-DTH-05
source_type: sop
title: "SOP-DTH-05 Set-Top Box Software Update Procedure"
lang: en
service_tags: [dth]
cabinet_ids: []
uri: "kb://sop/SOP-DTH-05"
scenario_ids: []
reviewed_by: ""
---
**1 Safety**
* Ladder/work at height: Always secure the base and maintain three points of contact when inspecting outdoor cables prior to an update.
* Power: Ensure the customer's electrical outlet is grounded before initiating a firmware flash.
* Laser safety: If working near a hybrid setup, never look into a fibre end.
* Wind limits for dish work: Do not attempt outdoor checks during heavy rain or excessive winds.

**2 Symptoms**
* The customer experiences sluggish menu navigation or the electronic program guide fails to populate.
* The device remains stuck on the initial boot logo for an extended period.
* Newly advertised interactive features are missing from the user interface.
* The system prompts for a manual over-the-air (OTA) download due to missed background updates.

**3 Checks**
* Navigate to the System Information menu using the remote and note the current software build.
* Verify that the coaxial feed is tightly secured to the input port on the rear panel.
* Confirm that the satellite feed is stable and free of fluctuations, as the update requires a continuous data stream.
* Ensure the power adapter is firmly seated in the wall socket to prevent accidental power loss.

**4 Corrective actions**
* To trigger the software update manually, disconnect the power adapter. Press and hold the "Standby" and "Channel Up" buttons on the front panel simultaneously, then reconnect power.
* Release the buttons once the blue OTA download screen appears.
* The download and installation process typically takes 10 to 15 minutes to complete.
* CRITICAL: Do not disconnect power or unscrew the coaxial cable during the update. Interrupting the process will corrupt the flash memory and brick the device.
* Do not press any buttons on the remote control while the progress bar is active.
* If the update fails repeatedly or the device becomes unresponsive, raise an SR to the cpe team for a hardware replacement.

**5 Parts**
* STB-HD
* STB-4K
* PSU-12V
* STB-REMOTE
