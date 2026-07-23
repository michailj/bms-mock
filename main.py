import time
import typer
import can
import pandas as pd
from pathlib import Path
from typing import Annotated,Optional


app = typer.Typer(help = "BMS Mock - CAN traffic simulator for battery packs")

def pack_voltage_to_bytes(voltage_v: float) -> list[int]:
    """
    Converts voltage in Volts (e.g. 3.751) to a 2-byte value (millivolts).
    """
    millivolts = int(voltage_v * 1000)

    # Prevent 2-byte overflow (max 65.5V per cell)
    if millivolts < 0 or millivolts > 65535:
        return [0x00, 0x00]
    
    byte_high = (millivolts >> 8) & 0xFF
    byte_low = millivolts & 0xFF
    
    return [byte_high, byte_low]


def pack_current_to_bytes(current_a: float) -> list[int]:
    """
    Converts current in Amperes to a 2-byte value.
    According to Daly BMS protocol: Value = (Current_A * 10) + 30000
    (30000 represents absolute zero).
    """
    daly_current = int((current_a * 10) + 30000)
    
    # Prevent overflow
    if daly_current < 0:
        daly_current = 0
    elif daly_current > 65535:
        daly_current = 65535
        
    byte_high = (daly_current >> 8) & 0xFF
    byte_low = daly_current & 0xFF
    
    return [byte_high, byte_low]


def _run_replay_mode(bus: can.BusABC, df: pd.DataFrame):
    """Runs the simulator in replay mode, sending data from a DataFrame."""
    TEST_FRAME_ID = 0x18900140
    
    # TODO: Add validation for DataFrame structure
    cycle_data = df['cycle_data']
    first_cycle = cycle_data[0]
    
    voltages = first_cycle['voltage_in_V']
    currents = first_cycle['current_in_A']
    times = first_cycle['time_in_s']
    
    prev_time = None

    typer.secho(f"Replay mode, prepared cycle 1. Frames to send: {len(voltages)}")
    for t, v, c in zip(times, voltages, currents):
        current_time = float(t)
        volts = float(v)
        amps = float(c)

        if prev_time is not None:
            sleep_duration = current_time - prev_time
            if sleep_duration > 0:
                time.sleep(sleep_duration)
        prev_time = current_time

        voltage_bytes = pack_voltage_to_bytes(volts)
        current_bytes = pack_current_to_bytes(amps)
        msg = can.Message(
            arbitration_id=TEST_FRAME_ID, 
            data=[
                voltage_bytes[0], voltage_bytes[1], 
                current_bytes[0], current_bytes[1], 
                0x00, 0x00, 0x00, 0x00
            ],
            is_extended_id=True
        )
        bus.send(msg)
        typer.echo(f"Sent: {msg} | Physical values: {volts:.3f}V, {amps:.2f}A")

def _run_generator_mode(bus: can.BusABC, interval: float):
    """Runs the simulator in generator mode, sending artificial frames."""
    TEST_FRAME_ID = 0x18900140
    
    typer.secho("Generator mode, create artificial frame")
    counter = 0
    while True:
        # TODO: Implement the actual protocol here, e.g., Daly BMS
        # For now, send a test frame with a dummy ID and data (Extended ID)
        msg = can.Message(
            arbitration_id=TEST_FRAME_ID,
            data=[0x01, 0x02, 0x03, 0x04, 0x00, 0x00, 0x00, counter],
            is_extended_id=True
        )
        bus.send(msg)
        typer.echo(f"Sent: {msg}")

        counter = (counter + 1) % 256
        time.sleep(interval)


@app.command()
def start(
    bms: Annotated[str, typer.Option(help="Simulated BMS type (e.g. daly, jbd)")] = "daly",
    port: Annotated[str, typer.Option(help="CAN interface (default: vcan0)")] = "vcan0",
    interface: Annotated[str, typer.Option(help="CAN interface (e.g., socketcan, virtual, udp_multicast)")] = "socketcan",
    interval: Annotated[float, typer.Option(help="Time interval between frames in seconds")] = 1.0,
    dataset: Annotated[Optional[Path], typer.Option(help="Path to .pkl or .csv file for Replay Mode")] = None,
):
    """
    Starts a loop sending CAN frames that simulate BMS operations.
    """
    typer.echo(f"Starting BMS simulator: {bms.upper()} on port {port} with interval {interval}s")

    # --- Data Loading ---
    df = None
    if dataset:
        if not dataset.exists():
            typer.secho(f"Dataset not found: {dataset}", err=True)
            raise typer.Exit(code=1)
        if dataset.suffix not in [".pkl", ".csv"]:
            typer.secho(f"Unsupported dataset format: {dataset.suffix}", err=True)
            raise typer.Exit(code=1)
        try:
            if dataset.suffix == ".pkl":
                df = pd.read_pickle(dataset)
            else:
                df = pd.read_csv(dataset)
        except Exception as e:
            typer.secho(f"Failed to parse dataset: {e}")
            raise typer.Exit(1)

    # --- Bus Initialization ---
    try:
        bus = can.interface.Bus(channel=port, interface=interface)
    except OSError as e:
        typer.secho(f"Connection error on interface {port}: {e}", fg=typer.colors.RED)
        typer.echo(f"Ensure the interface is properly configured for interface '{interface}'.")
        if interface == "socketcan":
            typer.echo("Tip: On Linux, ensure the interface is up: sudo ip link add dev vcan0 type vcan && sudo ip link set up vcan0", err=True)
        raise typer.Exit(code=1)

    typer.echo("Press Ctrl+C to stop.\n")

    # --- Main Loop ---
    try:
        if df is not None:
            _run_replay_mode(bus, df)
        else:
            _run_generator_mode(bus, interval)
    except KeyboardInterrupt:
        typer.secho("\nSimulator stopped.")
    finally:
        bus.shutdown()
        typer.echo("Bus shut down.")

if __name__ == "__main__":
    app()
