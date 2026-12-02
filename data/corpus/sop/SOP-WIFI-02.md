---
doc_id: SOP-WIFI-02
source_type: sop
title: "SOP-WIFI-02 Changing Wi-Fi Credentials and WPA Compatibility"
lang: en
service_tags: [ftth, wifi]
cabinet_ids: []
uri: "kb://sop/SOP-WIFI-02"
scenario_ids: []
reviewed_by: ""
---
1 Safety
When accessing the customer premises to reconfigure the Wi-Fi, ensure general electrical safety. Always handle the power supply with dry hands and verify that the power outlet is in good condition. Keep your workspace clear of tripping hazards, especially when routing cables or inspecting the router's physical placement.

2 Symptoms
Customers frequently request a Wi-Fi network name (SSID) and password change to personalize their home network or to secure it after sharing credentials with temporary guests. A secondary symptom often arises during this process: older smartphones, tablets, or legacy smart home devices fail to connect to the network. These devices may display an "Authentication Error," show "Saved" without connecting, or continuously loop through the IP acquisition phase without successfully joining the network, particularly after a new router installation.

3 Checks
First, confirm the default SSID and password printed on the back label of the unit. Next, verify the customer's device specifications regarding wireless security protocols. Determine if the failing devices are limited to WPA2 standards. Check the current security configuration in the router's wireless settings; many modern units default to WPA3 or a WPA2/WPA3 mixed mode, which can cause handshake failures with outdated client wireless drivers.

4 Corrective actions
Connect your field device to the router and access the administrative web interface. Navigate to the WLAN configuration page. Enter the new SSID and the new password as requested by the customer. If the customer reported compatibility issues with older phones, locate the security mode dropdown. Change the setting from WPA3 or mixed mode strictly to WPA2-PSK (AES). Save the configuration and wait for the wireless radio to restart. Have the customer test connectivity on all previously failing devices. 

Remote fixes apply for this issue: the noc team can perform these SSID and security protocol adjustments remotely if the customer contacts the helpdesk. If the web interface is completely unresponsive or the wireless radio fails to broadcast after saving, raise an SR to the cpe team for a hardware replacement.

5 Parts
If a hardware fault is confirmed, you may require:
* ONT-GPON (GPON dual-band ONT)
* PSU-12V (Power adapter 12 V)
