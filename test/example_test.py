import test_sequencer as ts


# Example Test

test = ts.Test.create(name="example_1_test")

@ts.sequence
async def power_on():
    await check_voltage()
    await check_current()


@ts.step
async def check_voltage():
    v = 4.9
    ts.assert_greater_than(
        name="voltage greater than",
        value=v,
        threshold=4.0,
        )
    ts.assert_less_than(
        name="voltage less than",
        value=v,
        threshold=5.0,
        )
    ts.assert_equal_to(
        name="voltage equal to",
        value=v,
        threshold=5.0,
        )
    ts.assert_between(
        name="voltage between",
        value=v,
        threshold=(4.0, 5.0),
        )


@ts.step
async def check_current():
    ts.measure("current_A", 1.2)

@ts.sequence
async def comms():
    test.end("natural end of test")
    await ping()


@ts.step
async def ping():
    ts.log("Pinging device")
    raise RuntimeError("No response")

# Run

if __name__ == "__main__":
    test.run()
