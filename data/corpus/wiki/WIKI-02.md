---
doc_id: WIKI-02
source_type: wiki
title: "WIKI-02 Cabinet Outage Escalation and Field Guidelines"
lang: en
service_tags: [ftth]
cabinet_ids: []
uri: "kb://wiki/WIKI-02"
scenario_ids: [S06]
reviewed_by: ""
---
### Overview
When responding to field tickets, engineers may encounter situations where multiple connections drop simultaneously. Often, this is caused by external factors such as feeder fibre cuts near road works or major equipment faults. Proper identification and escalation are critical to restoring broadband services efficiently.

### Escalation
Handling mass outages requires a coordinated approach rather than individual troubleshooting.
* Escalation: more than 3 customers down on one cabinet = one P1 cabinet SR to the fibre team, and inform the NOC. This ensures the correct resources are mobilized immediately.
* Do not raise one SR per customer for a cabinet outage. Creating duplicate tickets clogs the system and delays the actual repair work on the main distribution infrastructure.

### Cabinet Notes
* **Initial Assessment**: Upon arriving at the area, perform a visual inspection of the surroundings. Look for signs of recent road digging or construction that might have severed the main feeder cable.
* **Coordination**: Before opening any distribution boxes, contact the Network Operations Centre to confirm the total number of offline optical network terminals on that specific node.
* **Safety First**: Secure the perimeter if there is physical damage to the street furniture. Ensure that all standard field protocols are followed when accessing the distribution points.

### Field Tips
* Always verify the scope of the outage. If you are dispatched for a single loss of signal, taking a few extra minutes to check the status of neighboring connections can save hours of troubleshooting.
* Keep your communication clear and concise when you inform the NOC. Provide exact locations of suspected road works or physical damage.
* Remember that the fibre team handles major infrastructural repairs. Your primary role during a mass outage is accurate assessment and rapid escalation using the correct P1 procedure.
