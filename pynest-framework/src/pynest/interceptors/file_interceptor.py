
from starlette.datastructures import UploadFile
from fastapi import HTTPException

from pynest.core.interceptor import Interceptor


def _validate_field_name(field_name: str) -> None:
    if not isinstance(field_name, str) or not field_name.strip():
        raise ValueError("File field name must be a non-empty string.")


def _validate_max_count(max_count: int) -> None:
    if isinstance(max_count, bool) or not isinstance(max_count, int):
        raise TypeError("max_count must be a positive integer.")

    if max_count <= 0:
        raise ValueError("max_count must be greater than zero.")


def _get_request(context):
    try:
        return context.switch_to_http().get_request()
    except AttributeError as exc:
        raise TypeError(
            "FileInterceptor requires a valid PyNest ExecutionContext."
        ) from exc


def _is_uploaded_file(value) -> bool:
    return isinstance(value, UploadFile)


class _SingleFileInterceptor(Interceptor):

    field_name = None

    async def intercept(self, context, next_handler):
        request = _get_request(context)
        form = await request.form()

        files = [
            value
            for value in form.getlist(self.field_name)
            if _is_uploaded_file(value)
        ]

        if len(files) > 1:
            raise HTTPException(
                status_code=400,
                detail=f"Only one file is allowed for '{self.field_name}'.",
            )

        return await next_handler()


class _MultipleFilesInterceptor(Interceptor):

    field_name = None
    max_count = None

    async def intercept(self, context, next_handler):
        request = _get_request(context)
        form = await request.form()

        files = [
            value
            for value in form.getlist(self.field_name)
            if _is_uploaded_file(value)
        ]

        if len(files) > self.max_count:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Maximum {self.max_count} files are allowed "
                    f"for '{self.field_name}'."
                ),
            )

        return await next_handler()


def FileInterceptor(field_name: str):
    _validate_field_name(field_name)

    return type(
        f"FileInterceptor_{field_name}",
        (_SingleFileInterceptor,),
        {
            "field_name": field_name,
            "__module__": __name__,
        },
    )


def FilesInterceptor(
    field_name: str,
    max_count: int = 10,
):
    _validate_field_name(field_name)
    _validate_max_count(max_count)

    return type(
        f"FilesInterceptor_{field_name}",
        (_MultipleFilesInterceptor,),
        {
            "field_name": field_name,
            "max_count": max_count,
            "__module__": __name__,
        },
    )
