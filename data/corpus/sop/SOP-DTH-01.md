---
doc_id: SOP-DTH-01
source_type: sop
title: "SOP-DTH-01 New DTH Installation: Mounting, Routing, and Earthing"
lang: en
service_tags: [dth]
cabinet_ids: []
uri: "kb://sop/SOP-DTH-01"
scenario_ids: []
reviewed_by: ""
---
**1 Safety**
* Work at height: Always inspect ladders for structural damage before use. Maintain three points of contact when climbing, and ensure the ladder base is fully secured on stable, level ground.
* Power: Always use a residual-current device (RCD) when operating power drills to install wall brackets. Verify there are no concealed electrical wires or water pipes in the wall before drilling.
* Laser safety: When working in a hybrid deployment environment, never look directly into an active fibre port or exposed optical connector.
* Wind limits for dish work: Suspend all outdoor dish mounting and alignment tasks if continuous wind speeds exceed 30 km/h.

**2 Symptoms**
* A poorly chosen dish mounting point leads to frequent pixelation and signal loss during overcast conditions or rain.
* Improper RG6 cable routing causes physical cable degradation, water ingress at the connectors, and severe signal attenuation.
* Missing or inadequate earthing can cause static electricity buildup, resulting in mild electric shocks to the customer or permanent power faults in the set-top box.

**3 Checks**
* Line of Sight: Verify the selected mounting point has a completely unobstructed view of the southern sky, free from trees and new construction.
* Wall Bracket Fixing: Ensure the bracket is anchored to solid masonry or concrete. Do not install on loose plaster, cladding, or weak brickwork.
* Cable Routing: Route the coaxial cable with a proper drip loop before it enters the customer's premises. Secure the cable with wall clips every 50 cm and avoid sharp 90-degree bends.
* Earthing: Verify the dish mount is bonded to the building's primary earth terminal using a standard grounding wire.
* Signal Quality: Confirm the signal quality reading on the field meter is at least 60% before tightening the azimuth and elevation bolts.

**4 Corrective actions**
* If the primary mounting location lacks a clear line of sight, survey the roof or higher elevations for a viable alternative.
* If the wall is too brittle to hold the bracket securely, use heavy-duty anchor bolts or relocate the mount.
* If structural or access issues prevent a safe installation, raise an SR to the dth team for a specialized site survey.
* If any existing FTTH drop cables are accidentally damaged during your routing work, immediately notify the fibre team.
* Remote fixes do not apply to physical mounting, but always contact the noc to send the initial activation hit once the STB is powered on.

**5 Parts**
* DISH-60 (60 cm dish)
* LNB-UNIV (Universal LNB)
* RG6-CABLE (RG6 coaxial cable (per m))
* F-CONNECTOR (F-connector)
* STB-HD (HD set-top box)
