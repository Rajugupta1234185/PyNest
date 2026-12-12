
from pynest import Catch


def test_catch_single_exception():

    @Catch(ValueError)
    class ValidationFilter:
        pass

    assert ValidationFilter.__pynest_catch_exceptions__ == (
        ValueError,
    )


def test_catch_multiple_exceptions():

    @Catch(ValueError, TypeError)
    class ValidationFilter:
        pass

    assert ValidationFilter.__pynest_catch_exceptions__ == (
        ValueError,
        TypeError,
    )


def test_catch_no_exceptions():

    @Catch()
    class GlobalFilter:
        pass

    assert GlobalFilter.__pynest_catch_exceptions__ == ()
