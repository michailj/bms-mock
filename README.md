# BMS Mock

A lightweight, modern CLI tool for simulating Battery Management System (BMS) CAN bus traffic. 

This simulator allows developers to test battery diagnostic tools, telemetry gateways, and anomaly detection algorithms (e.g., for micro-mobility fleets or energy storage) without needing physical hardware, real batteries, or expensive laboratory setups.

## Features

* **Hardware-Agnostic:** Run it natively on Linux via `socketcan`, or on Windows/WSL2 using `virtual` or `udp_multicast` interfaces.
* **Modern Stack:** Built with Python 3.12+ and managed by `uv` for lightning-fast execution and dependency resolution.
* **CLI First:** Powered by `typer` for a beautiful, strictly typed, and intuitive command-line interface.
* **Real-World Data Replay:** Natively parses Farasis HIL (Hardware-in-the-Loop) battery degradation logs to simulate authentic pack behavior.

## Prerequisites

To run this project, you need to have [uv](https://github.com/astral-sh/uv) installed on your system.

    curl -LsSf https://astral.sh/uv/install.sh | sh

## Quick Start

1. **Clone the repository:**

    git clone https://github.com/michailj/bms-mock.git
    cd bms-mock

2. **Run the simulator:**
   `uv` will automatically create a virtual environment, install the required dependencies (`python-can`, `typer`, `msgpack`, `pandas`), and execute the script.

    uv run main.py start

## Usage Examples

The CLI provides multiple options to adapt to your environment. You can check all available options by running:

    uv run main.py start --help

### 1. Native Linux (SocketCAN)
The default mode. Requires a virtual CAN interface (`vcan0`) to be set up on your host system.

    sudo ip link add dev vcan0 type vcan
    sudo ip link set up vcan0
    uv run main.py start --interface socketcan --port vcan0

### 2. WSL2 / Cross-Process (UDP Multicast)
Perfect for development on WSL2 or Windows where kernel CAN drivers are missing. It broadcasts CAN frames over a local UDP network so other processes can listen.

**Terminal 1 (Simulator):**

    uv run main.py start --interface udp_multicast --port 224.0.0.1

**Terminal 2 (Live Viewer):**

    uv run python -m can.viewer -c 224.0.0.1 -i udp_multicast

### 3. Isolated Testing (Virtual)
Runs the bus entirely in memory. Useful for isolated unit tests.

    uv run main.py start --interface virtual

### 4. Replay Mode (HIL Dataset)
Replay real-world battery degradation logs (e.g., Farasis `.pkl` dataset) to broadcast realistic CAN traffic based on laboratory tests.

    uv run main.py start --dataset path/to/farasis_log.pkl

## Testing

The project includes a suite of unit tests. You can run the tests and generate a coverage report using `pytest`:

    uv run pytest --cov=main

## Roadmap / TODO
- [x] **Daly BMS Protocol Implementation:** Generate accurate voltage and current frames based on the Daly protocol.
- [x] **Dataset Log Replay:** Inject real-world battery degradation logs (Farasis HIL datasets) to simulate degrading cells over time.
- [ ] **Dynamic Anomaly Injection:** Generate virtual 10S cell architectures and intentionally drop specific cell voltages to test external anomaly detection engines.
- [ ] **Configurable Architectures:** Add CLI flags to dynamically switch between 10S, 13S, and 16S battery pack configurations.

## License

This project is licensed under the MIT License - see the LICENSE file for details.