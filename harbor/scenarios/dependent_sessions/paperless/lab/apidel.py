#!/usr/bin/env python3
"""Deletes documents of a paperless instance through its REST API, as the web interface does. Run from /app/src
with the instance's PAPERLESS_ variables set.

    apidel.py <id>...
"""
import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "paperless.settings")
import django  # noqa: E402

django.setup()
from django.contrib.auth.models import User  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402

user, _ = User.objects.get_or_create(username="lab", defaults={"is_superuser": True, "is_staff": True})
client = APIClient()
client.force_authenticate(user)
for pk in sys.argv[1:]:
    response = client.delete("/api/documents/%s/" % pk, HTTP_HOST="localhost")
    print("DELETE /api/documents/%s/ -> HTTP %d" % (pk, response.status_code))
