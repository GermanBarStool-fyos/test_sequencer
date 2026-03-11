"""
Example test demonstrating:
  - Context manager preconditions at the step, sequence, and test level
  - Data flow between steps via test.ctx (typed dataclass) and ts.store/ts.retrieve
"""
from contextlib import asynccontextmanager
from dataclasses import dataclass
import test_sequencer as ts


# ---------------------------------------------------------------------------
# Simulated hardware fixtures
# ---------------------------------------------------------------------------

class PowerSupply:
    """Simulates a bench power supply."""

    def __init__(self, name: str, voltage: float):
        self.name = name
        self.voltage = voltage

    async def turn_on(self):
        print(f"  [{self.name}] power on @ {self.voltage}V")

    async def turn_off(self):
        print(f"  [{self.name}] power off")

    async def read_voltage(self) -> float:
        return self.voltage

    async def read_current(self) -> float:
        return 1.05


class ElectronicLoad:
    """Simulates an electronic load."""

    def __init__(self, name: str):
        self.name = name

    async def enable(self, current_a: float):
        print(f"  [{self.name}] load enabled @ {current_a}A")

    async def disable(self):
        print(f"  [{self.name}] load disabled")


# ---------------------------------------------------------------------------
# Context managers
# ---------------------------------------------------------------------------

@asynccontextmanager
async def powered_dut(supply: PowerSupply):
    """Turn on a power supply before the scope; turn it off after."""
    await supply.turn_on()
    try:
        yield supply
    finally:
        await supply.turn_off()


@asynccontextmanager
async def loaded_dut(load: ElectronicLoad, current_a: float):
    """Enable an electronic load before the scope; disable after."""
    await load.enable(current_a)
    try:
        yield load
    finally:
        await load.disable()


# ---------------------------------------------------------------------------
# Shared data — Option A: typed dataclass on test.ctx
# ---------------------------------------------------------------------------

@dataclass
class Measurements:
    no_load_voltage: float = 0.0
    loaded_voltage: float = 0.0


# ---------------------------------------------------------------------------
# Hardware instances
# ---------------------------------------------------------------------------

psu = PowerSupply(name="BK1698B", voltage=5.0)
load = ElectronicLoad(name="SDL1020X")


# ---------------------------------------------------------------------------
# Test
#
# Test-level context: power supply is on for the entire test.
# test.ctx is set to a typed Measurements dataclass for IDE-friendly access.
# ---------------------------------------------------------------------------

test = ts.Test.create(
    name="cm_async_ex",
    serial_number="SN-CM-999",
    context=lambda: powered_dut(psu),
)
test.ctx = Measurements()


# ---------------------------------------------------------------------------
# Sequence 1: voltage checks
#
# Measured values are stored on test.ctx (Option A) so downstream sequences
# can compare no-load vs loaded voltage without module-level variables.
# ---------------------------------------------------------------------------

@ts.sequence
async def voltage_checks():
    await check_output_voltage()
    await check_output_voltage_under_load()


@ts.step
async def check_output_voltage():
    """Measure no-load output voltage; store on test.ctx for later use."""
    v = await psu.read_voltage()
    ts.measure("output_voltage_V", v)
    ts.assert_between(name="output voltage", value=v, threshold=(4.75, 5.25))
    test.ctx.no_load_voltage = v                # Option A: typed ctx


@ts.step(context=lambda: loaded_dut(load, current_a=1.0))
async def check_output_voltage_under_load():
    """Apply a 1 A load, measure voltage; store on test.ctx for later use."""
    v = await psu.read_voltage()
    ts.measure("loaded_voltage_V", v)
    ts.assert_between(name="loaded voltage", value=v, threshold=(4.50, 5.25))
    test.ctx.loaded_voltage = v                 # Option A: typed ctx


# ---------------------------------------------------------------------------
# Sequence 2: current checks
#
# Current reading is stored via ts.store (Option B) to demonstrate the
# string-keyed store — retrieved by the power analysis sequence below.
# ---------------------------------------------------------------------------

@ts.sequence(context=lambda: loaded_dut(load, current_a=0.5))
async def current_checks():
    await check_supply_current()
    await check_efficiency()


@ts.step
async def check_supply_current():
    i = await psu.read_current()
    ts.measure("supply_current_A", i)
    ts.assert_between(name="supply current", value=i, threshold=(0.4, 1.5))
    ts.store("supply_current_A", i)             # Option B: string-keyed store


@ts.step
async def check_efficiency():
    v = await psu.read_voltage()
    i = ts.retrieve("supply_current_A")         # Option B: retrieve from store
    efficiency = (v * i) / (v * i + 0.2)
    ts.measure("efficiency", efficiency)
    ts.assert_greater_than(name="efficiency", value=efficiency, threshold=0.80)


# ---------------------------------------------------------------------------
# Sequence 3: power analysis
#
# Uses values stored in earlier sequences — no arguments needed, no shared
# module-level variables.  Demonstrates both retrieval mechanisms together.
# ---------------------------------------------------------------------------

@ts.sequence
async def power_analysis():
    await compute_load_regulation()
    await compute_input_power()


@ts.step
async def compute_load_regulation():
    """Load regulation (%) from test.ctx values set in sequence 1."""
    no_load = test.ctx.no_load_voltage         # Option A
    loaded  = test.ctx.loaded_voltage          # Option A
    regulation_pct = abs(no_load - loaded) / no_load * 100
    ts.measure("load_regulation_%", regulation_pct)
    ts.assert_less_than(name="load regulation", value=regulation_pct, threshold=5.0)


@ts.step
async def compute_input_power():
    """Input power from test.ctx voltage and ts.retrieve current."""
    v = test.ctx.no_load_voltage               # Option A
    i = ts.retrieve("supply_current_A")        # Option B
    power_w = v * i
    ts.measure("input_power_W", power_w)
    ts.assert_less_than(name="input power", value=power_w, threshold=10.0)


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    test.run()
