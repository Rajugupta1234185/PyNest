import asyncio
import sys
import uuid
import types

import pytest

django = pytest.importorskip("django")


class ParsePostMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "POST":
            request.POST
        return self.get_response(request)


def setup_module():
    from django.conf import settings

    if not settings.configured:
        settings.configure(
            SECRET_KEY="pynest-django-tests",
            DEBUG=False,
            ALLOWED_HOSTS=["testserver"],
            ROOT_URLCONF="pynest_django_test_urls",
            INSTALLED_APPS=[
                "django.contrib.auth",
                "django.contrib.contenttypes",
                "django.contrib.sessions",
                "django.contrib.messages",
                "django.contrib.admin",
                "django.contrib.staticfiles",
                "pynest.integrations.django",
            ],
            MIDDLEWARE=[
                f"{__name__}.ParsePostMiddleware",
                "django.contrib.sessions.middleware.SessionMiddleware",
                "django.contrib.auth.middleware.AuthenticationMiddleware",
                "django.contrib.messages.middleware.MessageMiddleware",
            ],
            DATABASES={
                "default": {
                    "ENGINE": "django.db.backends.sqlite3",
                    "NAME": f"file:pynest-{uuid.uuid4().hex}?mode=memory&cache=shared",
                    "OPTIONS": {"uri": True},
                }
            },
            TEMPLATES=[
                {
                    "BACKEND": "django.template.backends.django.DjangoTemplates",
                    "APP_DIRS": True,
                    "OPTIONS": {
                        "context_processors": [
                            "django.template.context_processors.request",
                            "django.contrib.auth.context_processors.auth",
                            "django.contrib.messages.context_processors.messages",
                        ]
                    },
                }
            ],
            STATIC_URL="/static/",
            MEDIA_URL="/media/",
            DEFAULT_AUTO_FIELD="django.db.models.AutoField",
        )
    django.setup()
    from django.core.management import call_command

    call_command("migrate", verbosity=0, interactive=False)


def teardown_module():
    from django.db import connections

    connections.close_all()


@pytest.fixture(scope="module")
def django_client():
    from django.contrib import admin
    from django import forms
    from django.contrib.auth import get_user_model
    from django.http import Http404, HttpResponse
    from django.template.response import TemplateResponse
    from django.test import Client
    from django.urls import include, path

    from pynest import (
        Body,
        Container,
        Controller,
        Get,
        Delete,
        Injectable,
        Module,
        Param,
        Post,
        Patch,
        Put,
        Query,
        Request as PyNestRequest,
        create_fastapi_app,
    )
    from pynest.integrations.django import create_django_app

    @Injectable()
    class ExampleService:
        def get_value(self):
            return "injected"

    @Controller("/bridge")
    class ExampleController:
        def __init__(self, service: ExampleService):
            self.service = service

        @Get("/sync")
        def sync(self):
            return {"value": self.service.get_value()}

        @Get("/async")
        async def async_route(self):
            await asyncio.sleep(0)
            return {"value": "async"}

        @Get("/item/{item_id}")
        def item(self, item_id=Param("item_id")):
            return {"id": item_id}

        @Post("/echo")
        def echo(self, payload=Body()):
            return payload

        @Put("/echo")
        def put_echo(self, payload=Body()):
            return {"method": "PUT", "payload": payload}

        @Patch("/echo")
        def patch_echo(self, payload=Body()):
            return {"method": "PATCH", "payload": payload}

        @Delete("/echo")
        def delete_echo(self):
            return {"method": "DELETE"}

        @Get("/query")
        def query(self, page=Query("page", default="1")):
            return {"page": page}

        @Get("/missing")
        def missing(self):
            raise Http404()

        @Post("/form")
        def form(self, request=PyNestRequest()):
            form = ProductForm(request.POST)
            return {"valid": form.is_valid(), "errors": form.errors.get_json_data()}

        @Post("/orm")
        def orm(self, request=PyNestRequest()):
            user = get_user_model().objects.create_user(
                username=request.POST["username"],
                password="local-test-password",
            )
            return {"id": user.id, "username": user.username}

        @Post("/upload")
        def upload(self, request=PyNestRequest()):
            uploaded = request.FILES["document"]
            return {"name": uploaded.name, "content": uploaded.read().decode()}

        @Get("/auth")
        def auth(self, request=PyNestRequest()):
            return {"authenticated": request.user.is_authenticated}

        @Get("/native")
        def native(self, request=PyNestRequest()):
            response = HttpResponse(
                f"native:{request.path}", status=201, content_type="text/plain"
            )
            response.set_cookie("django_cookie", "kept", httponly=True)
            return response

        @Get("/session")
        def session(self, request=PyNestRequest()):
            request.session["visits"] = request.session.get("visits", 0) + 1
            return {"visits": request.session["visits"]}

        @Get("/dashboard")
        def dashboard(self, request=PyNestRequest()):
            return TemplateResponse(
                request,
                "admin/base_site.html",
                {"title": "PyNest"},
            )

    class ProductForm(forms.Form):
        name = forms.CharField(min_length=2)

    @Module(controllers=(ExampleController,), providers=(ExampleService,))
    class ExampleModule:
        pass

    pynest_app = create_django_app(Container(), modules=(ExampleModule,))

    def native_django_view(request):
        return HttpResponse("native-django-route")

    urls_module = types.ModuleType("pynest_django_test_urls")
    urls_module.urlpatterns = [
        path("admin/", admin.site.urls),
        path("api/", include(pynest_app.urls)),
        path("native/", native_django_view),
    ]
    sys.modules[urls_module.__name__] = urls_module
    try:
        yield Client()
    finally:
        from asgiref.sync import async_to_sync

        async_to_sync(pynest_app.shutdown)()


