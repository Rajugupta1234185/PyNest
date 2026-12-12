
from pynest import UseFilters, Controller, Get


class ValidationFilter:
    pass


class NotFoundFilter:
    pass


def test_use_single_filter():

    @UseFilters(ValidationFilter)
    @Controller("/users")
    class UserController:
        pass

    assert UserController.__pynest_filters__ == (
        ValidationFilter,
    )


def test_use_multiple_filters():

    @UseFilters(ValidationFilter, NotFoundFilter)
    @Controller("/users")
    class UserController:
        pass

    assert UserController.__pynest_filters__ == (
        ValidationFilter,
        NotFoundFilter,
    )


def test_use_filters_on_handler():

    class UserController:

        @UseFilters(ValidationFilter)
        @Get("/")
        def get_users(self):
            pass

    assert UserController.get_users.__pynest_filters__ == (
        ValidationFilter,
    )


def test_multiple_filter_decorators_preserve_order():

    @UseFilters(ValidationFilter)
    @UseFilters(NotFoundFilter)
    @Controller("/users")
    class UserController:
        pass

    assert UserController.__pynest_filters__ == (
        NotFoundFilter,
        ValidationFilter,
    )
