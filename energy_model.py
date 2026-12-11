
BATTERY_CAPACITY = 2000       # Wh
MAX_CHARGE_POWER = 500        # W
MAX_DISCHARGE_POWER = 500     # W

CHARGE_EFFICIENCY = 0.95
DISCHARGE_EFFICIENCY = 0.95


def simulate_energy(solar_power, house_load, soc, temperature):

    dt = 1 / 60

    # Current battery energy
    battery_energy = (soc / 100) * BATTERY_CAPACITY

    # Direct solar supply
    solar_to_house = min(solar_power, house_load)

    # Solar surplus and house deficit
    solar_surplus = max(0, solar_power - house_load)
    power_deficit = max(0, house_load - solar_power)

    charging_power = 0
    discharging_power = 0

    # IMPORTANT:
    # Initially, all remaining demand is unmet.
    # Battery discharge will reduce this value.
    unmet_load = power_deficit

    # Charging
    if solar_surplus > 0 and battery_energy < BATTERY_CAPACITY:

        available_capacity = BATTERY_CAPACITY - battery_energy

        max_power_by_capacity = (
            available_capacity / (dt * CHARGE_EFFICIENCY)
        )

        charging_power = min(
            solar_surplus,
            MAX_CHARGE_POWER,
            max_power_by_capacity
        )

        energy_added = (
            charging_power * dt * CHARGE_EFFICIENCY
        )

        battery_energy += energy_added

    # Discharging
    elif power_deficit > 0 and battery_energy > 0:

        max_power_by_battery = (
            battery_energy * DISCHARGE_EFFICIENCY / dt
        )

        discharging_power = min(
            power_deficit,
            MAX_DISCHARGE_POWER,
            max_power_by_battery
        )

        energy_used = (
            discharging_power * dt / DISCHARGE_EFFICIENCY
        )

        battery_energy -= energy_used

        # Remaining demand after battery contribution
        unmet_load = max(
            0,
            power_deficit - discharging_power
        )

    # Keep battery energy within its limits
    battery_energy = max(
        0,
        min(BATTERY_CAPACITY, battery_energy)
    )

    # Calculate new SOC
    new_soc = (battery_energy / BATTERY_CAPACITY) * 100

    # Remaining unused solar power
    excess_solar = max(0, solar_surplus - charging_power)

    return {
        "solar_power": solar_power,
        "house_load": house_load,
        "solar_to_house": solar_to_house,
        "charging_power": charging_power,
        "discharging_power": discharging_power,
        "unmet_load": unmet_load,
        "excess_solar": excess_solar,
        "battery_soc": new_soc,
        "temperature": temperature
    }
