import time
import random
import math
from abc import ABC, abstractmethod
from typing import Annotated,Optional, Iterator

import typer
import can
import pandas as pd
from pathlib import Path


app = typer.Typer(help = "BMS Mock - CAN traffic simulator for battery packs")


class BMSProtocol(ABC):
    """
    Abstract base class for BMS protocols.
    """
    def __init__(self, num_cells: int):
        self.num_cells = num_cells

    @abstractmethod
    def generate_messages(self, total_voltage: float, current: float, cell_voltages: list[float]) -> Iterator[can.Message]:
        """
        Takes physical values and yields encoded CAN messages 
        ready to be sent over the bus.
        """


class DalyBMS(BMSProtocol):
    """
    Daly BMS protocol implementation.
    """
    MAIN_FRAME_ID = 0x18900140
    CELL_FRAME_ID = 0x18950140

    def _pack_voltage(self, voltage_v: float) -> list[int]:
        """
        Converts voltage in Volts to a 2-byte value (millivolts).
        """
        millivolts = int(voltage_v * 1000)

        # Prevent 2-byte overflow (max 65.5V per cell)
        if millivolts < 0 or millivolts > 65535:
            return [0x00, 0x00]
        
        return [(millivolts >> 8) & 0xFF, millivolts & 0xFF]

    def _pack_current(self, current_a: float) -> list[int]:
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
        
        return [(daly_current >> 8) & 0xFF, daly_current & 0xFF]

    def generate_messages(self, total_voltage, current, cell_voltages):

        v_bytes = self._pack_voltage(total_voltage)
        c_bytes = self._pack_current(current)
        
        yield can.Message(
            arbitration_id=self.MAIN_FRAME_ID, 
            data=[v_bytes[0], v_bytes[1], c_bytes[0], c_bytes[1], 0x00, 0x00, 0x00, 0x00],
            is_extended_id=True
        )

        num_frames = math.ceil(self.num_cells / 3)
    
        for chunk_idx in range(num_frames):
            seq_num = chunk_idx + 1
            data = [seq_num] # Byte 0: Sequence number
            
            for offset in range(3):
                cell_idx = chunk_idx * 3 + offset
                if cell_idx < len(cell_voltages):
                    cell_bytes = self._pack_voltage(cell_voltages[cell_idx])
                    data.extend(cell_bytes)
                else:
                    data.extend([0x00, 0x00]) # Padding for empty cell slots
                    
            data.append(0x00)
            
            yield can.Message(
                arbitration_id=self.CELL_FRAME_ID,
                data=data,
                is_extended_id=True
            )


BMS_REGISTRY = {
    "daly": DalyBMS,
}

def _generate_virtual_cells(base_volts: float, num_cells: int, apply_noise: bool, anomaly_cell: Optional[int]) -> list[float]:
    """Generates a list of cell voltages based on a base voltage, applying optional noise and anomalies."""
    cells = []
    for i in range(num_cells):
        cell_v = base_volts
        if apply_noise:
            cell_v += random.uniform(-0.005, 0.005)
        
        # Inject anomaly to a specific cell index (if valid)
        if anomaly_cell is not None and i == anomaly_cell and i < num_cells:
            cell_v -= 0.05 
            
        cells.append(cell_v)
    return cells


def _run_replay_mode(bus: can.BusABC, bms: BMSProtocol, df: pd.DataFrame, apply_noise: bool, anomaly_cell: Optional[int]):
    """Runs the simulator in replay mode, sending data from a DataFrame."""
    # TODO: Add validation for DataFrame structure
    cycle_data = df['cycle_data']
    first_cycle = cycle_data[0]
    
    voltages = first_cycle['voltage_in_V']
    currents = first_cycle['current_in_A']
    times = first_cycle['time_in_s']
    
    prev_time = None

    typer.secho(f"Replay mode, prepared cycle 1. Simulating {bms.num_cells}S pack.")
    if apply_noise or anomaly_cell is not None:
        typer.secho(f"Injecting into data: Noise={apply_noise}, AnomalyCell={anomaly_cell}")
    
    for t, v, c in zip(times, voltages, currents):
        current_time = float(t)
        base_volts = float(v)
        amps = float(c)

        if prev_time is not None:
            sleep_duration = current_time - prev_time
            if sleep_duration > 0:
                time.sleep(sleep_duration)
        prev_time = current_time

        cells = _generate_virtual_cells(base_volts, bms.num_cells, apply_noise, anomaly_cell)
        total_voltage = sum(cells)  

        frames_sent = 0
        for msg in bms.generate_messages(total_voltage, amps, cells):
            bus.send(msg)
            frames_sent += 1
        typer.echo(f"Sent {frames_sent} frames | V_Total: {total_voltage:.2f}V | I: {amps:.2f}A")


def _run_generator_mode(bus: can.BusABC, bms: BMSProtocol, interval: float, apply_noise: bool, anomaly_cell: Optional[int]):
    """Runs the simulator in generator mode, sending artificial frames."""
    typer.secho(f"Generator mode, creating artificial frames for {bms.num_cells}S pack.")
    if apply_noise or anomaly_cell is not None:
        typer.secho(f"Injecting into data: Noise={apply_noise}, AnomalyCell={anomaly_cell}")

    counter = 0
    while True:
        mock_current = 2.5
        base_volts = 4.12

        cells = _generate_virtual_cells(base_volts, bms.num_cells, apply_noise, anomaly_cell)
        mock_total_v = sum(cells)

        frames_sent = 0
        for msg in bms.generate_messages(mock_total_v, mock_current, cells):
            bus.send(msg)
            frames_sent += 1
            
        typer.echo(f"Sent {frames_sent} generated frames (Tick: {counter})")
        counter += 1
        time.sleep(interval)


@app.command()
def start(
    bms: Annotated[str, typer.Option(help="Simulated BMS type (e.g. daly, jbd)")] = "daly",
    cells: Annotated[int, typer.Option(help="Number of cells in series (e.g., 10 for 10S)")] = 10,
    port: Annotated[str, typer.Option(help="CAN interface (default: vcan0)")] = "vcan0",
    interface: Annotated[str, typer.Option(help="CAN interface (e.g., socketcan, virtual, udp_multicast)")] = "socketcan",
    interval: Annotated[float, typer.Option(help="Time interval between frames in seconds")] = 1.0,
    dataset: Annotated[Optional[Path], typer.Option(help="Path to .pkl or .csv file for Replay Mode")] = None,
    noise: Annotated[bool, typer.Option("--noise", help="Add realistic +/- 5mV noise to virtual cells")] = False,
    anomaly: Annotated[Optional[int], typer.Option("--anomaly", help="Index of cell to inject -50mV voltage drop (0-indexed)")] = None,
):
    """
    Starts a loop sending CAN frames that simulate BMS operations.
    """

    if bms.lower() not in BMS_REGISTRY:
        typer.secho(f"Unsupported BMS type: {bms}. Available: {list(BMS_REGISTRY.keys())}", err=True)
        raise typer.Exit(code=1)

    bms_protocol = BMS_REGISTRY[bms.lower()](num_cells=cells)
    typer.echo(f"Starting BMS simulator: {bms.upper()} ({cells}S) on port {port}...")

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
            _run_replay_mode(bus, bms_protocol, df, noise, anomaly)
        else:
            _run_generator_mode(bus, bms_protocol, interval, noise, anomaly)
    except KeyboardInterrupt:
        typer.secho("\nSimulator stopped.")
    finally:
        bus.shutdown()
        typer.echo("Bus shut down.")

if __name__ == "__main__":
    app()
