"""
controller.py - Hybrid Automaton for the Smart Solar System
States: CHARGING, DISCHARGING, IDLE, EMERGENCY
"""
from energy_model import simulate_energy

# Guards (thresholds)
SOC_LOW = 15         # % -> enter EMERGENCY
SOC_RECOVER = 20     # % -> leave EMERGENCY (hysteresis)
TEMP_HIGH = 50       # C -> enter EMERGENCY
TEMP_RECOVER = 45    # C -> leave EMERGENCY (hysteresis)
SOC_FULL = 99.9      # % -> battery considered full

STATES = ["CHARGING", "DISCHARGING", "IDLE", "EMERGENCY"]


def next_state(prev, solar, load, soc, temp):
    """Guards & transitions of the hybrid automaton."""
    if prev == "EMERGENCY":
        # Stay in EMERGENCY until the system has really recovered
        if temp > TEMP_RECOVER or (soc < SOC_RECOVER and solar <= load):
            return "EMERGENCY"
    elif temp > TEMP_HIGH or (soc < SOC_LOW and solar <= load):
        return "EMERGENCY"

    if solar > load:
        return "CHARGING" if soc < SOC_FULL else "IDLE"
    if solar < load:
        return "DISCHARGING"
    return "IDLE"


def reason(mode, solar, load, soc, temp):
    if mode == "CHARGING":
        return "Solar power is higher than load. Battery is charging."
    if mode == "DISCHARGING":
        return "Solar power is lower than load. Battery covers the deficit."
    if mode == "IDLE":
        return "Battery is full or power is balanced. No charging needed."
    if temp > TEMP_RECOVER:
        return "Battery temperature is too high. Battery isolated for protection."
    return "Battery charge is critically low. Discharging is blocked."


def controller_step(prev, solar, load, soc, temp):
    """Decide the state, then run one minute of the energy model."""
    mode = next_state(prev, solar, load, soc, temp)

    if mode == "EMERGENCY":
        # Protection: battery is disconnected (no charge / no discharge)
        r = {
            "solar_power": solar, "house_load": load,
            "solar_to_house": min(solar, load),
            "charging_power": 0, "discharging_power": 0,
            "unmet_load": max(0, load - solar),
            "excess_solar": max(0, solar - load),
            "battery_soc": soc, "temperature": temp,
        }
    else:
        r = dict(simulate_energy(solar, load, soc, temp))

    r["mode"] = mode
    r["reason"] = reason(mode, solar, load, soc, temp)
    return r