def test_sync_async_controller_and_dependency_injection(django_client):
    response = django_client.get("/api/bridge/sync")
    assert response.status_code == 200
    assert response.json() == {"value": "injected"}

    response = django_client.get("/api/bridge/async")
    assert response.json() == {"value": "async"}


def test_path_query_body_headers_and_native_response(django_client):
    assert django_client.get("/api/bridge/item/42?view=full").json() == {"id": "42"}
    assert django_client.post(
        "/api/bridge/echo",
        data='{"name":"tea"}',
        content_type="application/json",
    ).json() == {"name": "tea"}
    assert django_client.put(
        "/api/bridge/echo",
        data='{"name":"coffee"}',
        content_type="application/json",
    ).json() == {"method": "PUT", "payload": {"name": "coffee"}}
    assert django_client.patch(
        "/api/bridge/echo",
        data='{"name":"juice"}',
        content_type="application/json",
    ).json() == {"method": "PATCH", "payload": {"name": "juice"}}
    assert django_client.delete("/api/bridge/echo").json() == {"method": "DELETE"}
    assert django_client.get("/api/bridge/query?page=4").json() == {"page": "4"}
    response = django_client.get("/api/bridge/native")
    assert response.status_code == 201
    assert response.content == b"native:/api/bridge/native"
    assert response["Content-Type"].startswith("text/plain")
    assert response.cookies["django_cookie"].value == "kept"


def test_django_sessions_and_native_urlpatterns_coexist(django_client):
    first = django_client.get("/api/bridge/session")
    second = django_client.get("/api/bridge/session")
    assert first.json() == {"visits": 1}
    assert second.json() == {"visits": 2}
    assert django_client.get("/native/").content == b"native-django-route"
    assert django_client.get("/admin/login/").status_code == 200
    assert django_client.get("/api/bridge/missing").status_code == 404


def test_template_response_and_django_settings_remain_native(django_client):
    response = django_client.get("/api/bridge/dashboard")
    assert response.status_code == 200
    assert b"PyNest" in response.content

    from django.conf import settings

    assert settings.STATIC_URL == "/static/"
    assert settings.MEDIA_URL == "/media/"


def test_django_forms_authentication_and_orm_are_available(django_client):
    from django.contrib.auth import get_user_model
    from django.core.files.uploadedfile import SimpleUploadedFile

    valid = django_client.post("/api/bridge/form", {"name": "Product"})
    invalid = django_client.post("/api/bridge/form", {"name": "x"})
    assert valid.json()["valid"] is True
    assert invalid.json()["valid"] is False

    upload = django_client.post(
        "/api/bridge/upload",
        {"document": SimpleUploadedFile("hello.txt", b"hello")},
    )
    assert upload.json() == {"name": "hello.txt", "content": "hello"}

    orm_result = django_client.post("/api/bridge/orm", {"username": "pynest-user"})
    assert orm_result.status_code == 200
    assert orm_result.json()["username"] == "pynest-user"
    assert django_client.get("/api/bridge/auth").json() == {"authenticated": False}
    django_client.force_login(get_user_model().objects.get(username="pynest-user"))
    assert django_client.get("/api/bridge/auth").json() == {"authenticated": True}


@pytest.mark.asyncio
async def test_django_asgi_async_client_can_dispatch_pynest_routes():
    from django.test import AsyncClient

    response = await AsyncClient().get("/api/bridge/async")
    assert response.status_code == 200
    assert response.json() == {"value": "async"}
