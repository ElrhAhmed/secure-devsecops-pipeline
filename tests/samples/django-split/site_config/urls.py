import os

import redis
from django.http import HttpResponse
from django.urls import path


def index(request):
    redis.Redis.from_url(os.environ["REDIS_URL"]).ping()
    return HttpResponse("sample works")


urlpatterns = [path("", index)]
