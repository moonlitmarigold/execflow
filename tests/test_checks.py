from execflow.execs import checks

def test_checks():

    successful = lambda num: num == 0
    failing = lambda num: num == 1

    _checks = [
        checks.InlineCheck(
            ["num"], successful, "Is not 0"
        ),
        checks.InlineCheck(
            ["num"], failing, "Is not 1"
        )
    ]

    r = checks.Checks.run_all(_checks, num=1)
    print(r)
    for s in r.single_checks:
        print(s)
        print(str(s.name))