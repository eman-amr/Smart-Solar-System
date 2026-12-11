
import pandas as pd

from energy_model import (
    simulate_energy,
    BATTERY_CAPACITY,
    CHARGE_EFFICIENCY,
    DISCHARGE_EFFICIENCY
)


def run_simulation():

    # Initial system conditions
    soc = 50
    initial_soc = soc

    temperature = 30

    results = []

    # One minute = 1/60 hour
    dt = 1 / 60

    # Run simulation for 24 hours
    for minute in range(24 * 60):

        hour = minute / 60

        # Solar power generation
        if 6 <= hour <= 18:
            solar_power = 1000 * max(
                0, 1 - abs(hour - 12) / 6
            )
        else:
            solar_power = 0

        # House power consumption
        if 0 <= hour < 6:
            house_load = 250
        elif 6 <= hour < 18:
            house_load = 400
        else:
            house_load = 600

        # Simulate energy flow
        data = simulate_energy(
            solar_power,
            house_load,
            soc,
            temperature
        )

        # Update battery state
        soc = data["battery_soc"]

        # Determine system operating mode
        if temperature >= 60 or temperature <= 0:
            mode = "PROTECTION"

        elif data["unmet_load"] > 0:
            mode = "UNMET_LOAD"

        elif data["charging_power"] > 0:
            mode = "CHARGING"

        elif data["discharging_power"] > 0:
            mode = "DISCHARGING"

        elif solar_power > 0:
            mode = "SOLAR"

        else:
            mode = "IDLE"

        # Save results for this minute
        results.append({
            "Minute": minute,
            "Hour": round(hour, 2),
            "Solar Power": solar_power,
            "House Load": house_load,
            "Solar To House": data["solar_to_house"],
            "Charging Power": data["charging_power"],
            "Discharging Power": data["discharging_power"],
            "Unmet Load": data["unmet_load"],
            "Excess Solar": data["excess_solar"],
            "Battery SOC": soc,
            "Temperature": temperature,
            "Mode": mode
        })

    # Convert results to DataFrame
    df = pd.DataFrame(results)

    # Save simulation results
    df.to_csv("simulation_results.csv", index=False)

    # Calculate total energy in Wh
    solar_energy = df["Solar Power"].sum() * dt

    consumed_energy = df["House Load"].sum() * dt

    direct_solar_energy = (
        df["Solar To House"].sum() * dt
    )

    battery_charged = (
        df["Charging Power"].sum() * dt
    )

    battery_supplied = (
        df["Discharging Power"].sum() * dt
    )

    unmet_energy = (
        df["Unmet Load"].sum() * dt
    )

    excess_energy = (
        df["Excess Solar"].sum() * dt
    )

    # Print simulation report
    print("\n===== SMART SOLAR SYSTEM REPORT =====")

    print("Simulation steps:", len(df))

    print("\n--- Energy Summary ---")

    print("Total Solar Energy:",
          round(solar_energy, 2), "Wh")

    print("Total House Consumption:",
          round(consumed_energy, 2), "Wh")

    print("Direct Solar Energy:",
          round(direct_solar_energy, 2), "Wh")

    print("Battery Charging Energy:",
          round(battery_charged, 2), "Wh")

    print("Battery Supplied Energy:",
          round(battery_supplied, 2), "Wh")

    print("Unmet Energy:",
          round(unmet_energy, 2), "Wh")

    print("Excess Solar Energy:",
          round(excess_energy, 2), "Wh")

    # Battery summary
    print("\n--- Battery Summary ---")

    print("Initial Battery SOC:",
          initial_soc, "%")

    print("Final Battery SOC:",
          round(soc, 2), "%")

    # Operating modes
    print("\n--- Operating Modes ---")

    print(df["Mode"].value_counts())

    # House energy balance validation
    supplied_energy = (
        direct_solar_energy
        + battery_supplied
        + unmet_energy
    )

    energy_difference = (
        consumed_energy - supplied_energy
    )

    # Solar energy balance validation
    solar_balance = (
        direct_solar_energy
        + battery_charged
        + excess_energy
    )

    solar_difference = (
        solar_energy - solar_balance
    )

    # Battery energy balance validation
    initial_battery_energy = (
        initial_soc / 100
    ) * BATTERY_CAPACITY

    final_battery_energy = (
        soc / 100
    ) * BATTERY_CAPACITY

    stored_energy = (
        battery_charged * CHARGE_EFFICIENCY
    )

    removed_energy = (
        battery_supplied / DISCHARGE_EFFICIENCY
    )

    battery_difference = (
        initial_battery_energy
        + stored_energy
        - removed_energy
        - final_battery_energy
    )

    # Print validation results
    print("\n--- Energy Balance Validation ---")

    print("House Energy Difference:",
          round(energy_difference, 4), "Wh")

    print("Solar Energy Difference:",
          round(solar_difference, 4), "Wh")

    print("\n--- Battery Energy Validation ---")

    print("Initial Battery Energy:",
          round(initial_battery_energy, 2), "Wh")

    print("Energy Stored:",
          round(stored_energy, 2), "Wh")

    print("Energy Removed:",
          round(removed_energy, 2), "Wh")

    print("Final Battery Energy:",
          round(final_battery_energy, 2), "Wh")

    print("Battery Energy Difference:",
          round(battery_difference, 4), "Wh")

    # Save results message
    print("\nResults saved to simulation_results.csv")

    return df


if __name__ == "__main__":
    run_simulation()
