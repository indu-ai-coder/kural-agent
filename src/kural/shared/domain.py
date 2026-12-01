"""Deterministic domain rules shared by ops-mock and the relay guard (contracts/data-models.md §4).

Kept in one place so the mock backend and the ConfirmationGuard can never disagree about which
remote fix fits which service or which Wi-Fi channels are allowed.
"""

from __future__ import annotations

from kural.shared.models import DiagScope, RemoteActionName, RemoteParams, ServiceType

ACTION_SERVICE_TYPE: dict[RemoteActionName, ServiceType] = {
    "reboot_ont": "ftth",
    "change_wifi_channel": "ftth",
    "set_wifi_band": "ftth",
    "reprovision_ont": "ftth",
    "resync_dth_entitlement": "dth",
}
ACTION_SCOPE: dict[RemoteActionName, DiagScope] = {  # post-check scope after a fix
    "reboot_ont": "line",
    "reprovision_ont": "line",
    "change_wifi_channel": "wifi",
    "set_wifi_band": "wifi",
    "resync_dth_entitlement": "dth",
}
WIFI_CHANNELS: dict[str, tuple[int, ...]] = {
    "2.4": (1, 6, 11),
    "5": (36, 40, 44, 48, 149, 153, 157, 161),
}


def remote_action_error(
    service_type: ServiceType, action: RemoteActionName, params: RemoteParams
) -> str | None:
    """Why a remote fix is invalid for this service, or None if it is allowed."""
    needed = ACTION_SERVICE_TYPE[action]
    if needed != service_type:
        return f"{action} needs a {needed} service, not {service_type}"
    if action == "change_wifi_channel":
        if params.band is None or params.channel is None:
            return "change_wifi_channel needs band and channel"
        if params.channel not in WIFI_CHANNELS[params.band]:
            allowed = ", ".join(map(str, WIFI_CHANNELS[params.band]))
            return f"channel {params.channel} is not allowed on {params.band} GHz ({allowed})"
    if action == "set_wifi_band" and params.band is None:
        return "set_wifi_band needs band"
    return None
