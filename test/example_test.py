import test_sequencer as ts


# Example Test

test = ts.Test.create(name="example_1_test")
@ts.sequence
def power_on():
    check_voltage()
    check_current()


@ts.step
def check_voltage():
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
def check_current():
    ts.measure("current_A", 1.2)

@ts.sequence
def comms():
    test.end("natural end of test")
    ping()


@ts.step
def ping():
    ts.log("Pinging device")
    raise RuntimeError("No response")

# Run

if __name__ == "__main__":
    file_path = ts.REPORT_DIR / "report.json"
    test.run()
    ts.export_test_result_to_json(test=test, filepath=file_path)