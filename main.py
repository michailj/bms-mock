import time
import typer
import can

app = typer.Typer(help = "BMS Mock - CAN traffic simulator for battery packs")

@app.command()
def start(
    bms: str = typer.Option("daly", help="Simulated BMS type (e.g. daly, jbd)"),
    port: str = typer.Option("vcan0", help="CAN interface (default: vcan0)"),
    interface: str = typer.Option("socketcan", help="CAN interface (e.g., socketcan, virtual, udp_multicast)"),
    interval: float = typer.Option(1.0, help="Time interval between frames in seconds")
):
    """
    Starts a loop sending CAN frames that simulate BMS operations.
    """
    typer.echo(f"Starting BMS simulator: {bms.upper()} on port {port} with interval {interval}s")

    try:
        bus = can.interface.Bus(channel=port, interface=interface)
    except OSError as e:
        typer.secho(f"Connection error on interface {port}: {e}")
        typer.echo(f"Ensure the interface is properly configured for interface '{interface}'.")
        if interface == "socketcan":
            typer.echo("Tip: On Linux, ensure the interface is up: sudo ip link add dev vcan0 type vcan && sudo ip link set up vcan0", err=True)
        raise typer.Exit(code=1)

    typer.echo("Press Ctrl+C to stop.\n")

    try:
        TEST_FRAME_ID = 0x18900140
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

    except KeyboardInterrupt:
        typer.secho("\nSimulator stopped.")
    finally:
        bus.shutdown()

if __name__ == "__main__":
    app()
